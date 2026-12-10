-- =============================================================================
-- Insight360: Enterprise Intelligence & Decision Support Platform
-- Target RDBMS: PostgreSQL 15+
-- Fictional Enterprise Context: Meridian Financial Group (MFG)
-- =============================================================================

-- Separate schemas isolate operational enterprise records, ML outputs,
-- public ML benchmark datasets, safe AI-facing views, and audit logs.
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS ml;
CREATE SCHEMA IF NOT EXISTS benchmark;
CREATE SCHEMA IF NOT EXISTS ai_views;
CREATE SCHEMA IF NOT EXISTS audit;

-- -----------------------------------------------------------------------------
-- 1. CORE ENTERPRISE SCHEMA (Synthetic Meridian Financial Group Ledger)
-- -----------------------------------------------------------------------------

CREATE TABLE core.regions (
    region_id       SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    region_code     VARCHAR(16) NOT NULL UNIQUE,
    region_name     VARCHAR(64) NOT NULL,
    country_code    CHAR(2) NOT NULL DEFAULT 'US',
    timezone_name   VARCHAR(48) NOT NULL DEFAULT 'UTC'
);

CREATE TABLE core.products (
    product_id      SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_code    VARCHAR(24) NOT NULL UNIQUE,
    product_name    VARCHAR(80) NOT NULL,
    product_line    VARCHAR(32) NOT NULL CHECK (
        product_line IN ('Checking', 'Savings', 'Credit Card', 'Personal Loan', 'SMB Payments')
    ),
    monthly_fee     NUMERIC(10, 2) NOT NULL DEFAULT 0.00 CHECK (monthly_fee >= 0),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE core.customers (
    customer_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    external_ref        VARCHAR(32) NOT NULL UNIQUE,
    region_id           SMALLINT NOT NULL REFERENCES core.regions(region_id),
    segment             VARCHAR(24) NOT NULL CHECK (
        segment IN ('Retail', 'Affluent', 'SMB', 'Enterprise')
    ),
    signup_date         DATE NOT NULL,
    age_band            VARCHAR(16) NOT NULL,
    credit_tier         VARCHAR(16) NOT NULL CHECK (
        credit_tier IN ('Prime', 'Near-Prime', 'Subprime', 'Unrated')
    ),
    digital_enrolled    BOOLEAN NOT NULL DEFAULT TRUE,
    status              VARCHAR(16) NOT NULL DEFAULT 'active' CHECK (
        status IN ('active', 'at_risk', 'churned', 'suspended')
    ),
    churned_at          DATE NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE core.accounts (
    account_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id         BIGINT NOT NULL REFERENCES core.customers(customer_id) ON DELETE CASCADE,
    product_id          SMALLINT NOT NULL REFERENCES core.products(product_id),
    opened_date         DATE NOT NULL,
    closed_date         DATE NULL,
    current_balance     NUMERIC(14, 2) NOT NULL DEFAULT 0.00,
    credit_limit        NUMERIC(14, 2) NULL CHECK (credit_limit IS NULL OR credit_limit >= 0),
    account_status      VARCHAR(16) NOT NULL DEFAULT 'open' CHECK (
        account_status IN ('open', 'dormant', 'closed', 'frozen')
    ),
    CHECK (closed_date IS NULL OR closed_date >= opened_date)
);

CREATE TABLE core.transactions (
    transaction_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id          BIGINT NOT NULL REFERENCES core.accounts(account_id),
    customer_id         BIGINT NOT NULL REFERENCES core.customers(customer_id),
    region_id           SMALLINT NOT NULL REFERENCES core.regions(region_id),
    product_id          SMALLINT NOT NULL REFERENCES core.products(product_id),
    transaction_ts      TIMESTAMPTZ NOT NULL,
    amount              NUMERIC(14, 2) NOT NULL CHECK (amount > 0),
    fee_revenue         NUMERIC(10, 2) NOT NULL DEFAULT 0.00 CHECK (fee_revenue >= 0),
    direction           VARCHAR(8) NOT NULL CHECK (direction IN ('debit', 'credit')),
    channel             VARCHAR(16) NOT NULL CHECK (
        channel IN ('mobile', 'web', 'pos', 'atm', 'wire', 'ach')
    ),
    merchant_category   VARCHAR(48) NOT NULL,
    status              VARCHAR(16) NOT NULL CHECK (
        status IN ('completed', 'pending', 'failed', 'reversed')
    ),
    processing_ms       INTEGER NULL CHECK (processing_ms IS NULL OR processing_ms >= 0)
);

-- Core analytical indexes
CREATE INDEX idx_customers_region_segment ON core.customers (region_id, segment, status);
CREATE INDEX idx_accounts_customer ON core.accounts (customer_id, product_id);
CREATE INDEX idx_tx_ts ON core.transactions (transaction_ts DESC);
CREATE INDEX idx_tx_customer_ts ON core.transactions (customer_id, transaction_ts DESC);
CREATE INDEX idx_tx_region_ts ON core.transactions (region_id, transaction_ts DESC);
CREATE INDEX idx_tx_product_ts ON core.transactions (product_id, transaction_ts DESC);
CREATE INDEX idx_tx_status ON core.transactions (status) WHERE status <> 'completed';

-- -----------------------------------------------------------------------------
-- 2. ML & INTELLIGENCE SCHEMA (Model Registry, Predictions, Anomalies)
-- -----------------------------------------------------------------------------

CREATE TABLE ml.model_runs (
    model_run_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_name          VARCHAR(64) NOT NULL,
    task_type           VARCHAR(32) NOT NULL CHECK (
        task_type IN ('churn_prediction', 'anomaly_detection', 'revenue_forecast')
    ),
    dataset_source      VARCHAR(64) NOT NULL,
    algorithm           VARCHAR(48) NOT NULL,
    version_tag         VARCHAR(32) NOT NULL,
    metrics_json        JSONB NOT NULL,
    hyperparams_json    JSONB NOT NULL DEFAULT '{}'::jsonb,
    artifact_path       TEXT NOT NULL,
    is_production       BOOLEAN NOT NULL DEFAULT FALSE,
    trained_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ml.churn_predictions (
    prediction_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_run_id        BIGINT NOT NULL REFERENCES ml.model_runs(model_run_id),
    customer_id         BIGINT NOT NULL REFERENCES core.customers(customer_id) ON DELETE CASCADE,
    as_of_date          DATE NOT NULL,
    churn_probability   NUMERIC(5, 4) NOT NULL CHECK (churn_probability BETWEEN 0 AND 1),
    risk_band           VARCHAR(16) NOT NULL CHECK (risk_band IN ('Low', 'Medium', 'High', 'Critical')),
    top_drivers_json    JSONB NOT NULL, -- e.g. [{"feature": "tx_drop_30d", "impact": 0.24}, ...]
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_run_id, customer_id, as_of_date)
);

CREATE TABLE ml.anomaly_alerts (
    alert_id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_run_id        BIGINT NOT NULL REFERENCES ml.model_runs(model_run_id),
    source_domain       VARCHAR(24) NOT NULL CHECK (
        source_domain IN ('enterprise_tx', 'card_fraud_benchmark')
    ),
    transaction_ref_id  BIGINT NOT NULL, -- core.transactions.transaction_id or benchmark.card_fraud_txns.row_id
    customer_id         BIGINT NULL REFERENCES core.customers(customer_id),
    event_ts            TIMESTAMPTZ NOT NULL,
    amount              NUMERIC(14, 2) NOT NULL,
    anomaly_score       NUMERIC(6, 4) NOT NULL CHECK (anomaly_score BETWEEN 0 AND 1),
    severity            VARCHAR(16) NOT NULL CHECK (severity IN ('Low', 'Medium', 'High', 'Critical')),
    reason_codes_json   JSONB NOT NULL, -- e.g. [{"rule": "amount_zscore", "value": 4.8}, ...]
    review_status       VARCHAR(24) NOT NULL DEFAULT 'open' CHECK (
        review_status IN ('open', 'investigating', 'confirmed_fraud', 'false_positive', 'dismissed')
    ),
    reviewer_notes      TEXT NULL,
    reviewed_at         TIMESTAMPTZ NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE ml.revenue_forecasts (
    forecast_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_run_id        BIGINT NOT NULL REFERENCES ml.model_runs(model_run_id),
    forecast_date       DATE NOT NULL,
    region_id           SMALLINT NULL REFERENCES core.regions(region_id),
    predicted_volume    BIGINT NOT NULL CHECK (predicted_volume >= 0),
    predicted_revenue   NUMERIC(14, 2) NOT NULL CHECK (predicted_revenue >= 0),
    lower_bound         NUMERIC(14, 2) NOT NULL,
    upper_bound         NUMERIC(14, 2) NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_churn_as_of_prob ON ml.churn_predictions (as_of_date DESC, churn_probability DESC);
CREATE INDEX idx_anomaly_review_score ON ml.anomaly_alerts (review_status, anomaly_score DESC);
CREATE INDEX idx_anomaly_event_ts ON ml.anomaly_alerts (event_ts DESC);

-- -----------------------------------------------------------------------------
-- 3. BENCHMARK SCHEMA (Isolated Public Datasets for Reproducible ML)
-- -----------------------------------------------------------------------------

-- Source: Kaggle Credit Card Fraud Detection (ULB)
CREATE TABLE benchmark.card_fraud_txns (
    row_id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    time_offset_sec     INTEGER NOT NULL,
    v1 DOUBLE PRECISION, v2 DOUBLE PRECISION, v3 DOUBLE PRECISION, v4 DOUBLE PRECISION,
    v5 DOUBLE PRECISION, v6 DOUBLE PRECISION, v7 DOUBLE PRECISION, v8 DOUBLE PRECISION,
    v9 DOUBLE PRECISION, v10 DOUBLE PRECISION, v11 DOUBLE PRECISION, v12 DOUBLE PRECISION,
    v13 DOUBLE PRECISION, v14 DOUBLE PRECISION, v15 DOUBLE PRECISION, v16 DOUBLE PRECISION,
    v17 DOUBLE PRECISION, v18 DOUBLE PRECISION, v19 DOUBLE PRECISION, v20 DOUBLE PRECISION,
    v21 DOUBLE PRECISION, v22 DOUBLE PRECISION, v23 DOUBLE PRECISION, v24 DOUBLE PRECISION,
    v25 DOUBLE PRECISION, v26 DOUBLE PRECISION, v27 DOUBLE PRECISION, v28 DOUBLE PRECISION,
    amount              NUMERIC(12, 2) NOT NULL,
    is_fraud            SMALLINT NOT NULL CHECK (is_fraud IN (0, 1))
);

-- Source: Kaggle Telco Customer Churn (Retention Benchmark)
CREATE TABLE benchmark.churn_profiles (
    row_id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_customer_id  VARCHAR(32) NOT NULL UNIQUE,
    tenure_months       INTEGER NOT NULL CHECK (tenure_months >= 0),
    contract_type       VARCHAR(32) NOT NULL,
    payment_method      VARCHAR(48) NOT NULL,
    paperless_billing   BOOLEAN NOT NULL,
    monthly_charges     NUMERIC(10, 2) NOT NULL,
    total_charges       NUMERIC(12, 2) NOT NULL,
    service_count       SMALLINT NOT NULL DEFAULT 0,
    has_tech_support    BOOLEAN NOT NULL DEFAULT FALSE,
    churned             BOOLEAN NOT NULL
);

-- Source: UCI Bank Marketing Dataset (Behaviour & Campaign Response)
CREATE TABLE benchmark.bank_marketing_leads (
    row_id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    age                 SMALLINT NOT NULL,
    job                 VARCHAR(32) NOT NULL,
    marital_status      VARCHAR(16) NOT NULL,
    education           VARCHAR(32) NOT NULL,
    has_default         BOOLEAN NOT NULL,
    balance             NUMERIC(12, 2) NOT NULL,
    has_housing_loan    BOOLEAN NOT NULL,
    has_personal_loan   BOOLEAN NOT NULL,
    contact_channel     VARCHAR(16) NOT NULL,
    campaign_contacts   SMALLINT NOT NULL,
    previous_outcome    VARCHAR(16) NOT NULL,
    subscribed_deposit  BOOLEAN NOT NULL
);

-- -----------------------------------------------------------------------------
-- 4. AUDIT SCHEMA (ETL & AI Query Governance)
-- -----------------------------------------------------------------------------

CREATE TABLE audit.etl_runs (
    etl_run_id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pipeline_name       VARCHAR(64) NOT NULL,
    status              VARCHAR(16) NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    rows_read           INTEGER NOT NULL DEFAULT 0,
    rows_written        INTEGER NOT NULL DEFAULT 0,
    rows_rejected       INTEGER NOT NULL DEFAULT 0,
    error_message       TEXT NULL,
    started_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at         TIMESTAMPTZ NULL
);

CREATE TABLE audit.ai_query_logs (
    query_log_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_question       TEXT NOT NULL,
    intent_class        VARCHAR(32) NOT NULL,
    generated_sql       TEXT NULL,
    validation_passed   BOOLEAN NOT NULL,
    rejection_reason    TEXT NULL,
    execution_ms        INTEGER NULL,
    rows_returned       INTEGER NULL,
    model_used          VARCHAR(64) NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
