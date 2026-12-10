"""Unit tests for ETL data quality validators."""

import pandas as pd

from etl.transform.validators import validate_customers, validate_transactions


def test_validate_transactions_filters_invalid_rows():
    df = pd.DataFrame(
        [
            {
                "account_id": 1,
                "customer_id": 1,
                "region_id": 1,
                "product_id": 1,
                "transaction_ts": "2026-05-01 10:00:00",
                "amount": 120.0,
                "fee_revenue": 1.2,
                "channel": "mobile",
                "status": "completed",
            },
            {
                "account_id": 1,
                "customer_id": 1,
                "region_id": 1,
                "product_id": 1,
                "transaction_ts": "2026-05-01 10:00:00",
                "amount": -50.0,
                "fee_revenue": 0.0,
                "channel": "mobile",
                "status": "completed",
            },
            {
                "account_id": 1,
                "customer_id": 1,
                "region_id": 1,
                "product_id": 1,
                "transaction_ts": "2026-05-01 10:00:00",
                "amount": 40.0,
                "fee_revenue": 0.4,
                "channel": "crypto_untrusted",
                "status": "completed",
            },
        ]
    )
    valid, rejected = validate_transactions(df)
    assert len(valid) == 1
    assert rejected == 2


def test_validate_customers_deduplicates_and_checks_segment():
    df = pd.DataFrame(
        [
            {"external_ref": "MFG-1", "region_id": 1, "segment": "Retail", "signup_date": "2025-01-01", "status": "active"},
            {"external_ref": "MFG-1", "region_id": 1, "segment": "Retail", "signup_date": "2025-01-01", "status": "active"},
            {"external_ref": "MFG-2", "region_id": 1, "segment": "UnknownSeg", "signup_date": "2025-01-01", "status": "active"},
        ]
    )
    valid, rejected = validate_customers(df)
    assert len(valid) == 1
    assert rejected == 2
