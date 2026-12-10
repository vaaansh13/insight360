# Insight360 — AI-Powered Enterprise Intelligence & Decision Support Platform

**Domain:** Fintech / Banking (Fictional Enterprise: *Meridian Financial Group*)  
**Secondary Applicability:** SaaS / Subscription & E-commerce  
**Hardware Profile:** Tuned for Intel i7 + NVIDIA GTX 1650 (4 GB VRAM, XGBoost `hist` + `cuda` with automatic CPU fallback)

---

## Core Modules (Phase 1)

1. **Module 1 — Enterprise Analytics Dashboard**: Parameterized SQL with CTEs, window functions, GTV, fee revenue, regional/product/segment/channel breakdowns, and transaction drill-downs.
2. **Module 2 — Predictive Customer Intelligence**: Logistic Regression baseline vs. Random Forest vs. XGBoost churn models, TreeSHAP feature drivers, interactive threshold sensitivity simulator, and 90-day seasonal Ridge revenue/volume forecasting.
3. **Module 3 — AI Business Intelligence Assistant**: Intent router, TF-IDF metric glossary RAG, AST-validated (`sqlglot`) read-only SQL sandbox (`ai_views.*` via `insight360_ai_ro`), grounded executive answers, and audit logging.
4. **Module 4 — Transaction Anomaly Intelligence**: Unsupervised Isolation Forest + imbalance-aware XGBoost (`scale_pos_weight`) benchmarked with **Precision, Recall, F1, PR-AUC, ROC-AUC, and False Positive Rate**, plus an interactive investigation queue.

---

## Quickstart (Local Python — Windows / Linux)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Run ETL (populates local SQLite DB or PostgreSQL if DATABASE_URL is set)
python -m etl.run_etl

# 3. Train ML models (auto-uses CUDA on NVIDIA GTX GPUs, or falls back to CPU)
python -m ml.training.run_all

# 4. Run full Pytest suite
pytest -v

# 5. Start FastAPI backend
uvicorn backend.app.main:app --reload --port 8000
```

Demo login credentials (JWT):
- Executive: `exec@meridian.demo` / `insight360-exec`
- Risk Analyst: `risk@meridian.demo` / `insight360-risk`

### Frontend (React + Plotly)
Requires Node.js 20+:
```bash
cd frontend
npm install
npm run dev
```

### Full Stack via Docker Compose (PostgreSQL 16 + FastAPI + React)
```bash
cp .env.example .env
docker compose up --build
```

---

## Public Datasets (`data/raw/`)

Drop the optional public CSVs into `data/raw/` before running `python -m etl.run_etl`:
- `creditcard.csv` — Credit Card Fraud Detection (Kaggle)
- `WA_Fn-UseC_-Telco-Customer-Churn.csv` — Telco Customer Churn (Kaggle)
- `bank-full.csv` — Bank Marketing (UCI)

If any CSV is not present locally, the ETL pipeline loads a documented schema-faithful synthetic fallback and records the exact provenance in `audit.etl_runs`.

---

## Documentation Index

- [System Architecture & Guardrails](docs/architecture.md)
- [Dataset Provenance & Mapping](docs/dataset_mapping.md)
- [Module Requirements](docs/module_requirements.md)
- [REST API Specification](docs/api_spec.md)
- [PostgreSQL Schema](sql/schema.sql)
- [Read-Only AI Views & Permissions](sql/views_readonly.sql)
