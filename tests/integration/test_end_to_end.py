"""End-to-end integration test: ETL -> ML Training -> FastAPI Endpoints -> AI Sandbox."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.main import app
from etl.run_etl import run_etl
from ml.training.run_all import run_all_models


@pytest.fixture(scope="module")
def seeded_client(tmp_path_factory):
    db_dir = tmp_path_factory.mktemp("db")
    art_dir = tmp_path_factory.mktemp("artifacts")
    db_path = (db_dir / "test_insight360.db").as_posix()
    db_url = f"sqlite:///{db_path}"

    os.environ["DATABASE_URL"] = db_url
    os.environ["LLM_PROVIDER"] = "fallback"
    get_settings.cache_clear()
    settings = get_settings()
    settings.ml_artifacts_dir = Path(art_dir)

    etl_res = run_etl(database_url=db_url, n_customers=220, n_months=10)
    assert etl_res["core_rows_written"] > 500

    ml_res = run_all_models(database_url=db_url)
    assert ml_res["churn"]["scored_customers"] == 220
    assert ml_res["anomaly"]["alerts_persisted"] > 0
    assert ml_res["forecast"]["forecast_days"] == 90

    client = TestClient(app)
    yield client

    get_settings.cache_clear()


def _auth_header(client: TestClient) -> dict:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "exec@meridian.demo", "password": "insight360-exec"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_auth_guard(seeded_client: TestClient):
    ui = seeded_client.get("/")
    assert ui.status_code == 200
    assert "Insight360" in ui.text

    h = seeded_client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["rw_db_connected"] is True
    assert h.json()["ai_ro_db_connected"] is True

    unauth = seeded_client.get("/api/v1/analytics/overview")
    assert unauth.status_code == 401


def test_module1_analytics_endpoints(seeded_client: TestClient):
    headers = _auth_header(seeded_client)
    ov = seeded_client.get("/api/v1/analytics/overview", headers=headers)
    assert ov.status_code == 200
    assert ov.json()["total_transactions"] > 0
    assert ov.json()["gross_transaction_value"] > 0

    tr = seeded_client.get("/api/v1/analytics/trends?granularity=month", headers=headers)
    assert tr.status_code == 200
    assert len(tr.json()) > 0

    br = seeded_client.get("/api/v1/analytics/breakdown?dimension=region", headers=headers)
    assert br.status_code == 200
    assert len(br.json()) == 5


def test_module2_churn_and_forecast(seeded_client: TestClient):
    headers = _auth_header(seeded_client)
    summary = seeded_client.get("/api/v1/intelligence/churn/summary", headers=headers)
    assert summary.status_code == 200
    assert len(summary.json()["segment_risk"]) == 4

    sim = seeded_client.post(
        "/api/v1/intelligence/churn/simulate-threshold",
        json={"threshold": 0.45, "outreach_cost_per_customer": 30.0},
        headers=headers,
    )
    assert sim.status_code == 200
    assert "flagged_customers" in sim.json()

    fc = seeded_client.get("/api/v1/intelligence/forecast?horizon_days=30", headers=headers)
    assert fc.status_code == 200
    assert len(fc.json()["forecast"]) == 30


def test_module4_anomalies_and_review_workflow(seeded_client: TestClient):
    headers = _auth_header(seeded_client)
    alerts = seeded_client.get("/api/v1/anomalies/alerts?limit=5", headers=headers)
    assert alerts.status_code == 200
    rows = alerts.json()
    assert len(rows) > 0

    aid = rows[0]["alert_id"]
    upd = seeded_client.patch(
        f"/api/v1/anomalies/alerts/{aid}",
        json={"review_status": "confirmed_fraud", "reviewer_notes": "Verified spike"},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["review_status"] == "confirmed_fraud"


def test_module3_ai_assistant_grounded_and_audited(seeded_client: TestClient):
    headers = _auth_header(seeded_client)
    q1 = seeded_client.post(
        "/api/v1/assistant/query",
        json={"question": "Which customer segment has the highest churn risk, and what factors are associated with it?"},
        headers=headers,
    )
    assert q1.status_code == 200
    body = q1.json()
    assert body["intent"] == "CHURN_INTELLIGENCE"
    assert "IntelligenceEngine:ChurnXGBoost" in body["engine_sources"]
    assert len(body["rows"]) > 0
    assert body["sql_executed"] is not None

    hist = seeded_client.get("/api/v1/assistant/history", headers=headers)
    assert hist.status_code == 200
    assert len(hist.json()) >= 1
