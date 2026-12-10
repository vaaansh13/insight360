"""Unit tests for the AST-validated Read-Only SQL Sandbox."""

import pytest

from backend.app.ai.sql_sandbox import SQLValidationError, validate_and_rewrite_sql


def test_allows_curated_view_select_and_adds_limit():
    sql = "SELECT region_name, SUM(gross_transaction_value) AS gtv FROM ai_views.v_kpi_daily GROUP BY region_name"
    pg_out = validate_and_rewrite_sql(sql, target_dialect="postgres")
    sqlite_out = validate_and_rewrite_sql(sql, target_dialect="sqlite")

    assert "LIMIT 200" in pg_out
    assert "ai_views.v_kpi_daily" in pg_out
    assert "ai_views_v_kpi_daily" in sqlite_out


def test_clamps_excessive_limit():
    sql = "SELECT * FROM ai_views.v_anomaly_queue LIMIT 9999"
    out = validate_and_rewrite_sql(sql, target_dialect="postgres")
    assert "LIMIT 200" in out


def test_allows_cte_referencing_curated_view():
    sql = """
    WITH seg AS (
        SELECT segment, AVG(churn_probability) AS avg_risk
        FROM ai_views.v_customer_risk_summary
        GROUP BY segment
    )
    SELECT segment, avg_risk FROM seg ORDER BY avg_risk DESC LIMIT 10
    """
    out = validate_and_rewrite_sql(sql, target_dialect="postgres")
    assert "WITH seg AS" in out


@pytest.mark.parametrize(
    "malicious_sql",
    [
        "DROP TABLE core.transactions",
        "DELETE FROM ai_views.v_kpi_daily",
        "UPDATE ai_views.v_anomaly_queue SET review_status = 'dismissed'",
        "INSERT INTO core.regions (region_code, region_name) VALUES ('X', 'Y')",
        "SELECT * FROM core.customers LIMIT 10",
        "SELECT * FROM benchmark.card_fraud_txns LIMIT 10",
        "SELECT * FROM ai_views.v_kpi_daily; DROP TABLE core.customers;",
        "SELECT pg_sleep(10) FROM ai_views.v_kpi_daily",
    ],
)
def test_rejects_unsafe_or_disallowed_queries(malicious_sql: str):
    with pytest.raises(SQLValidationError):
        validate_and_rewrite_sql(malicious_sql, target_dialect="postgres")
