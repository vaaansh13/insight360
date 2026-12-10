# Insight360 — System Architecture & Engineering Guardrails

## 1. Architectural Principles

1. **Engine Separation**: The AI Assistant **never** computes KPIs, churn probabilities, or anomaly scores on its own. It orchestrates calls to the deterministic **Analytics Engine** (PostgreSQL SQL), **Intelligence Engine** (Scikit-learn / XGBoost artifacts), and **Safe SQL Sandbox**.
2. **Least-Privilege Data Access**: The AI Assistant connects using the `insight360_ai_ro` PostgreSQL role, which has `SELECT` access **only** on `ai_views.*`, `default_transaction_read_only = on`, and `statement_timeout = 3000ms`.
3. **AST-Validated NL-to-SQL**: Any LLM-generated SQL passes through a deterministic AST validator (`sqlglot`) before execution:
   - Single statement only (no `;` chaining).
   - Only `SELECT` statements (blocks DDL, DML, `COPY`, `CALL`, `pg_sleep`, system catalogs).
   - Table references restricted to allowlisted `ai_views.*` views.
   - Mandatory `LIMIT <= 200` injected or clamped automatically.
4. **Domain Provenance**: Public ML benchmark datasets live in `benchmark.*` so model metrics (PR-AUC, ROC-AUC, calibration) remain scientifically reproducible without fabricating fake joins across unrelated sources.

---

## 2. End-to-End Architecture Diagram

```mermaid
flowchart TB
    subgraph DataLayer["Data & ETL Layer"]
        DS1["Synthetic MFG Ledger\n(Python Generator)"]
        DS2["Public Benchmarks\n(Kaggle Fraud, Telco Churn, UCI Bank)"]
        ETL["ETL Pipeline\n(Validate -> Clean -> Load)"]
        DS1 --> ETL
        DS2 --> ETL
    end

    subgraph Storage["PostgreSQL 15+"]
        CORE["core.*\nregions, products, customers,\naccounts, transactions"]
        MLDB["ml.*\nmodel_runs, churn_predictions,\nanomaly_alerts, revenue_forecasts"]
        BENCH["benchmark.*\ncard_fraud_txns, churn_profiles,\nbank_marketing_leads"]
        VIEWS["ai_views.*\nv_kpi_daily, v_customer_risk_summary,\nv_product_performance, v_anomaly_queue"]
        AUDIT["audit.*\netl_runs, ai_query_logs"]
        ETL --> CORE
        ETL --> BENCH
        CORE --> VIEWS
        MLDB --> VIEWS
    end

    subgraph Engines["Analytics & Intelligence Engines"]
        MLPIPE["ML Training & Scoring\n(Scikit-learn, XGBoost, Isolation Forest, SHAP)"]
        FAISS["FAISS Vector Store\n(Metric Glossary & Schema Docs)"]
        CORE --> MLPIPE
        BENCH --> MLPIPE
        MLPIPE --> MLDB
    end

    subgraph Backend["FastAPI Backend (/api/v1)"]
        API_KPI["Analytics Service\n(Parameterized SQL)"]
        API_ML["Intelligence Service\n(Churn, Forecast, Anomalies)"]
        API_AI["AI Assistant Orchestrator\n(Intent Router + SQL Validator + LLM)"]
        API_KPI --> CORE
        API_ML --> MLDB
        API_AI --> API_KPI
        API_AI --> API_ML
        API_AI --> FAISS
        API_AI -->|"insight360_ai_ro"| VIEWS
        API_AI --> AUDIT
    end

    subgraph Frontend["React + Plotly Web App"]
        UI1["Executive Dashboard"]
        UI2["Customer Intelligence"]
        UI3["Transaction Monitoring"]
        UI4["AI BI Assistant"]
    end

    Frontend -->|"JWT + REST JSON"| Backend
```

---

## 3. AI Assistant Request Flow (Example)

**User Question:** *"Which customer segment has the highest churn risk, and what factors are associated with it?"*

1. **Intent Classification**: Router classifies request as `CHURN_INTELLIGENCE` + `SQL_AGGREGATION`.
2. **Glossary Retrieval (FAISS)**: Retrieves canonical definition of `churn_probability`, `risk_band` thresholds, and `v_customer_risk_summary` schema.
3. **Engine Calls**:
   - Queries `ai_views.v_customer_risk_summary` (validated SQL) for segment-level risk counts and average churn probability.
   - Calls `IntelligenceService.get_churn_drivers(segment)` to retrieve aggregated SHAP / feature importance rankings from `ml.churn_predictions` and `ml.model_runs`.
4. **Grounded Synthesis**: LLM receives **only** the verified JSON tables + SQL query used, produces a concise executive answer, and returns `{ answer, sql_executed, data_table, citations }`.
5. **Audit Logging**: Logs question, intent, SQL, validation status, execution latency, and row count to `audit.ai_query_logs`.
