"""Modules 2 & 4: Predictive Customer Intelligence and Transaction Anomaly Service."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.engine import Engine

from backend.app.db.database import table_ref


def _parse_json(raw: Any, default: Any) -> Any:
    if isinstance(raw, (dict, list)):
        return raw
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def get_churn_summary(engine: Engine) -> Dict[str, Any]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_cp = table_ref("ml", "churn_predictions", is_pg)
    t_c = table_ref("core", "customers", is_pg)
    t_mr = table_ref("ml", "model_runs", is_pg)

    with engine.connect() as conn:
        band_rows = conn.execute(
            text(
                f"""
                SELECT risk_band, COUNT(*) AS customer_count, ROUND(AVG(churn_probability), 4) AS avg_prob
                FROM {t_cp}
                GROUP BY risk_band
                """
            )
        ).mappings().all()

        seg_rows = conn.execute(
            text(
                f"""
                SELECT
                    c.segment,
                    COUNT(*) AS customer_count,
                    ROUND(AVG(cp.churn_probability), 4) AS avg_churn_probability,
                    SUM(CASE WHEN cp.risk_band IN ('High', 'Critical') THEN 1 ELSE 0 END) AS high_risk_count
                FROM {t_cp} cp
                JOIN {t_c} c ON cp.customer_id = c.customer_id
                GROUP BY c.segment
                ORDER BY avg_churn_probability DESC
                """
            )
        ).mappings().all()

        mr = conn.execute(
            text(
                f"""
                SELECT model_name, algorithm, metrics_json, trained_at
                FROM {t_mr}
                WHERE task_type = 'churn_prediction'
                ORDER BY is_production DESC, trained_at DESC
                LIMIT 1
                """
            )
        ).mappings().first()

    metrics_doc = _parse_json(mr["metrics_json"], {}) if mr else {}
    return {
        "risk_bands": [
            {
                "risk_band": r["risk_band"],
                "customer_count": int(r["customer_count"]),
                "avg_probability": float(r["avg_prob"] or 0.0),
            }
            for r in band_rows
        ],
        "segment_risk": [
            {
                "segment": r["segment"],
                "customer_count": int(r["customer_count"]),
                "avg_churn_probability": float(r["avg_churn_probability"] or 0.0),
                "high_risk_count": int(r["high_risk_count"] or 0),
            }
            for r in seg_rows
        ],
        "model_info": {
            "model_name": mr["model_name"] if mr else None,
            "algorithm": mr["algorithm"] if mr else None,
            "trained_at": str(mr["trained_at"]) if mr else None,
            "enterprise_comparison": metrics_doc.get("enterprise_comparison", {}),
            "public_telco_benchmark": metrics_doc.get("public_telco_benchmark", {}),
            "global_importances": metrics_doc.get("global_importances", []),
        },
    }


def get_churn_customers(
    engine: Engine,
    risk_band: Optional[str] = None,
    min_prob: float = 0.0,
    limit: int = 50,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_cp = table_ref("ml", "churn_predictions", is_pg)
    t_c = table_ref("core", "customers", is_pg)
    t_r = table_ref("core", "regions", is_pg)

    clauses = ["cp.churn_probability >= :min_prob"]
    params: Dict[str, Any] = {
        "min_prob": min_prob,
        "limit": min(200, max(1, limit)),
        "offset": max(0, offset),
    }
    if risk_band:
        clauses.append("cp.risk_band = :risk_band")
        params["risk_band"] = risk_band

    sql = f"""
    SELECT
        c.customer_id,
        c.external_ref,
        c.segment,
        r.region_name,
        c.credit_tier,
        c.status AS current_status,
        cp.churn_probability,
        cp.risk_band,
        cp.top_drivers_json,
        cp.as_of_date
    FROM {t_cp} cp
    JOIN {t_c} c ON cp.customer_id = c.customer_id
    JOIN {t_r} r ON c.region_id = r.region_id
    WHERE {' AND '.join(clauses)}
    ORDER BY cp.churn_probability DESC
    LIMIT :limit OFFSET :offset
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()

    return [
        {
            "customer_id": int(r["customer_id"]),
            "external_ref": r["external_ref"],
            "segment": r["segment"],
            "region_name": r["region_name"],
            "credit_tier": r["credit_tier"],
            "current_status": r["current_status"],
            "churn_probability": float(r["churn_probability"]),
            "risk_band": r["risk_band"],
            "top_drivers": _parse_json(r["top_drivers_json"], []),
            "as_of_date": str(r["as_of_date"]),
        }
        for r in rows
    ]


