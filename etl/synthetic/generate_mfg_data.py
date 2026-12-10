"""Deterministic synthetic data generator for Meridian Financial Group (MFG)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Tuple

import numpy as np
import pandas as pd

SEED = 42

REGIONS = [
    ("NA-EAST", "North America East", "US", "America/New_York"),
    ("NA-WEST", "North America West", "US", "America/Los_Angeles"),
    ("EU-CENTRAL", "Europe Central", "DE", "Europe/Berlin"),
    ("UK-LON", "United Kingdom", "GB", "Europe/London"),
    ("APAC-SG", "Asia-Pacific Singapore", "SG", "Asia/Singapore"),
]

PRODUCTS = [
    ("CHK-PLUS", "Meridian Everyday Checking", "Checking", 0.00),
    ("SAV-HIGH", "Meridian High-Yield Savings", "Savings", 0.00),
    ("CRD-PLAT", "Meridian Platinum Rewards Card", "Credit Card", 15.00),
    ("CRD-EXEC", "Meridian Executive Corporate Card", "Credit Card", 45.00),
    ("LON-PERS", "Meridian Flex Personal Loan", "Personal Loan", 0.00),
    ("SMB-PAY", "Meridian SMB Merchant Gateway", "SMB Payments", 29.00),
]

MERCHANT_CATEGORIES = [
    "SaaS & Cloud",
    "Retail & Apparel",
    "Travel & Airlines",
    "Groceries & Dining",
    "Utilities & Telecom",
    "B2B Supplier Settlement",
    "Logistics & Freight",
    "Healthcare & Pharmacy",
]


def generate_mfg_enterprise_data(
    n_customers: int = 2400,
    n_months: int = 24,
    end_date_str: str = "2026-12-10",
    seed: int = SEED,
) -> Dict[str, pd.DataFrame]:
    """Generate consistent regions, products, customers, accounts, and transactions.

    Includes realistic behavioural decay prior to churn and ~0.8% injected
    anomalous transactions for downstream ML validation.
    """
    rng = np.random.default_rng(seed)
    end_dt = datetime.strptime(end_date_str, "%Y-%m-%d")
    start_dt = end_dt - timedelta(days=30 * n_months)

    df_regions = pd.DataFrame(
        [
            {
                "region_id": idx + 1,
                "region_code": r[0],
                "region_name": r[1],
                "country_code": r[2],
                "timezone_name": r[3],
            }
            for idx, r in enumerate(REGIONS)
        ]
    )

    df_products = pd.DataFrame(
        [
            {
                "product_id": idx + 1,
                "product_code": p[0],
                "product_name": p[1],
                "product_line": p[2],
                "monthly_fee": p[3],
                "is_active": 1,
            }
            for idx, p in enumerate(PRODUCTS)
        ]
    )

    segments = rng.choice(
        ["Retail", "Affluent", "SMB", "Enterprise"],
        size=n_customers,
        p=[0.50, 0.22, 0.20, 0.08],
    )
    region_ids = rng.choice([1, 2, 3, 4, 5], size=n_customers, p=[0.30, 0.22, 0.18, 0.16, 0.14])
    age_bands = rng.choice(["18-25", "26-35", "36-50", "51-65", "65+"], size=n_customers, p=[0.14, 0.30, 0.32, 0.17, 0.07])
    credit_tiers = rng.choice(["Prime", "Near-Prime", "Subprime", "Unrated"], size=n_customers, p=[0.52, 0.28, 0.15, 0.05])
    digital_enrolled = rng.choice([1, 0], size=n_customers, p=[0.84, 0.16])

    signup_offsets = rng.integers(0, max(1, (n_months - 3) * 30), size=n_customers)
    signup_dates = [(start_dt + timedelta(days=int(d))).strftime("%Y-%m-%d") for d in signup_offsets]

    # Churn propensity driven by realistic structural & behavioural risk factors
    base_risk = np.full(n_customers, 0.11)
    base_risk += np.where(segments == "Retail", 0.06, 0.0)
    base_risk += np.where(segments == "SMB", 0.03, 0.0)
    base_risk += np.where(credit_tiers == "Subprime", 0.12, 0.0)
    base_risk += np.where(digital_enrolled == 0, 0.14, 0.0)
    base_risk += np.where(region_ids == 3, 0.04, 0.0)
    is_churning_latent = rng.random(n_customers) < np.clip(base_risk, 0.03, 0.65)

    statuses = []
    churned_dates = []
    for i in range(n_customers):
        if is_churning_latent[i]:
            if rng.random() < 0.62:
                statuses.append("churned")
                c_day = end_dt - timedelta(days=int(rng.integers(5, 55)))
                churned_dates.append(c_day.strftime("%Y-%m-%d"))
            else:
                statuses.append("at_risk")
                churned_dates.append(None)
        else:
            statuses.append("active")
            churned_dates.append(None)

    df_customers = pd.DataFrame(
        {
            "customer_id": np.arange(1, n_customers + 1),
            "external_ref": [f"MFG-{100000 + i}" for i in range(1, n_customers + 1)],
            "region_id": region_ids,
            "segment": segments,
            "signup_date": signup_dates,
            "age_band": age_bands,
            "credit_tier": credit_tiers,
            "digital_enrolled": digital_enrolled,
            "status": statuses,
            "churned_at": churned_dates,
        }
    )

    # Accounts: 1-3 per customer based on segment
    account_rows = []
    account_id_counter = 1
    for cust in df_customers.itertuples(index=False):
        max_prods = 2 if cust.segment == "Retail" else 3
        n_prods = int(rng.integers(1, max_prods + 1))
        if cust.segment in ("SMB", "Enterprise"):
            eligible = [1, 4, 6, 2]
        else:
            eligible = [1, 2, 3, 5]
        chosen_prods = rng.choice(eligible, size=min(n_prods, len(eligible)), replace=False)

        for prod_id in chosen_prods:
            base_bal = {
                "Retail": 4200,
                "Affluent": 38000,
                "SMB": 64000,
                "Enterprise": 240000,
            }[cust.segment]
            bal = round(float(max(50.0, rng.lognormal(np.log(base_bal), 0.7))), 2)
            credit_lim = round(bal * 0.6, 2) if prod_id in (3, 4) else None
            acc_status = "closed" if cust.status == "churned" else ("dormant" if cust.status == "at_risk" and rng.random() < 0.4 else "open")
            account_rows.append(
                {
                    "account_id": account_id_counter,
                    "customer_id": cust.customer_id,
                    "product_id": int(prod_id),
                    "opened_date": cust.signup_date,
                    "closed_date": cust.churned_at if acc_status == "closed" else None,
                    "current_balance": bal if acc_status != "closed" else 0.0,
                    "credit_limit": credit_lim,
                    "account_status": acc_status,
                }
            )
            account_id_counter += 1

    df_accounts = pd.DataFrame(account_rows)

    # Generate Transactions across accounts
    seg_lookup = df_customers.set_index("customer_id")["segment"].to_dict()
    reg_lookup = df_customers.set_index("customer_id")["region_id"].to_dict()
    status_lookup = df_customers.set_index("customer_id")["status"].to_dict()
    churn_dt_lookup = df_customers.set_index("customer_id")["churned_at"].to_dict()

    tx_rows = []
    tx_id_counter = 1
    seg_avg_amt = {"Retail": 85.0, "Affluent": 340.0, "SMB": 920.0, "Enterprise": 3800.0}
    seg_tx_rate = {"Retail": 14, "Affluent": 19, "SMB": 24, "Enterprise": 30}

    for acc in df_accounts.itertuples(index=False):
        cid = acc.customer_id
        seg = seg_lookup[cid]
        rid = reg_lookup[cid]
        c_status = status_lookup[cid]
        opened = datetime.strptime(acc.opened_date, "%Y-%m-%d")
        raw_c_end = churn_dt_lookup[cid]
        c_end = datetime.strptime(raw_c_end, "%Y-%m-%d") if isinstance(raw_c_end, str) else end_dt

        active_days = max(14, (c_end - opened).days)
        n_tx = max(3, int(rng.poisson(seg_tx_rate[seg] * (active_days / 365.0))))

        offsets = rng.integers(0, active_days, size=n_tx)
        # Behavioural decay for at_risk / churned: suppress transactions in final 45 days
        if c_status in ("at_risk", "churned") and active_days > 60:
            keep_mask = [not (d > active_days - 45 and rng.random() < 0.72) for d in offsets]
            offsets = offsets[keep_mask]

        for day_off in offsets:
            tx_dt = opened + timedelta(days=int(day_off), hours=int(rng.integers(7, 22)), minutes=int(rng.integers(0, 60)))
            if tx_dt > end_dt:
                continue

            # Seasonal Q4 & weekday multiplier + macro growth
            month_factor = 1.22 if tx_dt.month in (11, 12) else 1.0
            growth_factor = 1.0 + 0.14 * ((tx_dt - start_dt).days / max(1, (end_dt - start_dt).days))
            amt = float(rng.lognormal(np.log(seg_avg_amt[seg] * month_factor * growth_factor), 0.65))
            amt = round(max(4.5, min(amt, 95000.0)), 2)

            # Inject ~0.7% clear anomalies for Module 4 validation
            is_injected_anomaly = rng.random() < 0.007
            if is_injected_anomaly:
                amt = round(amt * float(rng.uniform(7.5, 16.0)), 2)
                tx_dt = tx_dt.replace(hour=int(rng.choice([1, 2, 3, 4])))
                channel = "wire" if seg in ("SMB", "Enterprise") else "pos"
            else:
                channel = str(
                    rng.choice(
                        ["mobile", "web", "pos", "atm", "wire", "ach"],
                        p=[0.36, 0.24, 0.22, 0.05, 0.06, 0.07],
                    )
                )

            fee_rate = 0.018 if acc.product_id in (3, 4, 6) else 0.004
            fee = round(amt * fee_rate, 2)

            if c_status in ("at_risk", "churned") and rng.random() < 0.08:
                tx_status = str(rng.choice(["failed", "reversed"]))
            else:
                tx_status = str(rng.choice(["completed", "pending", "failed", "reversed"], p=[0.945, 0.025, 0.02, 0.01]))

            tx_rows.append(
                {
                    "transaction_id": tx_id_counter,
                    "account_id": acc.account_id,
                    "customer_id": cid,
                    "region_id": rid,
                    "product_id": acc.product_id,
                    "transaction_ts": tx_dt.strftime("%Y-%m-%d %H:%M:%S"),
                    "amount": amt,
                    "fee_revenue": fee if tx_status == "completed" else 0.0,
                    "direction": "credit" if acc.product_id == 2 and rng.random() < 0.6 else "debit",
                    "channel": channel,
                    "merchant_category": str(rng.choice(MERCHANT_CATEGORIES)),
                    "status": tx_status,
                    "processing_ms": int(rng.integers(120, 1800)) if tx_status == "completed" else int(rng.integers(1500, 6500)),
                }
            )
            tx_id_counter += 1

    df_transactions = pd.DataFrame(tx_rows)

    return {
        "regions": df_regions,
        "products": df_products,
        "customers": df_customers,
        "accounts": df_accounts,
        "transactions": df_transactions,
    }


def generate_benchmark_fallbacks(seed: int = SEED) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate schema-faithful public benchmark fallbacks when raw Kaggle/UCI CSVs
    are not yet placed in data/raw/. Clearly logged in audit_etl_runs."""
    rng = np.random.default_rng(seed)

    # 1. Card fraud benchmark fallback (30,000 rows, ~0.25% fraud, 28 PCA components)
    n_fraud_rows = 30000
    is_fraud = (rng.random(n_fraud_rows) < 0.0025).astype(int)
    v_cols = {f"v{i}": rng.normal(0.0, 1.0, size=n_fraud_rows).astype(np.float32) for i in range(1, 29)}
    # Create realistic fraud signal in v4, v11, v14, v17
    fraud_idx = is_fraud == 1
    v_cols["v4"][fraud_idx] += rng.normal(3.2, 0.9, size=fraud_idx.sum())
    v_cols["v11"][fraud_idx] += rng.normal(2.8, 0.8, size=fraud_idx.sum())
    v_cols["v14"][fraud_idx] -= rng.normal(4.1, 1.1, size=fraud_idx.sum())
    v_cols["v17"][fraud_idx] -= rng.normal(3.5, 1.0, size=fraud_idx.sum())

    amounts = np.round(rng.lognormal(3.5, 1.2, size=n_fraud_rows), 2)
    amounts[fraud_idx] = np.round(rng.lognormal(5.2, 1.1, size=fraud_idx.sum()), 2)

    df_fraud = pd.DataFrame(
        {
            "time_offset_sec": np.sort(rng.integers(0, 172800, size=n_fraud_rows)),
            **v_cols,
            "amount": amounts,
            "is_fraud": is_fraud,
        }
    )

    # 2. Telco-style Churn benchmark fallback (7,043 rows)
    n_churn = 7043
    tenure = rng.integers(1, 73, size=n_churn)
    contract = rng.choice(["Month-to-month", "One year", "Two year"], size=n_churn, p=[0.55, 0.21, 0.24])
    payment = rng.choice(
        ["Electronic check", "Mailed check", "Bank transfer (automatic)", "Credit card (automatic)"],
        size=n_churn,
        p=[0.34, 0.23, 0.22, 0.21],
    )
    paperless = rng.choice([1, 0], size=n_churn, p=[0.59, 0.41])
    monthly = np.round(rng.uniform(20.0, 118.0, size=n_churn), 2)
    total = np.round(monthly * np.maximum(1, tenure) * rng.uniform(0.95, 1.05, size=n_churn), 2)
    svc_cnt = rng.integers(1, 7, size=n_churn)
    tech_sup = rng.choice([1, 0], size=n_churn, p=[0.29, 0.71])

    logit = (
        -1.2
        + np.where(contract == "Month-to-month", 1.5, -0.9)
        - 0.035 * tenure
        + 0.018 * monthly
        + np.where(payment == "Electronic check", 0.55, -0.15)
        - 0.45 * tech_sup
    )
    prob = 1.0 / (1.0 + np.exp(-logit))
    churned = (rng.random(n_churn) < prob).astype(int)

    df_churn = pd.DataFrame(
        {
            "source_customer_id": [f"TELCO-{1000 + i}" for i in range(n_churn)],
            "tenure_months": tenure,
            "contract_type": contract,
            "payment_method": payment,
            "paperless_billing": paperless,
            "monthly_charges": monthly,
            "total_charges": total,
            "service_count": svc_cnt,
            "has_tech_support": tech_sup,
            "churned": churned,
        }
    )

    # 3. UCI Bank Marketing fallback (15,000 rows)
    n_bank = 15000
    age = rng.integers(20, 75, size=n_bank)
    job = rng.choice(["management", "technician", "blue-collar", "admin.", "services", "retired"], size=n_bank)
    marital = rng.choice(["married", "single", "divorced"], size=n_bank, p=[0.60, 0.28, 0.12])
    education = rng.choice(["secondary", "tertiary", "primary"], size=n_bank, p=[0.51, 0.30, 0.19])
    has_def = rng.choice([0, 1], size=n_bank, p=[0.98, 0.02])
    balance = np.round(rng.normal(1400, 2600, size=n_bank), 2)
    housing = rng.choice([0, 1], size=n_bank, p=[0.44, 0.56])
    personal = rng.choice([0, 1], size=n_bank, p=[0.84, 0.16])
    channel = rng.choice(["cellular", "telephone", "unknown"], size=n_bank, p=[0.65, 0.07, 0.28])
    contacts = rng.integers(1, 8, size=n_bank)
    prev_out = rng.choice(["unknown", "failure", "success", "other"], size=n_bank, p=[0.81, 0.11, 0.04, 0.04])

    sub_logit = -2.2 + np.where(prev_out == "success", 2.3, 0.0) + np.where(housing == 0, 0.45, -0.3) + 0.0001 * np.clip(balance, -2000, 10000)
    subscribed = (rng.random(n_bank) < (1.0 / (1.0 + np.exp(-sub_logit)))).astype(int)

    df_bank = pd.DataFrame(
        {
            "age": age,
            "job": job,
            "marital_status": marital,
            "education": education,
            "has_default": has_def,
            "balance": balance,
            "has_housing_loan": housing,
            "has_personal_loan": personal,
            "contact_channel": channel,
            "campaign_contacts": contacts,
            "previous_outcome": prev_out,
            "subscribed_deposit": subscribed,
        }
    )

    return df_fraud, df_churn, df_bank
