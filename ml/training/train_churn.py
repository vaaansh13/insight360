"""Train and evaluate Customer Churn models (Benchmark + MFG Enterprise Scoring).

Compares Logistic Regression (baseline), Random Forest, and XGBoost (CUDA/hist),
computes Precision, Recall, F1, ROC-AUC, PR-AUC, Brier Score, threshold curves,
and TreeSHAP feature contributions (`pred_contribs=True`).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sqlalchemy import text
from sqlalchemy.engine import Engine

from backend.app.core.config import get_settings
from backend.app.db.database import get_rw_engine, table_ref
from ml.training.hardware import detect_compute_profile, get_xgb_classifier_kwargs


def _evaluate_binary(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> Dict[str, float]:
    y_pred = (y_prob >= threshold).astype(int)
    return {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
    }


def _threshold_sweep(y_true: np.ndarray, y_prob: np.ndarray) -> List[Dict[str, Any]]:
    rows = []
    for th in np.round(np.arange(0.15, 0.90, 0.05), 2):
        y_pred = (y_prob >= th).astype(int)
        flagged = int(y_pred.sum())
        tp = int(((y_pred == 1) & (y_true == 1)).sum())
        fp = int(((y_pred == 1) & (y_true == 0)).sum())
        rows.append(
            {
                "threshold": float(th),
                "flagged_count": flagged,
                "flagged_pct": round(float(flagged / max(1, len(y_true)) * 100), 2),
                "true_positives": tp,
                "false_positives": fp,
                "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
                "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
                "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
            }
        )
    return rows


def _compare_models(
    X_train: pd.DataFrame,
    X_test: pd.DataFrame,
    y_train: np.ndarray,
    y_test: np.ndarray,
    num_cols: List[str],
    cat_cols: List[str],
) -> Tuple[Dict[str, Dict[str, float]], Pipeline, ColumnTransformer, xgb.XGBClassifier]:
    """Train Logistic Regression, Random Forest, and XGBoost on identical splits."""
    preproc = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), num_cols),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
        ]
    )

    lr_pipe = Pipeline(
        [
            ("prep", preproc),
            ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
        ]
    )
    lr_pipe.fit(X_train, y_train)
    lr_prob = lr_pipe.predict_proba(X_test)[:, 1]

    rf_pipe = Pipeline(
        [
            ("prep", preproc),
            ("clf", RandomForestClassifier(n_estimators=180, max_depth=10, class_weight="balanced", n_jobs=-1, random_state=42)),
        ]
    )
    rf_pipe.fit(X_train, y_train)
    rf_prob = rf_pipe.predict_proba(X_test)[:, 1]

    # XGBoost uses float32 matrices for compact GTX 1650 VRAM footprint
    xgb_prep = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), num_cols),
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
        ]
    )
    X_tr_mat = xgb_prep.fit_transform(X_train).astype(np.float32)
    X_te_mat = xgb_prep.transform(X_test).astype(np.float32)

    neg_cnt = max(1, int((y_train == 0).sum()))
    pos_cnt = max(1, int((y_train == 1).sum()))
    xgb_clf = xgb.XGBClassifier(
        **get_xgb_classifier_kwargs(scale_pos_weight=round(neg_cnt / pos_cnt, 3))
    )
    xgb_clf.fit(X_tr_mat, y_train)
    xgb_prob = xgb_clf.predict_proba(X_te_mat)[:, 1]

    metrics = {
        "logistic_regression": _evaluate_binary(y_test, lr_prob),
        "random_forest": _evaluate_binary(y_test, rf_prob),
        "xgboost": _evaluate_binary(y_test, xgb_prob),
    }
    return metrics, rf_pipe, xgb_prep, xgb_clf


def _build_enterprise_churn_features(engine: Engine, is_postgres: bool) -> pd.DataFrame:
    """Compute customer behavioural features up to reference snapshot date."""
    c_tbl = table_ref("core", "customers", is_postgres)
    a_tbl = table_ref("core", "accounts", is_postgres)
    t_tbl = table_ref("core", "transactions", is_postgres)

    customers = pd.read_sql(f"SELECT * FROM {c_tbl}", engine)
    accounts = pd.read_sql(f"SELECT customer_id, product_id, current_balance, account_status FROM {a_tbl}", engine)
    txs = pd.read_sql(
        f"SELECT customer_id, transaction_ts, amount, status FROM {t_tbl}",
        engine,
    )

    txs["tx_dt"] = pd.to_datetime(txs["transaction_ts"])
    ref_dt = txs["tx_dt"].max()
    d30 = ref_dt - pd.Timedelta(days=30)
    d60 = ref_dt - pd.Timedelta(days=60)
    d90 = ref_dt - pd.Timedelta(days=90)

    # Transaction aggregations
    tx_last = txs.groupby("customer_id")["tx_dt"].max().rename("last_tx_dt")
    tx_30 = txs[txs["tx_dt"] >= d30].groupby("customer_id").agg(
        tx_count_30d=("amount", "count"),
        spend_30d=("amount", "sum"),
    )
    tx_prev_30 = txs[(txs["tx_dt"] >= d60) & (txs["tx_dt"] < d30)].groupby("customer_id").agg(
        tx_count_prev30=("amount", "count"),
        spend_prev30=("amount", "sum"),
    )
    tx_90 = txs[txs["tx_dt"] >= d90].groupby("customer_id").agg(
        tx_count_90d=("amount", "count"),
        failed_cnt_90d=("status", lambda s: int((s != "completed").sum())),
    )

    acc_agg = accounts.groupby("customer_id").agg(
        product_count=("product_id", "nunique"),
        total_balance=("current_balance", "sum"),
    )

    df = customers.merge(tx_last, on="customer_id", how="left")
    df = df.merge(tx_30, on="customer_id", how="left")
    df = df.merge(tx_prev_30, on="customer_id", how="left")
    df = df.merge(tx_90, on="customer_id", how="left")
    df = df.merge(acc_agg, on="customer_id", how="left")

    for col in ["tx_count_30d", "spend_30d", "tx_count_prev30", "spend_prev30", "tx_count_90d", "failed_cnt_90d", "product_count", "total_balance"]:
        df[col] = df[col].fillna(0.0)

    df["days_since_last_tx"] = (ref_dt - df["last_tx_dt"]).dt.days.fillna(180).clip(0, 365)
    df["tx_velocity_ratio"] = df["tx_count_30d"] / np.maximum(1.0, df["tx_count_prev30"])
    df["spend_delta_ratio"] = (df["spend_30d"] - df["spend_prev30"]) / np.maximum(10.0, df["spend_prev30"])
    df["failed_tx_ratio_90d"] = df["failed_cnt_90d"] / np.maximum(1.0, df["tx_count_90d"])
    df["tenure_months"] = ((ref_dt - pd.to_datetime(df["signup_date"])).dt.days / 30.0).clip(1, 120)
    df["as_of_date"] = ref_dt.strftime("%Y-%m-%d")
    return df


def _extract_top_drivers(
    xgb_clf: xgb.XGBClassifier,
    X_mat: np.ndarray,
    feature_names: List[str],
    top_k: int = 3,
) -> List[str]:
    """Compute exact per-row TreeSHAP contributions via XGBoost Booster."""
    booster = xgb_clf.get_booster()
    dmat = xgb.DMatrix(X_mat, feature_names=feature_names)
    contribs = booster.predict(dmat, pred_contribs=True)  # shape (N, F + 1)
    shap_vals = contribs[:, :-1]

    drivers_json: List[str] = []
    for row in shap_vals:
        idx_sorted = np.argsort(np.abs(row))[::-1][:top_k]
        items = [
            {
                "feature": feature_names[idx],
                "impact": round(float(row[idx]), 4),
                "direction": "increases_risk" if row[idx] > 0 else "reduces_risk",
            }
            for idx in idx_sorted
        ]
        drivers_json.append(json.dumps(items))
    return drivers_json


def _risk_band(prob: float) -> str:
    if prob >= 0.75:
        return "Critical"
    if prob >= 0.50:
        return "High"
    if prob >= 0.25:
        return "Medium"
    return "Low"


def train_and_score_churn(database_url: str | None = None) -> Dict[str, Any]:
    """Run churn benchmark evaluation + enterprise churn scoring & DB persistence."""
    settings = get_settings()
    artifacts_dir = Path(settings.ml_artifacts_dir)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    engine = get_rw_engine(database_url)
    is_postgres = engine.dialect.name.startswith("postgresql")
    hw = detect_compute_profile()

    # 1. Public Churn Benchmark Evaluation
    b_tbl = table_ref("benchmark", "churn_profiles", is_postgres)
    df_bench = pd.read_sql(f"SELECT * FROM {b_tbl}", engine)
    b_num = ["tenure_months", "paperless_billing", "monthly_charges", "total_charges", "service_count", "has_tech_support"]
    b_cat = ["contract_type", "payment_method"]
    Xb_tr, Xb_te, yb_tr, yb_te = train_test_split(
        df_bench[b_num + b_cat],
        df_bench["churned"].to_numpy(dtype=np.int32),
        test_size=0.20,
        stratify=df_bench["churned"],
        random_state=42,
    )
    bench_metrics, _, _, _ = _compare_models(Xb_tr, Xb_te, yb_tr, yb_te, b_num, b_cat)

    # 2. MFG Enterprise Churn Model
    df_ent = _build_enterprise_churn_features(engine, is_postgres)
    # Train on clear outcomes (churned + at_risk as positive churn-risk cohort vs active)
    df_ent["target_risk"] = df_ent["status"].isin(["churned", "at_risk"]).astype(np.int32)
    e_num = [
        "tx_count_30d",
        "tx_count_90d",
        "days_since_last_tx",
        "tx_velocity_ratio",
        "spend_delta_ratio",
        "failed_tx_ratio_90d",
        "product_count",
        "total_balance",
        "digital_enrolled",
        "tenure_months",
    ]
    e_cat = ["segment", "credit_tier"]

    Xe_tr, Xe_te, ye_tr, ye_te = train_test_split(
        df_ent[e_num + e_cat],
        df_ent["target_risk"].to_numpy(dtype=np.int32),
        test_size=0.20,
        stratify=df_ent["target_risk"],
        random_state=42,
    )
    ent_metrics, _, ent_prep, ent_xgb = _compare_models(Xe_tr, Xe_te, ye_tr, ye_te, e_num, e_cat)

    Xe_te_mat = ent_prep.transform(Xe_te).astype(np.float32)
    te_probs = ent_xgb.predict_proba(Xe_te_mat)[:, 1]
    threshold_curve = _threshold_sweep(ye_te, te_probs)

    # Score all customers & compute TreeSHAP drivers
    X_all_mat = ent_prep.transform(df_ent[e_num + e_cat]).astype(np.float32)
    all_probs = ent_xgb.predict_proba(X_all_mat)[:, 1]
    feat_names = list(ent_prep.get_feature_names_out())
    drivers_list = _extract_top_drivers(ent_xgb, X_all_mat, feat_names, top_k=3)

    # Global feature importances
    importances = sorted(
        [
            {"feature": name, "importance": round(float(val), 4)}
            for name, val in zip(feat_names, ent_xgb.feature_importances_)
        ],
        key=lambda x: x["importance"],
        reverse=True,
    )[:10]

    artifact_file = artifacts_dir / "churn_xgboost_mfg.joblib"
    joblib.dump(
        {
            "preprocessor": ent_prep,
            "model": ent_xgb,
            "feature_names": feat_names,
            "threshold_curve": threshold_curve,
            "global_importances": importances,
            "benchmark_metrics": bench_metrics,
            "enterprise_metrics": ent_metrics,
        },
        artifact_file,
    )

    # Persist model_runs & predictions
    mr_tbl = table_ref("ml", "model_runs", is_postgres)
    cp_tbl = table_ref("ml", "churn_predictions", is_postgres)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    combined_metrics = {
        "enterprise": ent_metrics["xgboost"],
        "enterprise_comparison": ent_metrics,
        "public_telco_benchmark": bench_metrics,
        "global_importances": importances,
        "threshold_curve": threshold_curve,
        "hardware": hw,
    }

    with engine.begin() as conn:
        conn.execute(text(f"UPDATE {mr_tbl} SET is_production = {'FALSE' if is_postgres else 0} WHERE task_type = 'churn_prediction'"))
        res = conn.execute(
            text(
                f"""
                INSERT INTO {mr_tbl}
                (model_name, task_type, dataset_source, algorithm, version_tag, metrics_json, hyperparams_json, artifact_path, is_production, trained_at)
                VALUES (:mname, 'churn_prediction', 'core_mfg_and_telco_benchmark', 'XGBoost-Hist', 'v1.0', :metrics, :hparams, :apath, :prod, :ts)
                RETURNING model_run_id
                """
            ),
            {
                "mname": "mfg_churn_xgb",
                "metrics": json.dumps(combined_metrics),
                "hparams": json.dumps({"device": hw["xgb_device"], "tree_method": "hist", "max_depth": 5}),
                "apath": str(artifact_file),
                "prod": True if is_postgres else 1,
                "ts": now_iso,
            },
        )
        model_run_id = int(res.scalar_one())
        conn.execute(text(f"DELETE FROM {cp_tbl}"))

    preds_df = pd.DataFrame(
        {
            "model_run_id": model_run_id,
            "customer_id": df_ent["customer_id"].astype(int),
            "as_of_date": df_ent["as_of_date"],
            "churn_probability": np.round(all_probs, 4),
            "risk_band": [_risk_band(float(p)) for p in all_probs],
            "top_drivers_json": drivers_list,
        }
    )
    if is_postgres:
        preds_df.to_sql("churn_predictions", con=engine, schema="ml", if_exists="append", index=False, chunksize=2000, method="multi")
    else:
        preds_df.to_sql("ml_churn_predictions", con=engine, if_exists="append", index=False, chunksize=2000)

    return {
        "model_run_id": model_run_id,
        "hardware": hw,
        "enterprise_metrics": ent_metrics,
        "benchmark_metrics": bench_metrics,
        "scored_customers": len(preds_df),
    }


if __name__ == "__main__":
    print(json.dumps(train_and_score_churn(), indent=2))
