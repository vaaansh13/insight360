"""Insight360 FastAPI Application Entrypoint."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from backend.app.api.v1.routes import router as v1_router
from backend.app.core.config import get_settings

settings = get_settings()
STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"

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


@app.get("/", response_class=HTMLResponse)
def root():
    if STATIC_INDEX.exists():
        return HTMLResponse(content=STATIC_INDEX.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>Insight360 API</h1><p>Visit <a href='/docs'>/docs</a></p>")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)
