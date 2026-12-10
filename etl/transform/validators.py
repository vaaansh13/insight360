"""Data quality validators for ETL ingestion."""

from __future__ import annotations

from typing import Tuple
import pandas as pd


def validate_transactions(df: pd.DataFrame) -> Tuple[pd.DataFrame, int]:
    """Validate and clean core transactions; return (valid_df, rejected_count)."""
    initial_count = len(df)
    valid = df.copy()
    valid = valid.dropna(
        subset=["account_id", "customer_id", "region_id", "product_id", "transaction_ts", "amount", "status"]
    )
    valid = valid[valid["amount"] > 0]
    valid = valid[valid["fee_revenue"] >= 0]
    valid = valid[valid["status"].isin(["completed", "pending", "failed", "reversed"])]
    valid = valid[valid["channel"].isin(["mobile", "web", "pos", "atm", "wire", "ach"])]
    rejected = initial_count - len(valid)
    return valid.reset_index(drop=True), rejected


def validate_customers(df: pd.DataFrame) -> Tuple[pd.DataFrame, int]:
    """Validate customer records against domain rules."""
    initial_count = len(df)
    valid = df.dropna(subset=["external_ref", "region_id", "segment", "signup_date", "status"]).copy()
    valid = valid.drop_duplicates(subset=["external_ref"])
    valid = valid[valid["segment"].isin(["Retail", "Affluent", "SMB", "Enterprise"])]
    valid = valid[valid["status"].isin(["active", "at_risk", "churned", "suspended"])]
    rejected = initial_count - len(valid)
    return valid.reset_index(drop=True), rejected
