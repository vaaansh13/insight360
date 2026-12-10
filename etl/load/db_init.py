"""Initialize database schema and read-only AI views for PostgreSQL or SQLite."""

from __future__ import annotations

from pathlib import Path
from sqlalchemy import text
from sqlalchemy.engine import Engine

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SQLITE_SCHEMA_DDL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS core_regions (
    region_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    region_code     TEXT NOT NULL UNIQUE,
    region_name     TEXT NOT NULL,
    country_code    TEXT NOT NULL DEFAULT 'US',
    timezone_name   TEXT NOT NULL DEFAULT 'UTC'
);

CREATE TABLE IF NOT EXISTS core_products (
    product_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    product_code    TEXT NOT NULL UNIQUE,
    product_name    TEXT NOT NULL,
    product_line    TEXT NOT NULL CHECK (
        product_line IN ('Checking', 'Savings', 'Credit Card', 'Personal Loan', 'SMB Payments')
    ),
    monthly_fee     NUMERIC NOT NULL DEFAULT 0.00 CHECK (monthly_fee >= 0),
    is_active       INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS core_customers (
    customer_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    external_ref        TEXT NOT NULL UNIQUE,
    region_id           INTEGER NOT NULL REFERENCES core_regions(region_id),
    segment             TEXT NOT NULL CHECK (segment IN ('Retail', 'Affluent', 'SMB', 'Enterprise')),
    signup_date         TEXT NOT NULL,
    age_band            TEXT NOT NULL,
    credit_tier         TEXT NOT NULL CHECK (credit_tier IN ('Prime', 'Near-Prime', 'Subprime', 'Unrated')),
    digital_enrolled    INTEGER NOT NULL DEFAULT 1,
    status              TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'at_risk', 'churned', 'suspended')),
    churned_at          TEXT NULL,
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS core_accounts (
    account_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id         INTEGER NOT NULL REFERENCES core_customers(customer_id) ON DELETE CASCADE,
    product_id          INTEGER NOT NULL REFERENCES core_products(product_id),
    opened_date         TEXT NOT NULL,
    closed_date         TEXT NULL,
    current_balance     NUMERIC NOT NULL DEFAULT 0.00,
    credit_limit        NUMERIC NULL CHECK (credit_limit IS NULL OR credit_limit >= 0),
    account_status      TEXT NOT NULL DEFAULT 'open' CHECK (account_status IN ('open', 'dormant', 'closed', 'frozen'))
);

CREATE TABLE IF NOT EXISTS core_transactions (
    transaction_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id          INTEGER NOT NULL REFERENCES core_accounts(account_id),
    customer_id         INTEGER NOT NULL REFERENCES core_customers(customer_id),
    region_id           INTEGER NOT NULL REFERENCES core_regions(region_id),
    product_id          INTEGER NOT NULL REFERENCES core_products(product_id),
    transaction_ts      TEXT NOT NULL,
    amount              NUMERIC NOT NULL CHECK (amount > 0),
    fee_revenue         NUMERIC NOT NULL DEFAULT 0.00 CHECK (fee_revenue >= 0),
    direction           TEXT NOT NULL CHECK (direction IN ('debit', 'credit')),
    channel             TEXT NOT NULL CHECK (channel IN ('mobile', 'web', 'pos', 'atm', 'wire', 'ach')),
    merchant_category   TEXT NOT NULL,
    status              TEXT NOT NULL CHECK (status IN ('completed', 'pending', 'failed', 'reversed')),
    processing_ms       INTEGER NULL CHECK (processing_ms IS NULL OR processing_ms >= 0)
);

CREATE INDEX IF NOT EXISTS idx_customers_region_segment ON core_customers (region_id, segment, status);
CREATE INDEX IF NOT EXISTS idx_accounts_customer ON core_accounts (customer_id, product_id);
CREATE INDEX IF NOT EXISTS idx_tx_ts ON core_transactions (transaction_ts DESC);
CREATE INDEX IF NOT EXISTS idx_tx_customer_ts ON core_transactions (customer_id, transaction_ts DESC);
CREATE INDEX IF NOT EXISTS idx_tx_region_ts ON core_transactions (region_id, transaction_ts DESC);
CREATE INDEX IF NOT EXISTS idx_tx_product_ts ON core_transactions (product_id, transaction_ts DESC);

