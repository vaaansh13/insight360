"""Unified ML training entrypoint for Churn, Anomaly Detection, and Forecasting."""

from __future__ import annotations

import json

from ml.training.hardware import detect_compute_profile
from ml.training.train_anomaly import train_and_score_anomalies
from ml.training.train_churn import train_and_score_churn
from ml.training.train_forecast import train_and_persist_forecast


def run_all_models(database_url: str | None = None) -> dict:
    hw = detect_compute_profile()
    churn_res = train_and_score_churn(database_url=database_url)
    anomaly_res = train_and_score_anomalies(database_url=database_url)
    forecast_res = train_and_persist_forecast(database_url=database_url)
    return {
        "hardware_profile": hw,
        "churn": churn_res,
        "anomaly": anomaly_res,
        "forecast": forecast_res,
    }


if __name__ == "__main__":
    print(json.dumps(run_all_models(), indent=2))
