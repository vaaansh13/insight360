"""Hardware detection and XGBoost configuration tuned for Intel i7 + NVIDIA GTX (4GB VRAM)."""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict

import numpy as np
import xgboost as xgb


@lru_cache(maxsize=1)
def detect_compute_profile() -> Dict[str, Any]:
    """Probe CUDA availability for XGBoost and return safe hardware parameters.

    Tuned for laptop Intel i7 CPUs and 4GB VRAM GPUs (e.g., GTX 1650):
    uses histogram tree building (`tree_method='hist'`, `max_bin=256`) and
    automatically falls back to multi-core CPU if CUDA runtime is unavailable.
    """
    profile: Dict[str, Any] = {
        "xgboost_version": xgb.__version__,
        "cuda_available": False,
        "xgb_device": "cpu",
        "tree_method": "hist",
        "max_bin": 256,
        "n_jobs": -1,
    }
    try:
        X_probe = np.random.default_rng(0).normal(size=(64, 4)).astype(np.float32)
        y_probe = np.array([0, 1] * 32, dtype=np.int32)
        clf = xgb.XGBClassifier(
            n_estimators=4,
            max_depth=3,
            tree_method="hist",
            device="cuda",
            max_bin=256,
            eval_metric="logloss",
        )
        clf.fit(X_probe, y_probe)
        profile["cuda_available"] = True
        profile["xgb_device"] = "cuda"
    except Exception:
        profile["cuda_available"] = False
        profile["xgb_device"] = "cpu"
    return profile


def get_xgb_classifier_kwargs(**overrides: Any) -> Dict[str, Any]:
    """Build XGBClassifier keyword arguments optimized for the detected hardware."""
    prof = detect_compute_profile()
    params: Dict[str, Any] = {
        "tree_method": prof["tree_method"],
        "device": prof["xgb_device"],
        "max_bin": prof["max_bin"],
        "n_estimators": 220,
        "max_depth": 5,
        "learning_rate": 0.06,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "random_state": 42,
        "eval_metric": "logloss",
    }
    if prof["xgb_device"] == "cpu":
        params["n_jobs"] = prof["n_jobs"]
    params.update(overrides)
    return params
