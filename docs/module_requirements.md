# Insight360 — Module Requirements (Core vs. Extensions)

## Phase 1: Core Modules (Must Build)

### Module 1 — Enterprise Analytics Dashboard
- **KPI Summary Cards**: Total transaction count, Gross Transaction Value (GTV), Fee Revenue, Active Customers, Failure/Reversal Rate, Period-over-Period % delta.
- **Time-Series Trends**: Daily/Weekly/Monthly volume and revenue trends with selectable granularity.
- **Breakdowns & Drill-Down**: Region-wise, product-line, segment, and channel performance tables and Plotly charts.
- **Interactive Filtering**: Date range, Region, Segment, Product Line, Channel, Transaction Status.
- **SQL Showcase**: Backed by parameterized PostgreSQL queries using CTEs, `DATE_TRUNC`, window functions (`LAG`, `SUM() OVER`), and `FILTER` clauses.

### Module 2 — Predictive Customer Intelligence
- **Churn Modeling & Comparison**:
  - Train & evaluate **Logistic Regression (baseline)**, **Random Forest**, and **XGBoost** on `benchmark.churn_profiles` and engineered `core` customer snapshots.
  - Report **Precision, Recall, F1, ROC-AUC, PR-AUC, and Brier Score / Calibration curve**.
- **Threshold Sensitivity Simulator**: Interactive slider (`0.10` to `0.90`) showing how changing the classification threshold alters flagged customers, expected true positives, false positives, and retention outreach cost.
- **Explainability**: Global feature importance + per-customer top churn drivers (`top_drivers_json` via SHAP / tree feature contributions).
- **Volume/Revenue Forecasting**: 30–90 day aggregate forecast with confidence bounds (`lower_bound`, `upper_bound`).

### Module 3 — AI Business Intelligence Assistant
- **Natural-Language Querying**: Supports executive questions across KPIs, segments, churn risk, and anomalies.
- **Intent Routing & Engine Integration**: Routes predictive/risk questions to ML/Analytics APIs and ad-hoc slice-and-dice questions to the **Safe NL-to-SQL Sandbox**.
- **Safety Controls**: `insight360_ai_ro` DB role, `sqlglot` AST whitelist (`SELECT` only, `ai_views.*` only), `LIMIT <= 200`, 3s timeout, query audit logging.
- **Transparent Evidence**: Every response displays the synthesized summary, supporting data table, and (when SQL ran) the exact executed SQL query.

### Module 4 — Transaction Anomaly Intelligence
- **Dual Detection Approach**:
  - **Unsupervised**: Isolation Forest on transaction behavioral/PCA features.
  - **Supervised Benchmark**: XGBoost / Random Forest on `benchmark.card_fraud_txns` with class-imbalance handling (`scale_pos_weight` / stratified CV).
- **Imbalance-Aware Evaluation**: Mandatory reporting of **Precision, Recall, F1, PR-AUC, Confusion Matrix, and False Positive Rate (FPR)** — never raw accuracy alone.
- **Investigation Queue**: Filterable alert list sorted by `anomaly_score` and `severity`, showing `reason_codes_json`, transaction context, and workflow actions (`investigating`, `confirmed_fraud`, `false_positive`, `dismissed`).

---

## Phase 2: Extension Modules (Add Only After Core 4 Pass Verification)

### Module 5 — Operational Intelligence
- Track `pending`, `failed`, and `reversed` transactions and `processing_ms` SLA breaches by region/channel.
- Surface bottleneck heatmaps and operational SLA alerts.

### Module 6 — Product & Customer Intelligence
- Product cross-sell adoption matrix (`core.accounts` across `core.products`) + `benchmark.bank_marketing_leads` campaign response modeling.
