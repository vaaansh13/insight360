"""Train and persist 90-day Transaction Volume and Fee Revenue Forecast."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_percentage_error, root_mean_squared_error
from sqlalchemy import text

from backend.app.core.config import get_settings
from backend.app.db.database import get_rw_engine, table_ref


def _build_calendar_features(dates: pd.Series, start_ordinal: int) -> np.ndarray:
    dt = pd.to_datetime(dates)
    trend = (dt.map(pd.Timestamp.toordinal) - start_ordinal).to_numpy(dtype=np.float32)
    dow = dt.dt.day_of_week.to_numpy(dtype=np.float32)
    doy = dt.dt.day_of_year.to_numpy(dtype=np.float32)
    is_weekend = (dow >= 5).astype(np.float32)
    is_q4 = dt.dt.month.isin([11, 12]).astype(np.float32)
    return np.column_stack(
        [
            trend,
            np.sin(2 * np.pi * dow / 7.0),
            np.cos(2 * np.pi * dow / 7.0),
            np.sin(2 * np.pi * doy / 365.25),
            np.cos(2 * np.pi * doy / 365.25),
            is_weekend,
            is_q4,
        ]
    )


def train_and_persist_forecast(database_url: str | None = None, horizon_days: int = 90) -> Dict[str, Any]:
    """Fit daily seasonal-trend Ridge models for transaction volume & fee revenue."""
    settings = get_settings()
    engine = get_rw_engine(database_url)
    is_postgres = engine.dialect.name.startswith("postgresql")

    tx_tbl = table_ref("core", "transactions", is_postgres)
    df_raw = pd.read_sql(
        f"""
        SELECT transaction_ts, fee_revenue
        FROM {tx_tbl}
        WHERE status = 'completed'
        """,
        engine,
    )
    df_raw["tx_date"] = pd.to_datetime(df_raw["transaction_ts"]).dt.floor("D")
    daily = (
        df_raw.groupby("tx_date")
        .agg(volume=("fee_revenue", "count"), revenue=("fee_revenue", "sum"))
        .reset_index()
        .sort_values("tx_date")
    )

    start_ord = int(daily["tx_date"].min().toordinal())
    X = _build_calendar_features(daily["tx_date"], start_ord)
    y_vol = daily["volume"].to_numpy(dtype=np.float32)
    y_rev = daily["revenue"].to_numpy(dtype=np.float32)

    split_idx = max(14, int(len(daily) * 0.85))
    vol_model = Ridge(alpha=5.0).fit(X[:split_idx], y_vol[:split_idx])
    rev_model = Ridge(alpha=5.0).fit(X[:split_idx], y_rev[:split_idx])

    val_rev_pred = np.maximum(1.0, rev_model.predict(X[split_idx:]))
    val_vol_pred = np.maximum(1.0, vol_model.predict(X[split_idx:]))
    rev_resid_std = float(np.std(y_rev[split_idx:] - val_rev_pred)) if len(y_rev[split_idx:]) > 2 else float(np.std(y_rev) * 0.15)

    metrics = {
        "revenue_rmse": round(float(root_mean_squared_error(y_rev[split_idx:], val_rev_pred)), 2),
        "revenue_mape": round(float(mean_absolute_percentage_error(np.maximum(1.0, y_rev[split_idx:]), val_rev_pred)), 4),
        "volume_rmse": round(float(root_mean_squared_error(y_vol[split_idx:], val_vol_pred)), 2),
    }

    # Refit on full history and forecast forward
    vol_full = Ridge(alpha=5.0).fit(X, y_vol)
    rev_full = Ridge(alpha=5.0).fit(X, y_rev)

    last_dt = daily["tx_date"].max()
    future_dates = pd.Series([last_dt + timedelta(days=i) for i in range(1, horizon_days + 1)])
    X_fut = _build_calendar_features(future_dates, start_ord)

    fut_vol = np.maximum(1, np.round(vol_full.predict(X_fut)).astype(int))
    fut_rev = np.maximum(0.0, np.round(rev_full.predict(X_fut), 2))
    margin = 1.645 * rev_resid_std  # ~90% prediction interval

    mr_tbl = table_ref("ml", "model_runs", is_postgres)
    rf_tbl = table_ref("ml", "revenue_forecasts", is_postgres)
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    artifact_path = str(Path(settings.ml_artifacts_dir) / "revenue_forecast_ridge.json")

    with engine.begin() as conn:
        conn.execute(text(f"UPDATE {mr_tbl} SET is_production = {'FALSE' if is_postgres else 0} WHERE task_type = 'revenue_forecast'"))
        res = conn.execute(
            text(
                f"""
                INSERT INTO {mr_tbl}
                (model_name, task_type, dataset_source, algorithm, version_tag, metrics_json, hyperparams_json, artifact_path, is_production, trained_at)
                VALUES ('mfg_revenue_forecast', 'revenue_forecast', 'core_transactions_daily', 'SeasonalRidge', 'v1.0', :metrics, :hparams, :apath, :prod, :ts)
                RETURNING model_run_id
                """
            ),
            {
                "metrics": json.dumps(metrics),
                "hparams": json.dumps({"alpha": 5.0, "horizon_days": horizon_days}),
                "apath": artifact_path,
                "prod": True if is_postgres else 1,
                "ts": now_iso,
            },
        )
        model_run_id = int(res.scalar_one())
        conn.execute(text(f"DELETE FROM {rf_tbl}"))

    df_fut = pd.DataFrame(
        {
            "model_run_id": model_run_id,
            "forecast_date": future_dates.dt.strftime("%Y-%m-%d"),
            "region_id": None,
            "predicted_volume": fut_vol,
            "predicted_revenue": fut_rev,
            "lower_bound": np.round(np.maximum(0.0, fut_rev - margin), 2),
            "upper_bound": np.round(fut_rev + margin, 2),
        }
    )
    if is_postgres:
        df_fut.to_sql("revenue_forecasts", con=engine, schema="ml", if_exists="append", index=False, method="multi")
    else:
        df_fut.to_sql("ml_revenue_forecasts", con=engine, if_exists="append", index=False)

    return {"model_run_id": model_run_id, "metrics": metrics, "forecast_days": len(df_fut)}


if __name__ == "__main__":
    print(json.dumps(train_and_persist_forecast(), indent=2))
