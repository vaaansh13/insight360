"""Train and evaluate Transaction Anomaly models (Card Fraud Benchmark + MFG Enterprise Alerts).

Compares unsupervised Isolation Forest vs. imbalance-aware XGBoost (`scale_pos_weight`)
on Credit Card Fraud data reporting Precision, Recall, F1, PR-AUC, ROC-AUC, and FPR.
Scores MFG enterprise transactions and populates `ml.anomaly_alerts` with reason codes.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text

from backend.app.core.config import get_settings
from backend.app.db.database import get_rw_engine, table_ref
from ml.training.hardware import detect_compute_profile, get_xgb_classifier_kwargs


def _imbalance_metrics(y_true: np.ndarray, y_score: np.ndarray, y_pred: np.ndarray) -> Dict[str, Any]:
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    fpr = float(fp / max(1, fp + tn))
    return {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_score)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_score)), 4),
        "false_positive_rate": round(fpr, 5),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def _severity(score: float) -> str:
    if score >= 0.88:
        return "Critical"
    if score >= 0.72:
        return "High"
    if score >= 0.55:
        return "Medium"
    return "Low"


def train_and_score_anomalies(database_url: str | None = None) -> Dict[str, Any]:
    """Run fraud benchmark evaluation and enterprise transaction anomaly detection."""
    settings = get_settings()
    artifacts_dir = Path(settings.ml_artifacts_dir)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    engine = get_rw_engine(database_url)
    is_postgres = engine.dialect.name.startswith("postgresql")
    hw = detect_compute_profile()

    # 1. Public Credit Card Fraud Benchmark (Isolation Forest vs XGBoost)
    fraud_tbl = table_ref("benchmark", "card_fraud_txns", is_postgres)
    df_fraud = pd.read_sql(f"SELECT * FROM {fraud_tbl}", engine)
    feat_cols = [f"v{i}" for i in range(1, 29)] + ["amount", "time_offset_sec"]

    X = df_fraud[feat_cols].to_numpy(dtype=np.float32)
    y = df_fraud["is_fraud"].to_numpy(dtype=np.int32)

    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.20, stratify=y, random_state=42)

    scaler = StandardScaler()
    X_tr_s = scaler.fit_transform(X_tr).astype(np.float32)
    X_te_s = scaler.transform(X_te).astype(np.float32)

    fraud_rate = float(np.clip(y_tr.mean(), 0.001, 0.05))
    iso = IsolationForest(n_estimators=150, contamination=fraud_rate, n_jobs=-1, random_state=42)
    iso.fit(X_tr_s)
    # Invert decision_function so higher means more anomalous, normalize [0, 1]
    raw_iso_te = -iso.decision_function(X_te_s)
    iso_prob_te = (raw_iso_te - raw_iso_te.min()) / max(1e-6, raw_iso_te.max() - raw_iso_te.min())
    iso_pred_te = (iso.predict(X_te_s) == -1).astype(int)
    iso_metrics = _imbalance_metrics(y_te, iso_prob_te, iso_pred_te)

    # Supervised XGBoost with scale_pos_weight
    neg_cnt = max(1, int((y_tr == 0).sum()))
    pos_cnt = max(1, int((y_tr == 1).sum()))
    xgb_fraud = xgb.XGBClassifier(
        **get_xgb_classifier_kwargs(
            scale_pos_weight=round(neg_cnt / pos_cnt, 2),
            eval_metric="aucpr",
        )
    )
    xgb_fraud.fit(X_tr_s, y_tr)
    xgb_prob_te = xgb_fraud.predict_proba(X_te_s)[:, 1]
    xgb_pred_te = (xgb_prob_te >= 0.50).astype(int)
    xgb_metrics = _imbalance_metrics(y_te, xgb_prob_te, xgb_pred_te)

    # 2. MFG Enterprise Transaction Anomaly Scoring (Unsupervised Isolation Forest + Z-score Rules)
    tx_tbl = table_ref("core", "transactions", is_postgres)
    df_tx = pd.read_sql(
        f"""
        SELECT transaction_id, customer_id, transaction_ts, amount, channel, status, processing_ms
        FROM {tx_tbl}
        """,
        engine,
    )
    df_tx["tx_dt"] = pd.to_datetime(df_tx["transaction_ts"])
    df_tx["hour"] = df_tx["tx_dt"].dt.hour
    df_tx["is_off_hours"] = df_tx["hour"].isin([0, 1, 2, 3, 4, 5]).astype(np.float32)
    df_tx["is_wire"] = (df_tx["channel"] == "wire").astype(np.float32)
    df_tx["is_failed_or_rev"] = df_tx["status"].isin(["failed", "reversed"]).astype(np.float32)
    df_tx["log_amount"] = np.log1p(df_tx["amount"].astype(np.float32))

    cust_stats = df_tx.groupby("customer_id")["amount"].agg(["mean", "std"]).rename(columns={"mean": "c_mean", "std": "c_std"})
    df_tx = df_tx.merge(cust_stats, on="customer_id", how="left")
    df_tx["c_std"] = df_tx["c_std"].fillna(1.0).clip(lower=10.0)
    df_tx["amount_zscore"] = ((df_tx["amount"] - df_tx["c_mean"]) / df_tx["c_std"]).astype(np.float32)
    df_tx["processing_ms"] = df_tx["processing_ms"].fillna(400).astype(np.float32)

    ent_cols = ["log_amount", "amount_zscore", "is_off_hours", "is_wire", "is_failed_or_rev", "processing_ms"]
    ent_scaler = StandardScaler()
    X_ent = ent_scaler.fit_transform(df_tx[ent_cols].to_numpy(dtype=np.float32)).astype(np.float32)

    ent_iso = IsolationForest(n_estimators=180, contamination=0.012, n_jobs=-1, random_state=42)
    ent_iso.fit(X_ent)
    raw_ent = -ent_iso.decision_function(X_ent)
    norm_ent = (raw_ent - raw_ent.min()) / max(1e-6, raw_ent.max() - raw_ent.min())
    df_tx["anomaly_score"] = np.round(norm_ent, 4)

    # Select top 250 highest-risk enterprise transactions for investigation queue
    flagged = df_tx[df_tx["anomaly_score"] >= 0.52].sort_values("anomaly_score", ascending=False).head(250).copy()

    reason_payloads: List[str] = []
    for row in flagged.itertuples(index=False):
        reasons = []
        if row.amount_zscore >= 2.5:
            reasons.append({"code": "amount_spike_zscore", "detail": f"{row.amount_zscore:.1f} sigma above customer avg"})
        if row.is_off_hours == 1:
            reasons.append({"code": "off_hours_activity", "detail": f"Executed at {int(row.hour):02d}:00 UTC"})
        if row.is_wire == 1:
            reasons.append({"code": "high_risk_wire_channel", "detail": "High-value wire transfer"})
        if row.is_failed_or_rev == 1:
            reasons.append({"code": "abnormal_settlement_status", "detail": f"Status={row.status}"})
        if not reasons:
            reasons.append({"code": "isolation_forest_multivariate", "detail": "Multivariate behavioural outlier"})
        reason_payloads.append(json.dumps(reasons))

    artifact_file = artifacts_dir / "anomaly_models.joblib"
    joblib.dump(
        {
            "fraud_scaler": scaler,
            "fraud_xgb": xgb_fraud,
            "fraud_iso": iso,
            "ent_scaler": ent_scaler,
            "ent_iso": ent_iso,
            "benchmark_metrics": {"isolation_forest": iso_metrics, "xgboost": xgb_metrics},
        },
        artifact_file,
    )

    mr_tbl = table_ref("ml", "model_runs", is_postgres)
    aa_tbl = table_ref("ml", "anomaly_alerts", is_postgres)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    metrics_doc = {
        "benchmark_comparison": {"isolation_forest": iso_metrics, "xgboost": xgb_metrics},
        "enterprise_flagged_count": len(flagged),
        "hardware": hw,
    }

    with engine.begin() as conn:
        conn.execute(text(f"UPDATE {mr_tbl} SET is_production = {'FALSE' if is_postgres else 0} WHERE task_type = 'anomaly_detection'"))
        res = conn.execute(
            text(
                f"""
                INSERT INTO {mr_tbl}
                (model_name, task_type, dataset_source, algorithm, version_tag, metrics_json, hyperparams_json, artifact_path, is_production, trained_at)
                VALUES ('mfg_anomaly_suite', 'anomaly_detection', 'card_fraud_and_core_tx', 'IsolationForest+XGBoost', 'v1.0', :metrics, :hparams, :apath, :prod, :ts)
                RETURNING model_run_id
                """
            ),
            {
                "metrics": json.dumps(metrics_doc),
                "hparams": json.dumps({"contamination": 0.012, "xgb_device": hw["xgb_device"]}),
                "apath": str(artifact_file),
                "prod": True if is_postgres else 1,
                "ts": now_iso,
            },
        )
        model_run_id = int(res.scalar_one())
        conn.execute(text(f"DELETE FROM {aa_tbl}"))

    alerts_df = pd.DataFrame(
        {
            "model_run_id": model_run_id,
            "source_domain": "enterprise_tx",
            "transaction_ref_id": flagged["transaction_id"].astype(int),
            "customer_id": flagged["customer_id"].astype(int),
            "event_ts": flagged["transaction_ts"],
            "amount": flagged["amount"].astype(float),
            "anomaly_score": flagged["anomaly_score"].astype(float),
            "severity": [_severity(float(s)) for s in flagged["anomaly_score"]],
            "reason_codes_json": reason_payloads,
            "review_status": "open",
        }
    )
    if is_postgres:
        alerts_df.to_sql("anomaly_alerts", con=engine, schema="ml", if_exists="append", index=False, chunksize=1000, method="multi")
    else:
        alerts_df.to_sql("ml_anomaly_alerts", con=engine, if_exists="append", index=False, chunksize=1000)

    return {
        "model_run_id": model_run_id,
        "hardware": hw,
        "benchmark_metrics": {"isolation_forest": iso_metrics, "xgboost": xgb_metrics},
        "alerts_persisted": len(alerts_df),
    }


if __name__ == "__main__":
    print(json.dumps(train_and_score_anomalies(), indent=2))
