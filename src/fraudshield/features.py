"""Feature engineering shared by training and serving.

Online/offline consistency: the API imports exactly this module, and a test
asserts that transforming a DataFrame and transforming single API requests
give bit-identical feature vectors.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np
import pandas as pd

PCA_COLS = [f"V{i}" for i in range(1, 29)]
RAW_COLS = ["Time", *PCA_COLS, "Amount"]
FEATURES = [*PCA_COLS, "amount_log", "hour_sin", "hour_cos"]

SECONDS_PER_DAY = 86_400.0


def _hour_angle(seconds: float) -> float:
    return 2.0 * math.pi * ((seconds % SECONDS_PER_DAY) / SECONDS_PER_DAY)


def transform_frame(df: pd.DataFrame) -> np.ndarray:
    """Raw transactions (DataFrame) -> float64 feature matrix in FEATURES order."""
    ang = 2.0 * np.pi * ((df["Time"].to_numpy(np.float64) % SECONDS_PER_DAY) / SECONDS_PER_DAY)
    out = np.empty((len(df), len(FEATURES)), dtype=np.float64)
    out[:, :28] = df[PCA_COLS].to_numpy(np.float64)
    out[:, 28] = np.log1p(df["Amount"].to_numpy(np.float64))
    out[:, 29] = np.sin(ang)
    out[:, 30] = np.cos(ang)
    return out


def transform_records(records: Sequence[Mapping[str, float]]) -> np.ndarray:
    """Raw transactions (list of dicts, as received by the API) -> feature matrix."""
    out = np.empty((len(records), len(FEATURES)), dtype=np.float64)
    for i, r in enumerate(records):
        for j, c in enumerate(PCA_COLS):
            out[i, j] = float(r[c])
        out[i, 28] = math.log1p(float(r["Amount"]))
        ang = _hour_angle(float(r["Time"]))
        out[i, 29] = math.sin(ang)
        out[i, 30] = math.cos(ang)
    return out