def simulate_churn_threshold(
    engine: Engine,
    threshold: float,
    outreach_cost_per_customer: float = 25.0,
) -> Dict[str, Any]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_cp = table_ref("ml", "churn_predictions", is_pg)
    t_mr = table_ref("ml", "model_runs", is_pg)

    with engine.connect() as conn:
        counts = conn.execute(
            text(
                f"""
                SELECT
                    COUNT(*) AS total_scored,
                    SUM(CASE WHEN churn_probability >= :th THEN 1 ELSE 0 END) AS flagged_count
                FROM {t_cp}
                """
            ),
            {"th": threshold},
        ).mappings().one()

        mr = conn.execute(
            text(
                f"""
                SELECT metrics_json FROM {t_mr}
                WHERE task_type = 'churn_prediction'
                ORDER BY is_production DESC, trained_at DESC
                LIMIT 1
                """
            )
        ).mappings().first()

    metrics_doc = _parse_json(mr["metrics_json"], {}) if mr else {}
    curve = metrics_doc.get("threshold_curve", [])
    nearest = min(curve, key=lambda r: abs(r["threshold"] - threshold)) if curve else {}

    total_scored = int(counts["total_scored"] or 0)
    flagged = int(counts["flagged_count"] or 0)
    return {
        "threshold": threshold,
        "total_scored": total_scored,
        "flagged_customers": flagged,
        "flagged_pct": round(flagged / max(1, total_scored) * 100.0, 2),
        "estimated_outreach_cost": round(flagged * outreach_cost_per_customer, 2),
        "validation_precision": nearest.get("precision"),
        "validation_recall": nearest.get("recall"),
        "validation_f1": nearest.get("f1"),
        "threshold_curve": curve,
    }


def get_forecast(engine: Engine, horizon_days: int = 60) -> Dict[str, Any]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_tx = table_ref("core", "transactions", is_pg)
    t_rf = table_ref("ml", "revenue_forecasts", is_pg)
    t_mr = table_ref("ml", "model_runs", is_pg)

    date_expr = "TO_CHAR(DATE_TRUNC('day', transaction_ts), 'YYYY-MM-DD')" if is_pg else "substr(transaction_ts, 1, 10)"

    with engine.connect() as conn:
        hist_rows = conn.execute(
            text(
                f"""
                SELECT
                    {date_expr} AS date,
                    COUNT(*) AS volume,
                    ROUND(SUM(fee_revenue), 2) AS revenue
                FROM {t_tx}
                WHERE status = 'completed'
                GROUP BY 1
                ORDER BY 1 DESC
                LIMIT 60
                """
            )
        ).mappings().all()

        fut_rows = conn.execute(
            text(
                f"""
                SELECT forecast_date AS date, predicted_volume, predicted_revenue, lower_bound, upper_bound
                FROM {t_rf}
                ORDER BY forecast_date ASC
                LIMIT :h
                """
            ),
            {"h": min(90, max(7, horizon_days))},
        ).mappings().all()

        mr = conn.execute(
            text(
                f"""
                SELECT metrics_json FROM {t_mr}
                WHERE task_type = 'revenue_forecast'
                ORDER BY is_production DESC, trained_at DESC
                LIMIT 1
                """
            )
        ).mappings().first()

    metrics_doc = _parse_json(mr["metrics_json"], {}) if mr else {}
    return {
        "history": [
            {"date": r["date"], "volume": int(r["volume"]), "revenue": float(r["revenue"] or 0.0)}
            for r in reversed(hist_rows)
        ],
        "forecast": [
            {
                "date": str(r["date"]),
                "predicted_volume": int(r["predicted_volume"]),
                "predicted_revenue": float(r["predicted_revenue"]),
                "lower_bound": float(r["lower_bound"]),
                "upper_bound": float(r["upper_bound"]),
            }
            for r in fut_rows
        ],
        "model_metrics": metrics_doc,
    }


