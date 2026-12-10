# Insight360 — Dataset Provenance & Enterprise Mapping

## Fictional Enterprise Context: Meridian Financial Group (MFG)

Insight360 models **Meridian Financial Group (MFG)**, a multi-region digital banking and payment services provider operating four customer segments (`Retail`, `Affluent`, `SMB`, `Enterprise`) across five product lines (`Checking`, `Savings`, `Credit Card`, `Personal Loan`, `SMB Payments`).

Because public datasets originate from different institutions and domains, Insight360 explicitly separates **enterprise operational analytics** from **public ML benchmark evaluation** rather than pretending unrelated datasets come from one real bank.

---

## Dataset-to-Module Mapping

| Dataset | Source | Target Schema / Table | Supported Module(s) | Role & Justification |
| :--- | :--- | :--- | :--- | :--- |
| **Synthetic MFG Enterprise Ledger** | Deterministic Python Generator (`etl/synthetic/`) | `core.regions`, `core.products`, `core.customers`, `core.accounts`, `core.transactions` | **Module 1** (Dashboard), **Module 2** (Enterprise Churn & Forecasting), **Module 3** (AI Assistant), **Module 4** (Live Anomaly Scoring) | Generates realistic 24-month time-series transactions with seasonal spikes, regional variance, fee revenue, channel mix, and behavioural decay prior to churn. |
| **Credit Card Fraud Detection** | Kaggle (ULB, 284,807 rows, 492 frauds = 0.172%) | `benchmark.card_fraud_txns` + `ml.anomaly_alerts` (`source_domain='card_fraud_benchmark'`) | **Module 4** (Transaction Anomaly Intelligence) | Provides extreme class imbalance for rigorous evaluation of Isolation Forest vs. XGBoost using **PR-AUC, Precision, Recall, F1, and False Positive Rate**. |
| **Telco Customer Churn** | Kaggle (7,043 rows, subscription attributes) | `benchmark.churn_profiles` | **Module 2** (Churn Model Benchmarking) | Benchmarks binary churn classification pipelines (Logistic Regression baseline vs. Random Forest vs. XGBoost) on tenure, recurring fee, contract commitment, and service adoption—conceptually parallel to recurring banking/SaaS plans. |
| **Bank Marketing Dataset** | UCI ML Repository (~45,211 rows) | `benchmark.bank_marketing_leads` | **Module 2** (Behavioural Segmentation) & **Module 6** (Extension) | Real banking customer demographics, account balances, loan holdings, and campaign conversion outcomes for propensity/segmentation analysis. |

---

## Feature Engineering Bridge (Enterprise Churn & Anomalies)

To score **MFG Enterprise Customers (`core.customers`)** and **MFG Transactions (`core.transactions`)** without data leakage:

1. **Enterprise Churn Features (computed in SQL/Pandas at `as_of_date`)**:
   - `tx_count_30d`, `tx_count_90d`, and `tx_velocity_ratio = tx_count_30d / NULLIF(tx_count_90d / 3.0, 0)`
   - `spend_delta_30d_vs_prior_30d`
   - `days_since_last_tx` (Recency)
   - `failed_tx_ratio_60d`
   - `active_product_count`, `digital_enrolled`, `tenure_months`
2. **Enterprise Transaction Anomaly Features**:
   - `amount_zscore_customer_90d`: $(amount - \mu_{cust}) / \sigma_{cust}$
   - `tx_count_1h`: Short-window velocity burst
   - `is_new_channel_for_customer` & `is_off_hours`
   - Combined with Isolation Forest anomaly score and thresholded alert rules producing interpretable `reason_codes_json`.
