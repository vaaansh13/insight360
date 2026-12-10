"""Pydantic v2 request and response contracts for Insight360 API."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(..., examples=["exec@meridian.demo"])
    password: str = Field(..., examples=["insight360-exec"])


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    full_name: str


class ThresholdSimRequest(BaseModel):
    threshold: float = Field(..., ge=0.05, le=0.95)
    outreach_cost_per_customer: float = Field(default=25.0, ge=0.0)


class AlertReviewRequest(BaseModel):
    review_status: Literal["open", "investigating", "confirmed_fraud", "false_positive", "dismissed"]
    reviewer_notes: Optional[str] = Field(default=None, max_length=1000)


class AssistantQueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=600)


class AssistantQueryResponse(BaseModel):
    answer: str
    intent: str
    sql_executed: Optional[str] = None
    columns: List[str] = Field(default_factory=list)
    rows: List[Dict[str, Any]] = Field(default_factory=list)
    engine_sources: List[str] = Field(default_factory=list)
    glossary_matches: List[str] = Field(default_factory=list)
    latency_ms: int
