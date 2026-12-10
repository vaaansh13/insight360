"""Insight360 FastAPI Application Entrypoint."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1.routes import router as v1_router
from backend.app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="Insight360 — Enterprise Intelligence & Decision Support API",
    version="1.0.0",
    description="Fintech Analytics, Predictive Churn, Anomaly Detection, and Safe NL-to-SQL BI Assistant.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(v1_router)


@app.get("/")
def root():
    return {
        "service": settings.app_name,
        "docs_url": "/docs",
        "health_url": f"{settings.api_prefix}/health",
    }
