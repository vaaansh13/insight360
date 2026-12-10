"""Database engines, read-only AI connection, and dialect-aware table helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from backend.app.core.config import get_settings


def _build_sqlite_ro_url(rw_url: str) -> str:
    """Convert a standard sqlite:///path URL into a strict read-only URI."""
    raw_path = rw_url.replace("sqlite:///", "", 1)
    resolved = Path(raw_path).resolve().as_posix()
    return f"sqlite:///file:{resolved}?mode=ro&uri=true"


def get_rw_engine(database_url: str | None = None) -> Engine:
    """Return the read-write SQLAlchemy engine for ETL, ML scoring, and API mutations."""
    settings = get_settings()
    url = database_url or settings.database_url
    if url.startswith("sqlite"):
        db_file = Path(url.replace("sqlite:///", "", 1))
        db_file.parent.mkdir(parents=True, exist_ok=True)
        return create_engine(url, connect_args={"check_same_thread": False}, future=True)
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10, future=True)


def get_ai_ro_engine(database_url: str | None = None) -> Engine:
    """Return a strictly read-only SQLAlchemy engine for the AI BI Assistant."""
    settings = get_settings()
    if database_url:
        if database_url.startswith("sqlite"):
            return create_engine(
                _build_sqlite_ro_url(database_url),
                connect_args={"check_same_thread": False, "uri": True},
                future=True,
            )
        return create_engine(database_url, pool_pre_ping=True, future=True)

    if settings.ai_readonly_database_url:
        url = settings.ai_readonly_database_url
        if url.startswith("sqlite"):
            return create_engine(
                url,
                connect_args={"check_same_thread": False, "uri": True},
                future=True,
            )
        return create_engine(url, pool_pre_ping=True, future=True)

    if settings.is_postgres:
        return create_engine(settings.database_url, pool_pre_ping=True, future=True)

    return create_engine(
        _build_sqlite_ro_url(settings.database_url),
        connect_args={"check_same_thread": False, "uri": True},
        future=True,
    )


def table_ref(schema: str, table: str, is_postgres: bool) -> str:
    """Resolve schema-qualified table/view names across PostgreSQL and SQLite."""
    return f"{schema}.{table}" if is_postgres else f"{schema}_{table}"


def table_map(is_postgres: bool) -> Dict[str, str]:
    """Convenience dictionary of core, ml, benchmark, audit, and ai_views names."""
    pairs = [
        ("core", "regions"),
        ("core", "products"),
        ("core", "customers"),
        ("core", "accounts"),
        ("core", "transactions"),
        ("ml", "model_runs"),
        ("ml", "churn_predictions"),
        ("ml", "anomaly_alerts"),
        ("ml", "revenue_forecasts"),
        ("benchmark", "card_fraud_txns"),
        ("benchmark", "churn_profiles"),
        ("benchmark", "bank_marketing_leads"),
        ("audit", "etl_runs"),
        ("audit", "ai_query_logs"),
        ("ai_views", "v_kpi_daily"),
        ("ai_views", "v_customer_risk_summary"),
        ("ai_views", "v_product_performance"),
        ("ai_views", "v_anomaly_queue"),
    ]
    return {f"{s}.{t}": table_ref(s, t, is_postgres) for s, t in pairs}


def check_db_health(engine: Engine) -> bool:
    """Verify database connectivity."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