def get_anomaly_summary(engine: Engine) -> Dict[str, Any]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_aa = table_ref("ml", "anomaly_alerts", is_pg)
    t_mr = table_ref("ml", "model_runs", is_pg)

    with engine.connect() as conn:
        sev_rows = conn.execute(
            text(
                f"""
                SELECT severity, review_status, COUNT(*) AS cnt, ROUND(SUM(amount), 2) AS total_amount
                FROM {t_aa}
                GROUP BY severity, review_status
                """
            )
        ).mappings().all()

        mr = conn.execute(
            text(
                f"""
                SELECT metrics_json, trained_at FROM {t_mr}
                WHERE task_type = 'anomaly_detection'
                ORDER BY is_production DESC, trained_at DESC
                LIMIT 1
                """
            )
        ).mappings().first()

    metrics_doc = _parse_json(mr["metrics_json"], {}) if mr else {}
    total_alerts = sum(int(r["cnt"]) for r in sev_rows)
    open_alerts = sum(int(r["cnt"]) for r in sev_rows if r["review_status"] == "open")
    total_exposure = round(sum(float(r["total_amount"] or 0.0) for r in sev_rows), 2)
    confirmed = sum(int(r["cnt"]) for r in sev_rows if r["review_status"] == "confirmed_fraud")
    false_pos = sum(int(r["cnt"]) for r in sev_rows if r["review_status"] == "false_positive")

    return {
        "total_alerts": total_alerts,
        "open_alerts": open_alerts,
        "confirmed_fraud": confirmed,
        "false_positives": false_pos,
        "total_flagged_exposure": total_exposure,
        "breakdown": [
            {
                "severity": r["severity"],
                "review_status": r["review_status"],
                "count": int(r["cnt"]),
                "amount": float(r["total_amount"] or 0.0),
            }
            for r in sev_rows
        ],
        "benchmark_metrics": metrics_doc.get("benchmark_comparison", {}),
    }


def get_anomaly_alerts(
    engine: Engine,
    severity: Optional[str] = None,
    review_status: Optional[str] = None,
    min_score: float = 0.0,
    limit: int = 50,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_aa = table_ref("ml", "anomaly_alerts", is_pg)
    t_c = table_ref("core", "customers", is_pg)
    t_r = table_ref("core", "regions", is_pg)

    clauses = ["aa.anomaly_score >= :min_score"]
    params: Dict[str, Any] = {
        "min_score": min_score,
        "limit": min(200, max(1, limit)),
        "offset": max(0, offset),
    }
    if severity:
        clauses.append("aa.severity = :severity")
        params["severity"] = severity
    if review_status:
        clauses.append("aa.review_status = :review_status")
        params["review_status"] = review_status

    sql = f"""
    SELECT
        aa.alert_id,
        aa.source_domain,
        aa.transaction_ref_id,
        aa.event_ts,
        aa.amount,
        aa.anomaly_score,
        aa.severity,
        aa.reason_codes_json,
        aa.review_status,
        aa.reviewer_notes,
        c.external_ref AS customer_ref,
        c.segment AS customer_segment,
        r.region_name
    FROM {t_aa} aa
    LEFT JOIN {t_c} c ON aa.customer_id = c.customer_id
    LEFT JOIN {t_r} r ON c.region_id = r.region_id
    WHERE {' AND '.join(clauses)}
    ORDER BY aa.anomaly_score DESC, aa.event_ts DESC
    LIMIT :limit OFFSET :offset
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()

    return [
        {
            "alert_id": int(r["alert_id"]),
            "source_domain": r["source_domain"],
            "transaction_ref_id": int(r["transaction_ref_id"]),
            "event_ts": str(r["event_ts"]),
            "amount": float(r["amount"]),
            "anomaly_score": float(r["anomaly_score"]),
            "severity": r["severity"],
            "reason_codes": _parse_json(r["reason_codes_json"], []),
            "review_status": r["review_status"],
            "reviewer_notes": r["reviewer_notes"],
            "customer_ref": r["customer_ref"],
            "customer_segment": r["customer_segment"],
            "region_name": r["region_name"],
        }
        for r in rows
    ]


def update_anomaly_alert(
    engine: Engine,
    alert_id: int,
    review_status: str,
    reviewer_notes: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_aa = table_ref("ml", "anomaly_alerts", is_pg)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with engine.begin() as conn:
        res = conn.execute(
            text(
                f"""
                UPDATE {t_aa}
                SET review_status = :status,
                    reviewer_notes = COALESCE(:notes, reviewer_notes),
                    reviewed_at = :ts
                WHERE alert_id = :aid
                """
            ),
            {"status": review_status, "notes": reviewer_notes, "ts": now_iso, "aid": alert_id},
        )
        if res.rowcount == 0:
            return None

    alerts = get_anomaly_alerts(engine, limit=200)
    for a in alerts:
        if a["alert_id"] == alert_id:
            return a
    return {"alert_id": alert_id, "review_status": review_status, "reviewer_notes": reviewer_notes}
