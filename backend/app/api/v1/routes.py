"""FastAPI v1 REST routes for all 4 core Insight360 modules."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.app.ai import assistant
from backend.app.core.security import authenticate_demo_user, create_access_token, get_current_user
from backend.app.db.database import check_db_health, get_ai_ro_engine, get_rw_engine
from backend.app.schemas.api import (
    AlertReviewRequest,
    AssistantQueryRequest,
    AssistantQueryResponse,
    LoginRequest,
    LoginResponse,
    ThresholdSimRequest,
)
from backend.app.services import analytics_service, intelligence_service

router = APIRouter(prefix="/api/v1")


@router.get("/health")
def health_check():
    rw = get_rw_engine()
    ro = get_ai_ro_engine()
    return {
        "status": "ok",
        "dialect": rw.dialect.name,
        "rw_db_connected": check_db_health(rw),
        "ai_ro_db_connected": check_db_health(ro),
    }


@router.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest):
    user = authenticate_demo_user(payload.email, payload.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token = create_access_token(user["email"], user["role"], user["full_name"])
    return LoginResponse(
        access_token=token,
        role=user["role"],
        full_name=user["full_name"],
    )


# ---------------------------------------------------------------------------
# Module 1 — Enterprise Analytics Dashboard
# ---------------------------------------------------------------------------

@router.get("/analytics/overview")
def analytics_overview(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    region_code: Optional[str] = None,
    segment: Optional[str] = None,
    product_line: Optional[str] = None,
    channel: Optional[str] = None,
    _user: dict = Depends(get_current_user),
):
    return analytics_service.get_overview(
        get_rw_engine(),
        start_date=start_date,
        end_date=end_date,
        region_code=region_code,
        segment=segment,
        product_line=product_line,
        channel=channel,
    )


@router.get("/analytics/trends")
def analytics_trends(
    granularity: str = Query(default="month", pattern="^(day|week|month)$"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    region_code: Optional[str] = None,
    segment: Optional[str] = None,
    product_line: Optional[str] = None,
    _user: dict = Depends(get_current_user),
):
    return analytics_service.get_trends(
        get_rw_engine(),
        granularity=granularity,
        start_date=start_date,
        end_date=end_date,
        region_code=region_code,
        segment=segment,
        product_line=product_line,
    )


@router.get("/analytics/breakdown")
def analytics_breakdown(
    dimension: str = Query(default="region", pattern="^(region|product|segment|channel)$"),
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    _user: dict = Depends(get_current_user),
):
    return analytics_service.get_breakdown(
        get_rw_engine(),
        dimension=dimension,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/analytics/transactions")
def analytics_transactions(
    status_filter: Optional[str] = None,
    region_code: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: dict = Depends(get_current_user),
):
    return analytics_service.get_transactions(
        get_rw_engine(),
        status_filter=status_filter,
        region_code=region_code,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# Module 2 — Predictive Customer Intelligence
# ---------------------------------------------------------------------------

@router.get("/intelligence/churn/summary")
def churn_summary(_user: dict = Depends(get_current_user)):
    return intelligence_service.get_churn_summary(get_rw_engine())


@router.get("/intelligence/churn/customers")
def churn_customers(
    risk_band: Optional[str] = None,
    min_prob: float = Query(default=0.0, ge=0.0, le=1.0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: dict = Depends(get_current_user),
):
    return intelligence_service.get_churn_customers(
        get_rw_engine(),
        risk_band=risk_band,
        min_prob=min_prob,
        limit=limit,
        offset=offset,
    )


@router.post("/intelligence/churn/simulate-threshold")
def churn_simulate_threshold(
    payload: ThresholdSimRequest,
    _user: dict = Depends(get_current_user),
):
    return intelligence_service.simulate_churn_threshold(
        get_rw_engine(),
        threshold=payload.threshold,
        outreach_cost_per_customer=payload.outreach_cost_per_customer,
    )


@router.get("/intelligence/forecast")
def revenue_forecast(
    horizon_days: int = Query(default=60, ge=7, le=90),
    _user: dict = Depends(get_current_user),
):
    return intelligence_service.get_forecast(get_rw_engine(), horizon_days=horizon_days)


# ---------------------------------------------------------------------------
# Module 4 — Transaction Anomaly Intelligence
# ---------------------------------------------------------------------------

@router.get("/anomalies/summary")
def anomalies_summary(_user: dict = Depends(get_current_user)):
    return intelligence_service.get_anomaly_summary(get_rw_engine())


@router.get("/anomalies/alerts")
def anomalies_alerts(
    severity: Optional[str] = None,
    review_status: Optional[str] = None,
    min_score: float = Query(default=0.0, ge=0.0, le=1.0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: dict = Depends(get_current_user),
):
    return intelligence_service.get_anomaly_alerts(
        get_rw_engine(),
        severity=severity,
        review_status=review_status,
        min_score=min_score,
        limit=limit,
        offset=offset,
    )


@router.patch("/anomalies/alerts/{alert_id}")
def anomalies_update_alert(
    alert_id: int,
    payload: AlertReviewRequest,
    _user: dict = Depends(get_current_user),
):
    updated = intelligence_service.update_anomaly_alert(
        get_rw_engine(),
        alert_id=alert_id,
        review_status=payload.review_status,
        reviewer_notes=payload.reviewer_notes,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Anomaly alert not found")
    return updated


# ---------------------------------------------------------------------------
# Module 3 — AI Business Intelligence Assistant
# ---------------------------------------------------------------------------

@router.post("/assistant/query", response_model=AssistantQueryResponse)
def assistant_query(
    payload: AssistantQueryRequest,
    _user: dict = Depends(get_current_user),
):
    return assistant.answer_business_question(
        rw_engine=get_rw_engine(),
        ro_engine=get_ai_ro_engine(),
        question=payload.question,
    )


@router.get("/assistant/history")
def assistant_history(
    limit: int = Query(default=20, ge=1, le=100),
    _user: dict = Depends(get_current_user),
):
    return assistant.get_assistant_history(get_rw_engine(), limit=limit)
