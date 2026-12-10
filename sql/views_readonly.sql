-- =============================================================================
-- Insight360: AI Read-Only Views & Least-Privilege Role
-- Purpose: Ensure the AI Business Intelligence Assistant ONLY queries curated,
--          non-sensitive analytical views with strict read-only permissions.
-- =============================================================================

-- 1. Daily Enterprise KPI Rollup
CREATE OR REPLACE VIEW ai_views.v_kpi_daily AS
SELECT
    DATE_TRUNC('day', t.transaction_ts)::date AS tx_date,
    r.region_code,
    r.region_name,
    p.product_line,
    p.product_name,
    t.channel,
    t.status,
    COUNT(*) AS transaction_count,
    SUM(t.amount) AS gross_transaction_value,
    SUM(t.fee_revenue) AS total_fee_revenue,
    ROUND(AVG(t.amount), 2) AS avg_transaction_value
FROM core.transactions t
JOIN core.regions r ON t.region_id = r.region_id
JOIN core.products p ON t.product_id = p.product_id
GROUP BY 1, 2, 3, 4, 5, 6, 7;

-- 2. Customer Segment & Churn Risk Summary (No PII exposed)
CREATE OR REPLACE VIEW ai_views.v_customer_risk_summary AS
WITH latest_churn AS (
    SELECT DISTINCT ON (cp.customer_id)
        cp.customer_id,
        cp.churn_probability,
        cp.risk_band,
        cp.top_drivers_json,
        cp.as_of_date
    FROM ml.churn_predictions cp
    ORDER BY cp.customer_id, cp.as_of_date DESC
)
SELECT
    c.customer_id,
    c.external_ref,
    r.region_name,
    c.segment,
    c.credit_tier,
    c.digital_enrolled,
    c.status AS customer_status,
    c.signup_date,
    lc.churn_probability,
    lc.risk_band,
    lc.top_drivers_json,
    lc.as_of_date AS scored_as_of_date
FROM core.customers c
JOIN core.regions r ON c.region_id = r.region_id
LEFT JOIN latest_churn lc ON c.customer_id = lc.customer_id;

-- 3. Product Performance & Active Accounts
CREATE OR REPLACE VIEW ai_views.v_product_performance AS
SELECT
    p.product_code,
    p.product_name,
    p.product_line,
    p.monthly_fee,
    COUNT(DISTINCT a.account_id) AS total_accounts,
    COUNT(DISTINCT a.account_id) FILTER (WHERE a.account_status = 'open') AS open_accounts,
    COALESCE(SUM(a.current_balance), 0) AS total_balances,
    COALESCE(SUM(t.amount) FILTER (WHERE t.status = 'completed'), 0) AS completed_tx_volume_value,
    COALESCE(SUM(t.fee_revenue) FILTER (WHERE t.status = 'completed'), 0) AS total_fee_revenue
FROM core.products p
LEFT JOIN core.accounts a ON p.product_id = a.product_id
LEFT JOIN core.transactions t ON a.account_id = t.account_id
GROUP BY p.product_id, p.product_code, p.product_name, p.product_line, p.monthly_fee;

-- 4. Anomaly Investigation Queue Summary
CREATE OR REPLACE VIEW ai_views.v_anomaly_queue AS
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
FROM ml.anomaly_alerts aa
LEFT JOIN core.customers c ON aa.customer_id = c.customer_id
LEFT JOIN core.regions r ON c.region_id = r.region_id;

-- 5. Least-Privilege Read-Only Role for AI Assistant
-- Run with superuser / admin privileges during DB initialization.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'insight360_ai_ro') THEN
        CREATE ROLE insight360_ai_ro WITH LOGIN PASSWORD 'CHANGE_ME_IN_ENV';
    END IF;
END
$$;

REVOKE ALL ON ALL TABLES IN SCHEMA core, ml, benchmark, audit FROM insight360_ai_ro;
REVOKE ALL ON SCHEMA core, ml, benchmark, audit FROM insight360_ai_ro;

GRANT USAGE ON SCHEMA ai_views TO insight360_ai_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA ai_views TO insight360_ai_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA ai_views GRANT SELECT ON TABLES TO insight360_ai_ro;

-- Enforce safe execution limits on the AI role
ALTER ROLE insight360_ai_ro SET statement_timeout = '3000ms';
ALTER ROLE insight360_ai_ro SET default_transaction_read_only = on;
