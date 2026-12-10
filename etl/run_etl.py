"""End-to-end ETL runner: initialize schema, validate data, and load DB tables."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from backend.app.core.config import get_settings
from backend.app.db.database import get_rw_engine, table_ref
from etl.extract.load_benchmarks import load_public_benchmarks
from etl.load.db_init import init_database
from etl.synthetic.generate_mfg_data import generate_mfg_enterprise_data
from etl.transform.validators import validate_customers, validate_transactions


def _truncate_or_clear(engine: Engine, is_postgres: bool) -> None:
    """Reset core & benchmark tables cleanly for idempotent ETL runs."""
    ordered = [
        ("ml", "anomaly_alerts"),
        ("ml", "churn_predictions"),
        ("ml", "revenue_forecasts"),
        ("core", "transactions"),
        ("core", "accounts"),
        ("core", "customers"),
        ("core", "products"),
        ("core", "regions"),
        ("benchmark", "card_fraud_txns"),
        ("benchmark", "churn_profiles"),
        ("benchmark", "bank_marketing_leads"),
    ]
    with engine.begin() as conn:
        for schema, tbl in ordered:
            target = table_ref(schema, tbl, is_postgres)
            if is_postgres:
                conn.execute(text(f"TRUNCATE TABLE {target} RESTART IDENTITY CASCADE"))
            else:
                conn.execute(text(f"DELETE FROM {target}"))


def _load_df(engine: Engine, df: pd.DataFrame, schema: str, table: str, is_postgres: bool) -> int:
    if df.empty:
        return 0
    if is_postgres:
        df.to_sql(table, con=engine, schema=schema, if_exists="append", index=False, chunksize=5000, method="multi")
    else:
        df.to_sql(f"{schema}_{table}", con=engine, if_exists="append", index=False, chunksize=5000)
    return len(df)


def _record_etl_audit(
    engine: Engine,
    is_postgres: bool,
    pipeline_name: str,
    status: str,
    rows_read: int,
    rows_written: int,
    rows_rejected: int,
    error_message: str | None = None,
) -> None:
    tbl = table_ref("audit", "etl_runs", is_postgres)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with engine.begin() as conn:
        conn.execute(
            text(
                f"""
                INSERT INTO {tbl}
                (pipeline_name, status, rows_read, rows_written, rows_rejected, error_message, started_at, finished_at)
                VALUES (:name, :status, :r_read, :r_written, :r_rej, :err, :ts, :ts)
                """
            ),
            {
                "name": pipeline_name,
                "status": status,
                "r_read": rows_read,
                "r_written": rows_written,
                "r_rej": rows_rejected,
                "err": error_message,
                "ts": now_iso,
            },
        )


def run_etl(
    database_url: str | None = None,
    n_customers: int = 2400,
    n_months: int = 24,
) -> Dict[str, object]:
    """Execute full ETL pipeline and return ingestion summary."""
    settings = get_settings()
    engine = get_rw_engine(database_url)
    is_postgres = engine.dialect.name.startswith("postgresql")

    init_database(engine)
    _truncate_or_clear(engine, is_postgres)

    # 1. Synthetic MFG Enterprise Data
    mfg = generate_mfg_enterprise_data(n_customers=n_customers, n_months=n_months)
    cust_valid, cust_rej = validate_customers(mfg["customers"])
    tx_valid, tx_rej = validate_transactions(mfg["transactions"])

    total_read = (
        len(mfg["regions"])
        + len(mfg["products"])
        + len(mfg["customers"])
        + len(mfg["accounts"])
        + len(mfg["transactions"])
    )
    written = 0
    written += _load_df(engine, mfg["regions"], "core", "regions", is_postgres)
    written += _load_df(engine, mfg["products"], "core", "products", is_postgres)
    written += _load_df(engine, cust_valid, "core", "customers", is_postgres)
    written += _load_df(engine, mfg["accounts"], "core", "accounts", is_postgres)
    written += _load_df(engine, tx_valid, "core", "transactions", is_postgres)

    _record_etl_audit(
        engine,
        is_postgres,
        "mfg_enterprise_etl",
        "succeeded",
        total_read,
        written,
        cust_rej + tx_rej,
    )

    # 2. Public Benchmarks
    df_fraud, df_churn, df_bank, sources = load_public_benchmarks(Path(settings.raw_data_dir))
    b_read = len(df_fraud) + len(df_churn) + len(df_bank)
    b_written = 0
    b_written += _load_df(engine, df_fraud, "benchmark", "card_fraud_txns", is_postgres)
    b_written += _load_df(engine, df_churn, "benchmark", "churn_profiles", is_postgres)
    b_written += _load_df(engine, df_bank, "benchmark", "bank_marketing_leads", is_postgres)

    _record_etl_audit(
        engine,
        is_postgres,
        f"public_benchmarks ({sources['card_fraud']}, {sources['churn_profiles']})",
        "succeeded",
        b_read,
        b_written,
        0,
    )

    return {
        "dialect": engine.dialect.name,
        "core_rows_written": written,
        "core_rows_rejected": cust_rej + tx_rej,
        "benchmark_rows_written": b_written,
        "benchmark_sources": sources,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Insight360 ETL Pipeline")
    parser.add_argument("--customers", type=int, default=2400)
    parser.add_argument("--months", type=int, default=24)
    args = parser.parse_args()
    summary = run_etl(n_customers=args.customers, n_months=args.months)
    print("ETL Complete:", summary)