CREATE TABLE IF NOT EXISTS ml_model_runs (
    model_run_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    model_name          TEXT NOT NULL,
    task_type           TEXT NOT NULL CHECK (task_type IN ('churn_prediction', 'anomaly_detection', 'revenue_forecast')),
    dataset_source      TEXT NOT NULL,
    algorithm           TEXT NOT NULL,
    version_tag         TEXT NOT NULL,
    metrics_json        TEXT NOT NULL,
    hyperparams_json    TEXT NOT NULL DEFAULT '{}',
    artifact_path       TEXT NOT NULL,
    is_production       INTEGER NOT NULL DEFAULT 0,
    trained_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ml_churn_predictions (
    prediction_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    model_run_id        INTEGER NOT NULL REFERENCES ml_model_runs(model_run_id),
    customer_id         INTEGER NOT NULL REFERENCES core_customers(customer_id) ON DELETE CASCADE,
    as_of_date          TEXT NOT NULL,
    churn_probability   NUMERIC NOT NULL CHECK (churn_probability BETWEEN 0 AND 1),
    risk_band           TEXT NOT NULL CHECK (risk_band IN ('Low', 'Medium', 'High', 'Critical')),
    top_drivers_json    TEXT NOT NULL,
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (model_run_id, customer_id, as_of_date)
);

CREATE TABLE IF NOT EXISTS ml_anomaly_alerts (
    alert_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    model_run_id        INTEGER NOT NULL REFERENCES ml_model_runs(model_run_id),
    source_domain       TEXT NOT NULL CHECK (source_domain IN ('enterprise_tx', 'card_fraud_benchmark')),
    transaction_ref_id  INTEGER NOT NULL,
    customer_id         INTEGER NULL REFERENCES core_customers(customer_id),
    event_ts            TEXT NOT NULL,
    amount              NUMERIC NOT NULL,
    anomaly_score       NUMERIC NOT NULL CHECK (anomaly_score BETWEEN 0 AND 1),
    severity            TEXT NOT NULL CHECK (severity IN ('Low', 'Medium', 'High', 'Critical')),
    reason_codes_json   TEXT NOT NULL,
    review_status       TEXT NOT NULL DEFAULT 'open' CHECK (
        review_status IN ('open', 'investigating', 'confirmed_fraud', 'false_positive', 'dismissed')
    ),
    reviewer_notes      TEXT NULL,
    reviewed_at         TEXT NULL,
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ml_revenue_forecasts (
    forecast_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    model_run_id        INTEGER NOT NULL REFERENCES ml_model_runs(model_run_id),
    forecast_date       TEXT NOT NULL,
    region_id           INTEGER NULL REFERENCES core_regions(region_id),
    predicted_volume    INTEGER NOT NULL CHECK (predicted_volume >= 0),
    predicted_revenue   NUMERIC NOT NULL CHECK (predicted_revenue >= 0),
    lower_bound         NUMERIC NOT NULL,
    upper_bound         NUMERIC NOT NULL,
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_churn_as_of_prob ON ml_churn_predictions (as_of_date DESC, churn_probability DESC);
CREATE INDEX IF NOT EXISTS idx_anomaly_review_score ON ml_anomaly_alerts (review_status, anomaly_score DESC);

CREATE TABLE IF NOT EXISTS benchmark_card_fraud_txns (
    row_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    time_offset_sec     INTEGER NOT NULL,
    v1 REAL, v2 REAL, v3 REAL, v4 REAL, v5 REAL, v6 REAL, v7 REAL,
    v8 REAL, v9 REAL, v10 REAL, v11 REAL, v12 REAL, v13 REAL, v14 REAL,
    v15 REAL, v16 REAL, v17 REAL, v18 REAL, v19 REAL, v20 REAL, v21 REAL,
    v22 REAL, v23 REAL, v24 REAL, v25 REAL, v26 REAL, v27 REAL, v28 REAL,
    amount              NUMERIC NOT NULL,
    is_fraud            INTEGER NOT NULL CHECK (is_fraud IN (0, 1))
);

CREATE TABLE IF NOT EXISTS benchmark_churn_profiles (
    row_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source_customer_id  TEXT NOT NULL UNIQUE,
    tenure_months       INTEGER NOT NULL CHECK (tenure_months >= 0),
    contract_type       TEXT NOT NULL,
    payment_method      TEXT NOT NULL,
    paperless_billing   INTEGER NOT NULL,
    monthly_charges     NUMERIC NOT NULL,
    total_charges       NUMERIC NOT NULL,
    service_count       INTEGER NOT NULL DEFAULT 0,
    has_tech_support    INTEGER NOT NULL DEFAULT 0,
    churned             INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS benchmark_bank_marketing_leads (
    row_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    age                 INTEGER NOT NULL,
    job                 TEXT NOT NULL,
    marital_status      TEXT NOT NULL,
    education           TEXT NOT NULL,
    has_default         INTEGER NOT NULL,
    balance             NUMERIC NOT NULL,
    has_housing_loan    INTEGER NOT NULL,
    has_personal_loan   INTEGER NOT NULL,
    contact_channel     TEXT NOT NULL,
    campaign_contacts   INTEGER NOT NULL,
    previous_outcome    TEXT NOT NULL,
    subscribed_deposit  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_etl_runs (
    etl_run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    pipeline_name       TEXT NOT NULL,
    status              TEXT NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    rows_read           INTEGER NOT NULL DEFAULT 0,
    rows_written        INTEGER NOT NULL DEFAULT 0,
    rows_rejected       INTEGER NOT NULL DEFAULT 0,
    error_message       TEXT NULL,
    started_at          TEXT NOT NULL DEFAULT (datetime('now')),
    finished_at         TEXT NULL
);

CREATE TABLE IF NOT EXISTS audit_ai_query_logs (
    query_log_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_question       TEXT NOT NULL,
    intent_class        TEXT NOT NULL,
    generated_sql       TEXT NULL,
    validation_passed   INTEGER NOT NULL,
    rejection_reason    TEXT NULL,
    execution_ms        INTEGER NULL,
    rows_returned       INTEGER NULL,
    model_used          TEXT NOT NULL,
    created_at          TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE VIEW IF NOT EXISTS ai_views_v_kpi_daily AS
SELECT
    substr(t.transaction_ts, 1, 10) AS tx_date,
    r.region_code,
    r.region_name,
    p.product_line,
    p.product_name,
    t.channel,
    t.status,
    COUNT(*) AS transaction_count,
    ROUND(SUM(t.amount), 2) AS gross_transaction_value,
    ROUND(SUM(t.fee_revenue), 2) AS total_fee_revenue,
    ROUND(AVG(t.amount), 2) AS avg_transaction_value
FROM core_transactions t
JOIN core_regions r ON t.region_id = r.region_id
JOIN core_products p ON t.product_id = p.product_id
GROUP BY 1, 2, 3, 4, 5, 6, 7;

CREATE VIEW IF NOT EXISTS ai_views_v_customer_risk_summary AS
SELECT
    c.customer_id,
    c.external_ref,
    r.region_name,
    c.segment,
    c.credit_tier,
    c.digital_enrolled,
    c.status AS customer_status,
    c.signup_date,
    cp.churn_probability,
    cp.risk_band,
    cp.top_drivers_json,
    cp.as_of_date AS scored_as_of_date
FROM core_customers c
JOIN core_regions r ON c.region_id = r.region_id
LEFT JOIN ml_churn_predictions cp ON cp.prediction_id = (
    SELECT cp2.prediction_id
    FROM ml_churn_predictions cp2
    WHERE cp2.customer_id = c.customer_id
    ORDER BY cp2.as_of_date DESC, cp2.prediction_id DESC
    LIMIT 1
);

CREATE VIEW IF NOT EXISTS ai_views_v_product_performance AS
SELECT
    p.product_code,
    p.product_name,
    p.product_line,
    p.monthly_fee,
    COUNT(DISTINCT a.account_id) AS total_accounts,
    COUNT(DISTINCT CASE WHEN a.account_status = 'open' THEN a.account_id END) AS open_accounts,
    ROUND(COALESCE(SUM(a.current_balance), 0), 2) AS total_balances,
    ROUND(COALESCE(SUM(CASE WHEN t.status = 'completed' THEN t.amount ELSE 0 END), 0), 2) AS completed_tx_volume_value,
    ROUND(COALESCE(SUM(CASE WHEN t.status = 'completed' THEN t.fee_revenue ELSE 0 END), 0), 2) AS total_fee_revenue
FROM core_products p
LEFT JOIN core_accounts a ON p.product_id = a.product_id
LEFT JOIN core_transactions t ON a.account_id = t.account_id
GROUP BY p.product_id, p.product_code, p.product_name, p.product_line, p.monthly_fee;

CREATE VIEW IF NOT EXISTS ai_views_v_anomaly_queue AS
SELECT
    aa.alert_id,
    aa.source_domain,
    aa.event_ts,
    aa.amount,
    aa.anomaly_score,
    aa.severity,
    aa.review_status,
    aa.reason_codes_json,
    c.segment AS customer_segment,
    r.region_name
FROM ml_anomaly_alerts aa
LEFT JOIN core_customers c ON aa.customer_id = c.customer_id
LEFT JOIN core_regions r ON c.region_id = r.region_id;
"""


def init_database(engine: Engine) -> None:
    """Apply DDL statements matching the target engine dialect."""
    is_postgres = engine.dialect.name.startswith("postgresql")
    if is_postgres:
        schema_sql = (PROJECT_ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")
        views_sql = (PROJECT_ROOT / "sql" / "views_readonly.sql").read_text(encoding="utf-8")
        with engine.begin() as conn:
            conn.exec_driver_sql(schema_sql)
            conn.exec_driver_sql(views_sql)
    else:
        raw_conn = engine.raw_connection()
        try:
            raw_conn.executescript(SQLITE_SCHEMA_DDL)
            raw_conn.commit()
        finally:
            raw_conn.close()
