"""Module 1: Enterprise Analytics Engine (parameterized SQL with CTEs & window functions)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import text
from sqlalchemy.engine import Engine

from backend.app.db.database import table_ref


def _build_filters(
    start_date: Optional[str],
    end_date: Optional[str],
    region_code: Optional[str],
    segment: Optional[str],
    product_line: Optional[str],
    channel: Optional[str],
) -> Tuple[str, Dict[str, Any]]:
    clauses = ["1=1"]
    params: Dict[str, Any] = {}
    if start_date:
        clauses.append("t.transaction_ts >= :start_date")
        params["start_date"] = start_date
    if end_date:
        clauses.append("t.transaction_ts <= :end_date")
        params["end_date"] = f"{end_date} 23:59:59"
    if region_code:
        clauses.append("r.region_code = :region_code")
        params["region_code"] = region_code
    if segment:
        clauses.append("c.segment = :segment")
        params["segment"] = segment
    if product_line:
        clauses.append("p.product_line = :product_line")
        params["product_line"] = product_line
    if channel:
        clauses.append("t.channel = :channel")
        params["channel"] = channel
    return " AND ".join(clauses), params


def get_overview(
    engine: Engine,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    region_code: Optional[str] = None,
    segment: Optional[str] = None,
    product_line: Optional[str] = None,
    channel: Optional[str] = None,
) -> Dict[str, Any]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_tx = table_ref("core", "transactions", is_pg)
    t_reg = table_ref("core", "regions", is_pg)
    t_cust = table_ref("core", "customers", is_pg)
    t_prod = table_ref("core", "products", is_pg)

    where_sql, params = _build_filters(start_date, end_date, region_code, segment, product_line, channel)

    sql = f"""
    SELECT
        COUNT(*) AS total_transactions,
        ROUND(COALESCE(SUM(CASE WHEN t.status = 'completed' THEN t.amount ELSE 0 END), 0), 2) AS gross_transaction_value,
        ROUND(COALESCE(SUM(CASE WHEN t.status = 'completed' THEN t.fee_revenue ELSE 0 END), 0), 2) AS total_fee_revenue,
        ROUND(COALESCE(AVG(CASE WHEN t.status = 'completed' THEN t.amount END), 0), 2) AS avg_transaction_value,
        COUNT(DISTINCT t.customer_id) AS active_customers,
        SUM(CASE WHEN t.status IN ('failed', 'reversed') THEN 1 ELSE 0 END) AS exception_count
    FROM {t_tx} t
    JOIN {t_reg} r ON t.region_id = r.region_id
    JOIN {t_cust} c ON t.customer_id = c.customer_id
    JOIN {t_prod} p ON t.product_id = p.product_id
    WHERE {where_sql}
    """
    with engine.connect() as conn:
        row = conn.execute(text(sql), params).mappings().one()

    total_tx = int(row["total_transactions"] or 0)
    exc_cnt = int(row["exception_count"] or 0)
    return {
        "total_transactions": total_tx,
        "gross_transaction_value": float(row["gross_transaction_value"] or 0.0),
        "total_fee_revenue": float(row["total_fee_revenue"] or 0.0),
        "avg_transaction_value": float(row["avg_transaction_value"] or 0.0),
        "active_customers": int(row["active_customers"] or 0),
        "exception_rate_pct": round(exc_cnt / max(1, total_tx) * 100.0, 2),
    }


def get_trends(
    engine: Engine,
    granularity: str = "month",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    region_code: Optional[str] = None,
    segment: Optional[str] = None,
    product_line: Optional[str] = None,
) -> List[Dict[str, Any]]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_tx = table_ref("core", "transactions", is_pg)
    t_reg = table_ref("core", "regions", is_pg)
    t_cust = table_ref("core", "customers", is_pg)
    t_prod = table_ref("core", "products", is_pg)

    where_sql, params = _build_filters(start_date, end_date, region_code, segment, product_line, None)

    if is_pg:
        bucket_expr = {
            "day": "TO_CHAR(DATE_TRUNC('day', t.transaction_ts), 'YYYY-MM-DD')",
            "week": "TO_CHAR(DATE_TRUNC('week', t.transaction_ts), 'YYYY-MM-DD')",
            "month": "TO_CHAR(DATE_TRUNC('month', t.transaction_ts), 'YYYY-MM')",
        }.get(granularity, "TO_CHAR(DATE_TRUNC('month', t.transaction_ts), 'YYYY-MM')")
    else:
        bucket_expr = {
            "day": "substr(t.transaction_ts, 1, 10)",
            "week": "strftime('%Y-W%W', t.transaction_ts)",
            "month": "substr(t.transaction_ts, 1, 7)",
        }.get(granularity, "substr(t.transaction_ts, 1, 7)")

    sql = f"""
    WITH bucketed AS (
        SELECT
            {bucket_expr} AS period,
            COUNT(*) AS tx_count,
            ROUND(COALESCE(SUM(CASE WHEN t.status = 'completed' THEN t.amount ELSE 0 END), 0), 2) AS gtv,
            ROUND(COALESCE(SUM(CASE WHEN t.status = 'completed' THEN t.fee_revenue ELSE 0 END), 0), 2) AS fee_revenue
        FROM {t_tx} t
        JOIN {t_reg} r ON t.region_id = r.region_id
        JOIN {t_cust} c ON t.customer_id = c.customer_id
        JOIN {t_prod} p ON t.product_id = p.product_id
        WHERE {where_sql}
        GROUP BY 1
    )
    SELECT
        period,
        tx_count,
        gtv,
        fee_revenue,
        ROUND(AVG(gtv) OVER (ORDER BY period ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS rolling_3p_gtv,
        LAG(gtv) OVER (ORDER BY period) AS prev_gtv
    FROM bucketed
    ORDER BY period ASC
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()

    results = []
    for r in rows:
        gtv = float(r["gtv"] or 0.0)
        prev = float(r["prev_gtv"]) if r["prev_gtv"] is not None else None
        mom_pct = round((gtv - prev) / prev * 100.0, 2) if prev and prev > 0 else None
        results.append(
            {
                "period": r["period"],
                "tx_count": int(r["tx_count"]),
                "gtv": gtv,
                "fee_revenue": float(r["fee_revenue"] or 0.0),
                "rolling_3p_gtv": float(r["rolling_3p_gtv"] or 0.0),
                "growth_pct": mom_pct,
            }
        )
    return results


def get_breakdown(
    engine: Engine,
    dimension: str = "region",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_tx = table_ref("core", "transactions", is_pg)
    t_reg = table_ref("core", "regions", is_pg)
    t_cust = table_ref("core", "customers", is_pg)
    t_prod = table_ref("core", "products", is_pg)

    dim_expr = {
        "region": "r.region_name",
        "product": "p.product_line",
        "segment": "c.segment",
        "channel": "t.channel",
    }.get(dimension, "r.region_name")

    where_sql, params = _build_filters(start_date, end_date, None, None, None, None)

    sql = f"""
    WITH grouped AS (
        SELECT
            {dim_expr} AS label,
            COUNT(*) AS tx_count,
            COUNT(DISTINCT t.customer_id) AS customers,
            ROUND(COALESCE(SUM(CASE WHEN t.status = 'completed' THEN t.amount ELSE 0 END), 0), 2) AS gtv,
            ROUND(COALESCE(SUM(CASE WHEN t.status = 'completed' THEN t.fee_revenue ELSE 0 END), 0), 2) AS fee_revenue
        FROM {t_tx} t
        JOIN {t_reg} r ON t.region_id = r.region_id
        JOIN {t_cust} c ON t.customer_id = c.customer_id
        JOIN {t_prod} p ON t.product_id = p.product_id
        WHERE {where_sql}
        GROUP BY 1
    )
    SELECT
        label,
        tx_count,
        customers,
        gtv,
        fee_revenue,
        ROUND(gtv * 100.0 / NULLIF(SUM(gtv) OVER (), 0), 2) AS gtv_share_pct
    FROM grouped
    ORDER BY gtv DESC
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()

    return [
        {
            "label": r["label"],
            "tx_count": int(r["tx_count"]),
            "customers": int(r["customers"]),
            "gtv": float(r["gtv"] or 0.0),
            "fee_revenue": float(r["fee_revenue"] or 0.0),
            "gtv_share_pct": float(r["gtv_share_pct"] or 0.0),
        }
        for r in rows
    ]


def get_transactions(
    engine: Engine,
    status_filter: Optional[str] = None,
    region_code: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    is_pg = engine.dialect.name.startswith("postgresql")
    t_tx = table_ref("core", "transactions", is_pg)
    t_reg = table_ref("core", "regions", is_pg)
    t_cust = table_ref("core", "customers", is_pg)
    t_prod = table_ref("core", "products", is_pg)

    clauses = ["1=1"]
    params: Dict[str, Any] = {"limit": min(200, max(1, limit)), "offset": max(0, offset)}
    if status_filter:
        clauses.append("t.status = :status")
        params["status"] = status_filter
    if region_code:
        clauses.append("r.region_code = :region_code")
        params["region_code"] = region_code

    sql = f"""
    SELECT
        t.transaction_id,
        c.external_ref AS customer_ref,
        c.segment,
        r.region_code,
        p.product_name,
        t.transaction_ts,
        t.amount,
        t.fee_revenue,
        t.channel,
        t.merchant_category,
        t.status
    FROM {t_tx} t
    JOIN {t_reg} r ON t.region_id = r.region_id
    JOIN {t_cust} c ON t.customer_id = c.customer_id
    JOIN {t_prod} p ON t.product_id = p.product_id
    WHERE {' AND '.join(clauses)}
    ORDER BY t.transaction_ts DESC
    LIMIT :limit OFFSET :offset
    """
    with engine.connect() as conn:
        rows = conn.execute(text(sql), params).mappings().all()
    return [dict(r) for r in rows]
