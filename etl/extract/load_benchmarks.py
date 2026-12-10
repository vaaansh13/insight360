"""Load public benchmark CSVs from data/raw/ if present, or use schema-faithful fallbacks."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

import pandas as pd

from etl.synthetic.generate_mfg_data import generate_benchmark_fallbacks


def load_public_benchmarks(
    raw_dir: Path,
    max_fraud_rows: int = 120000,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, str]]:
    """Load Kaggle Credit Card Fraud, Telco Churn, and UCI Bank Marketing datasets.

    When raw CSV files are absent locally, falls back to deterministic synthetic
    benchmark equivalents and records provenance in `sources`.
    """
    fb_fraud, fb_churn, fb_bank = generate_benchmark_fallbacks()
    sources: Dict[str, str] = {}

    # 1. Credit Card Fraud (Kaggle: creditcard.csv)
    fraud_csv = raw_dir / "creditcard.csv"
    if fraud_csv.exists():
        df_fraud = pd.read_csv(fraud_csv)
        df_fraud.columns = [c.strip().lower() for c in df_fraud.columns]
        df_fraud = df_fraud.rename(columns={"time": "time_offset_sec", "class": "is_fraud"})
        if len(df_fraud) > max_fraud_rows:
            frauds = df_fraud[df_fraud["is_fraud"] == 1]
            legit = df_fraud[df_fraud["is_fraud"] == 0].sample(
                n=max_fraud_rows - len(frauds), random_state=42
            )
            df_fraud = pd.concat([frauds, legit], ignore_index=True).sort_values("time_offset_sec")
        sources["card_fraud"] = f"csv:{fraud_csv.name}"
    else:
        df_fraud = fb_fraud
        sources["card_fraud"] = "synthetic_fallback"

    # 2. Telco Customer Churn (Kaggle: WA_Fn-UseC_-Telco-Customer-Churn.csv)
    churn_csv = raw_dir / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    if churn_csv.exists():
        raw_c = pd.read_csv(churn_csv)
        raw_c["TotalCharges"] = pd.to_numeric(raw_c["TotalCharges"], errors="coerce")
        raw_c["TotalCharges"] = raw_c["TotalCharges"].fillna(raw_c["MonthlyCharges"] * raw_c["tenure"])
        svc_cols = [
            "PhoneService", "MultipleLines", "OnlineSecurity",
            "OnlineBackup", "DeviceProtection", "TechSupport",
            "StreamingTV", "StreamingMovies",
        ]
        present_svc = [c for c in svc_cols if c in raw_c.columns]
        service_count = raw_c[present_svc].apply(lambda r: sum(v == "Yes" for v in r), axis=1) if present_svc else 0

        df_churn = pd.DataFrame(
            {
                "source_customer_id": raw_c["customerID"].astype(str),
                "tenure_months": raw_c["tenure"].astype(int),
                "contract_type": raw_c["Contract"].astype(str),
                "payment_method": raw_c["PaymentMethod"].astype(str),
                "paperless_billing": (raw_c["PaperlessBilling"] == "Yes").astype(int),
                "monthly_charges": raw_c["MonthlyCharges"].astype(float),
                "total_charges": raw_c["TotalCharges"].astype(float),
                "service_count": service_count,
                "has_tech_support": (raw_c.get("TechSupport", "No") == "Yes").astype(int),
                "churned": (raw_c["Churn"] == "Yes").astype(int),
            }
        )
        sources["churn_profiles"] = f"csv:{churn_csv.name}"
    else:
        df_churn = fb_churn
        sources["churn_profiles"] = "synthetic_fallback"

    # 3. Bank Marketing (UCI: bank-full.csv, semicolon-delimited)
    bank_csv = raw_dir / "bank-full.csv"
    if bank_csv.exists():
        raw_b = pd.read_csv(bank_csv, sep=";")
        df_bank = pd.DataFrame(
            {
                "age": raw_b["age"].astype(int),
                "job": raw_b["job"].astype(str),
                "marital_status": raw_b["marital"].astype(str),
                "education": raw_b["education"].astype(str),
                "has_default": (raw_b["default"] == "yes").astype(int),
                "balance": raw_b["balance"].astype(float),
                "has_housing_loan": (raw_b["housing"] == "yes").astype(int),
                "has_personal_loan": (raw_b["loan"] == "yes").astype(int),
                "contact_channel": raw_b["contact"].astype(str),
                "campaign_contacts": raw_b["campaign"].astype(int),
                "previous_outcome": raw_b["poutcome"].astype(str),
                "subscribed_deposit": (raw_b["y"] == "yes").astype(int),
            }
        )
        sources["bank_marketing"] = f"csv:{bank_csv.name}"
    else:
        df_bank = fb_bank
        sources["bank_marketing"] = "synthetic_fallback"

    return df_fraud, df_churn, df_bank, sources
