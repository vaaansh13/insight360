"""Module 3: Grounded AI Business Intelligence Assistant Orchestrator.

Strictly separates the AI layer from Analytics & ML computation:
- Retrieves canonical definitions via GlossaryRetriever.
- Routes analytical/predictive questions to AnalyticsService, IntelligenceService,
  and the AST-validated Read-Only SQL Sandbox (`ai_views.*`).
- Synthesizes executive explanations solely from validated engine outputs.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests
from sqlalchemy import text
from sqlalchemy.engine import Engine

from backend.app.ai.glossary_rag import retrieve_glossary_context
from backend.app.ai.sql_sandbox import SQLValidationError, execute_safe_sql
from backend.app.core.config import get_settings
from backend.app.db.database import table_ref
from backend.app.services import analytics_service, intelligence_service

VIEW_SCHEMA_PROMPT = """
Available read-only PostgreSQL views:
1. ai_views.v_kpi_daily(tx_date, region_code, region_name, product_line, product_name, channel, status, transaction_count, gross_transaction_value, total_fee_revenue, avg_transaction_value)
2. ai_views.v_customer_risk_summary(customer_id, external_ref, region_name, segment, credit_tier, digital_enrolled, customer_status, signup_date, churn_probability, risk_band, top_drivers_json, scored_as_of_date)
3. ai_views.v_product_performance(product_code, product_name, product_line, monthly_fee, total_accounts, open_accounts, total_balances, completed_tx_volume_value, total_fee_revenue)
4. ai_views.v_anomaly_queue(alert_id, source_domain, event_ts, amount, anomaly_score, severity, review_status, reason_codes_json, customer_segment, region_name)
Rules: Output ONLY a single PostgreSQL SELECT query using ONLY the views above, with LIMIT <= 200.
"""


def _classify_intent(question: str) -> str:
    q = question.lower()
    if any(k in q for k in ("churn", "retention", "leave", "attrition", "risk segment")):
        return "CHURN_INTELLIGENCE"
    if any(k in q for k in ("anomal", "fraud", "suspicious", "flagged", "alert", "outlier")):
        return "ANOMALY_INTELLIGENCE"
    if any(k in q for k in ("product", "checking", "savings", "credit card", "loan", "balance", "account")):
        return "PRODUCT_PERFORMANCE"
    if any(k in q for k in ("channel", "mobile", "wire", "web", "pos")):
        return "CHANNEL_ANALYTICS"
    if any(k in q for k in ("region", "country", "geography", "east", "west", "europe", "apac")):
        return "REGIONAL_ANALYTICS"
    return "KPI_ANALYTICS"


def _template_sql_for_intent(intent: str) -> str:
    if intent == "CHURN_INTELLIGENCE":
        return """
        SELECT
            segment,
            COUNT(*) AS total_customers,
            ROUND(AVG(churn_probability), 4) AS avg_churn_probability,
            SUM(CASE WHEN risk_band IN ('High', 'Critical') THEN 1 ELSE 0 END) AS high_risk_customers
        FROM ai_views.v_customer_risk_summary
        GROUP BY segment
        ORDER BY avg_churn_probability DESC
        LIMIT 20
        """.strip()
    if intent == "ANOMALY_INTELLIGENCE":
        return """
        SELECT
            severity,
            review_status,
            COUNT(*) AS alert_count,
            ROUND(SUM(amount), 2) AS total_flagged_amount,
            ROUND(AVG(anomaly_score), 4) AS avg_anomaly_score
        FROM ai_views.v_anomaly_queue
        GROUP BY severity, review_status
        ORDER BY avg_anomaly_score DESC
        LIMIT 25
        """.strip()
    if intent == "PRODUCT_PERFORMANCE":
        return """
        SELECT
            product_line,
            product_name,
            open_accounts,
            total_balances,
            completed_tx_volume_value,
            total_fee_revenue
        FROM ai_views.v_product_performance
        ORDER BY completed_tx_volume_value DESC
        LIMIT 20
        """.strip()
    if intent == "CHANNEL_ANALYTICS":
        return """
        SELECT
            channel,
            SUM(transaction_count) AS total_transactions,
            ROUND(SUM(CASE WHEN status = 'completed' THEN gross_transaction_value ELSE 0 END), 2) AS completed_gtv,
            ROUND(SUM(total_fee_revenue), 2) AS total_fee_revenue
        FROM ai_views.v_kpi_daily
        GROUP BY channel
        ORDER BY completed_gtv DESC
        LIMIT 20
        """.strip()
    if intent == "REGIONAL_ANALYTICS":
        return """
        SELECT
            region_code,
            region_name,
            SUM(transaction_count) AS total_transactions,
            ROUND(SUM(CASE WHEN status = 'completed' THEN gross_transaction_value ELSE 0 END), 2) AS completed_gtv,
            ROUND(SUM(total_fee_revenue), 2) AS total_fee_revenue
        FROM ai_views.v_kpi_daily
        GROUP BY region_code, region_name
        ORDER BY completed_gtv DESC
        LIMIT 20
        """.strip()
    return """
    SELECT
        region_name,
        product_line,
        SUM(transaction_count) AS total_transactions,
        ROUND(SUM(CASE WHEN status = 'completed' THEN gross_transaction_value ELSE 0 END), 2) AS completed_gtv,
        ROUND(SUM(total_fee_revenue), 2) AS total_fee_revenue
    FROM ai_views.v_kpi_daily
    GROUP BY region_name, product_line
    ORDER BY completed_gtv DESC
    LIMIT 25
    """.strip()


def _call_external_llm(prompt: str) -> Optional[str]:
    """Optional LLM call (Gemini or OpenAI). Returns None if unconfigured or unavailable."""
    settings = get_settings()
    if settings.llm_provider == "gemini" and settings.gemini_api_key:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.llm_model}:generateContent?key={settings.gemini_api_key}"
        )
        try:
            resp = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=12,
            )
            if resp.ok:
                data = resp.json()
                return data["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            return None
    elif settings.llm_provider == "openai" and settings.openai_api_key:
        try:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.llm_model or "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.1,
                },
                timeout=12,
            )
            if resp.ok:
                return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception:
            return None
    return None


def _format_inr(amount: float) -> str:
    """Format numeric amount in Indian Rupee (en-IN) grouping, e.g. ₹12,34,567.89."""
    neg = amount < 0
    val = abs(amount)
    whole, dec = f"{val:.2f}".split(".")
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted_whole = ",".join(reversed(groups)) + "," + last3
    else:
        formatted_whole = whole
    sign = "-" if neg else ""
    return f"{sign}₹{formatted_whole}.{dec}"


def _synthesize_deterministic_answer(
    intent: str,
    rows: List[Dict[str, Any]],
    engine_payload: Dict[str, Any],
) -> str:
    if intent == "CHURN_INTELLIGENCE":
        segs = engine_payload.get("churn_summary", {}).get("segment_risk", [])
        drivers = engine_payload.get("churn_summary", {}).get("model_info", {}).get("global_importances", [])
        top_seg = segs[0] if segs else None
        top_drivers = ", ".join(f"{d['feature']} ({d['importance']:.3f})" for d in drivers[:3])
        if top_seg:
            return (
                f"Based on the production XGBoost churn model, the **{top_seg['segment']}** segment carries the highest "
                f"churn risk with an average churn probability of **{top_seg['avg_churn_probability'] * 100:.1f}%** "
                f"({top_seg['high_risk_count']} high/critical-risk customers out of {top_seg['customer_count']}). "
                f"Top predictive factors driving churn risk globally: {top_drivers or 'recency and transaction velocity'}."
            )
    if intent == "ANOMALY_INTELLIGENCE":
        anom = engine_payload.get("anomaly_summary", {})
        exposure_str = _format_inr(float(anom.get("total_flagged_exposure", 0) or 0))
        return (
            f"Transaction Anomaly Intelligence currently tracks **{anom.get('total_alerts', 0)}** flagged alerts "
            f"(**{anom.get('open_alerts', 0)}** open for investigation) representing "
            f"**{exposure_str}** in flagged transaction exposure. "
            f"Alerts are prioritized by Isolation Forest anomaly score and rule-based reason codes."
        )
    if intent == "PRODUCT_PERFORMANCE" and rows:
        leader = rows[0]
        vol_str = _format_inr(float(leader.get("completed_tx_volume_value") or 0))
        fee_str = _format_inr(float(leader.get("total_fee_revenue") or 0))
        return (
            f"**{leader.get('product_name')}** ({leader.get('product_line')}) leads product volume with "
            f"**{vol_str}** in completed transaction value "
            f"and **{fee_str}** in fee revenue across "
            f"**{leader.get('open_accounts')}** open accounts."
        )
    if rows:
        top = rows[0]
        label = top.get("region_name") or top.get("channel") or "Top Group"
        gtv_str = _format_inr(float(top.get("completed_gtv") or 0.0))
        fees_str = _format_inr(float(top.get("total_fee_revenue") or 0.0))
        return (
            f"**{label}** leads performance with **{gtv_str}** in completed Gross Transaction Value "
            f"and **{fees_str}** in fee revenue across **{top.get('total_transactions', 0):,}** transactions. "
            f"Supporting figures from the verified query are shown below."
        )
    return "No matching records were found for the requested scope."


def _log_ai_query(
    rw_engine: Engine,
    question: str,
    intent: str,
    sql_text: Optional[str],
    passed: bool,
    rejection_reason: Optional[str],
    exec_ms: int,
    row_count: int,
    model_used: str,
) -> None:
    is_pg = rw_engine.dialect.name.startswith("postgresql")
    tbl = table_ref("audit", "ai_query_logs", is_pg)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    with rw_engine.begin() as conn:
        conn.execute(
            text(
                f"""
                INSERT INTO {tbl}
                (user_question, intent_class, generated_sql, validation_passed, rejection_reason, execution_ms, rows_returned, model_used, created_at)
                VALUES (:q, :intent, :sql, :passed, :rej, :ms, :rows, :model, :ts)
                """
            ),
            {
                "q": question,
                "intent": intent,
                "sql": sql_text,
                "passed": True if (is_pg and passed) else (False if is_pg else int(passed)),
                "rej": rejection_reason,
                "ms": exec_ms,
                "rows": row_count,
                "model": model_used,
                "ts": now_iso,
            },
        )


def answer_business_question(
    rw_engine: Engine,
    ro_engine: Engine,
    question: str,
) -> Dict[str, Any]:
    """Orchestrate intent routing, glossary RAG, safe SQL, ML service calls, and answer synthesis."""
    t0 = time.perf_counter()
    settings = get_settings()
    intent = _classify_intent(question)
    glossary_matches = retrieve_glossary_context(question)

    engine_sources: List[str] = []
    engine_payload: Dict[str, Any] = {}

    if intent == "CHURN_INTELLIGENCE":
        engine_payload["churn_summary"] = intelligence_service.get_churn_summary(rw_engine)
        engine_sources.append("IntelligenceEngine:ChurnXGBoost")
    elif intent == "ANOMALY_INTELLIGENCE":
        engine_payload["anomaly_summary"] = intelligence_service.get_anomaly_summary(rw_engine)
        engine_sources.append("IntelligenceEngine:AnomalySuite")
    else:
        engine_payload["kpi_overview"] = analytics_service.get_overview(rw_engine)
        engine_sources.append("AnalyticsEngine:KPIOverview")

    # Attempt LLM-generated SQL if configured, strictly validated; fall back to curated SQL template
    candidate_sql = _template_sql_for_intent(intent)
    model_used = f"{settings.llm_provider}:{settings.llm_model}" if settings.llm_provider != "fallback" else "deterministic-grounded"

    if settings.llm_provider != "fallback":
        sql_prompt = (
            f"{VIEW_SCHEMA_PROMPT}\nGlossary:\n{chr(10).join(glossary_matches)}\n\n"
            f"Question: {question}\nReturn ONLY raw SQL without markdown fences."
        )
        llm_sql = _call_external_llm(sql_prompt)
        if llm_sql:
            candidate_sql = llm_sql.replace("```sql", "").replace("```", "").strip()

    try:
        executed_sql, columns, rows, sql_ms = execute_safe_sql(ro_engine, candidate_sql)
        validation_passed = True
        rejection_reason = None
        engine_sources.append("SafeSQLSandbox:ai_views")
    except SQLValidationError as exc:
        # If LLM produced invalid SQL, safely fall back to the verified template for the intent
        rejection_reason = str(exc)
        fallback_sql = _template_sql_for_intent(intent)
        executed_sql, columns, rows, sql_ms = execute_safe_sql(ro_engine, fallback_sql)
        validation_passed = True
        engine_sources.append("SafeSQLSandbox:template_fallback")

    # Synthesize grounded answer
    answer: Optional[str] = None
    if settings.llm_provider != "fallback":
        synth_prompt = (
            "You are the Insight360 executive BI analyst. Answer concisely using ONLY the verified data below. "
            "Format all currency values in Indian Rupees (₹, en-IN grouping). Do not invent any numbers.\n\n"
            f"Question: {question}\n"
            f"Engine Outputs: {json.dumps(engine_payload, default=str)[:3000]}\n"
            f"SQL Result Rows: {json.dumps(rows[:15], default=str)[:3000]}"
        )
        answer = _call_external_llm(synth_prompt)

    if not answer:
        answer = _synthesize_deterministic_answer(intent, rows, engine_payload)

    total_ms = int((time.perf_counter() - t0) * 1000)
    _log_ai_query(
        rw_engine,
        question=question,
        intent=intent,
        sql_text=executed_sql,
        passed=validation_passed,
        rejection_reason=rejection_reason,
        exec_ms=sql_ms,
        row_count=len(rows),
        model_used=model_used,
    )

    return {
        "answer": answer,
        "intent": intent,
        "sql_executed": executed_sql,
        "columns": columns,
        "rows": rows,
        "engine_sources": engine_sources,
        "glossary_matches": glossary_matches,
        "latency_ms": total_ms,
    }


def get_assistant_history(rw_engine: Engine, limit: int = 20) -> List[Dict[str, Any]]:
    is_pg = rw_engine.dialect.name.startswith("postgresql")
    tbl = table_ref("audit", "ai_query_logs", is_pg)
    with rw_engine.connect() as conn:
        rows = conn.execute(
            text(
                f"""
                SELECT query_log_id, user_question, intent_class, generated_sql, execution_ms, rows_returned, model_used, created_at
                FROM {tbl}
                ORDER BY query_log_id DESC
                LIMIT :limit
                """
            ),
            {"limit": min(100, max(1, limit))},
        ).mappings().all()
    return [dict(r) for r in rows]
