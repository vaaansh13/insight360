# Insight360 — REST API Specification (`/api/v1`)

All endpoints return JSON with standard HTTP status codes (`200`, `201`, `400`, `401`, `403`, `422`, `500`). Protected routes use JWT Bearer authentication (`Authorization: Bearer <token>`) with role-based demo personas (`executive`, `risk_analyst`).

---

## 1. System & Authentication

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service, PostgreSQL, and ML artifact readiness check. |
| `POST` | `/api/v1/auth/login` | Demo login returning JWT access token + user role. |

---

## 2. Module 1 — Enterprise Analytics

| Method | Path | Query Params | Response Summary |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/analytics/overview` | `start_date`, `end_date`, `region_id`, `segment`, `product_line` | KPI totals (GTV, tx count, fee revenue, active customers, failure rate) + prior-period deltas. |
| `GET` | `/api/v1/analytics/trends` | `start_date`, `end_date`, `granularity` (`day\|week\|month`), filters | Time-series array of volume, GTV, fee revenue, and rolling 7d/30d average. |
| `GET` | `/api/v1/analytics/breakdown` | `dimension` (`region\|product\|segment\|channel`), filters | Ranked group metrics with share-of-total percentages. |
| `GET` | `/api/v1/analytics/transactions` | `limit`, `offset`, `status`, filters | Paginated transaction drill-down records. |

---

## 3. Module 2 — Predictive Customer Intelligence

| Method | Path | Query / Body | Response Summary |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/intelligence/churn/summary` | `as_of_date`, `segment`, `region_id` | Risk band distribution, segment churn rates, active model metrics (ROC-AUC, PR-AUC, F1). |
| `GET` | `/api/v1/intelligence/churn/customers` | `risk_band`, `min_prob`, `limit`, `offset` | High-risk customer list with `churn_probability` and `top_drivers_json`. |
| `POST` | `/api/v1/intelligence/churn/simulate-threshold` | `{ "threshold": 0.45 }` | Precision, recall, flagged customer count, and estimated retention campaign cost at chosen threshold. |
| `GET` | `/api/v1/intelligence/forecast` | `horizon_days` (`30\|60\|90`), `region_id` | Historical vs. forecasted transaction volume & revenue with confidence intervals. |

---

## 4. Module 4 — Transaction Anomaly Intelligence

| Method | Path | Query / Body | Response Summary |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/anomalies/summary` | `source_domain`, `review_status` | Open alert counts by severity, total flagged amount, false-positive rate. |
| `GET` | `/api/v1/anomalies/alerts` | `severity`, `review_status`, `min_score`, `limit`, `offset` | Ranked anomaly alerts with reason codes and customer/region metadata. |
| `PATCH` | `/api/v1/anomalies/alerts/{alert_id}` | `{ "review_status": "confirmed_fraud", "reviewer_notes": "..." }` | Updates investigation disposition & timestamps `reviewed_at`. |
| `GET` | `/api/v1/anomalies/model-metrics` | `model_name` | Model comparison table (Isolation Forest vs. XGBoost: Precision, Recall, F1, PR-AUC, FPR). |

---

## 5. Module 3 — AI Business Intelligence Assistant

| Method | Path | Request Body | Response Summary |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/assistant/query` | `{ "question": "Which customer segment has the highest churn risk?" }` | `{ "answer": "...", "intent": "...", "sql_executed": "...", "columns": [...], "rows": [...], "engine_sources": [...], "latency_ms": 412 }` |
| `GET` | `/api/v1/assistant/history` | `limit` | Recent audited queries from `audit.ai_query_logs`. |
