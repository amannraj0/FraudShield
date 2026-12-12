from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fraudshield.features import PCA_COLS


def make_frame(n: int = 4000, fraud_rate: float = 0.03, seed: int = 0, shift: float = 0.0) -> pd.DataFrame:
    """A small synthetic stand-in for the real dataset: frauds are separated on V14/V12/V10."""
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < fraud_rate).astype(int)
    X = rng.normal(0, 1, (n, len(PCA_COLS)))
    for c in ("V14", "V12", "V10"):
        X[y == 1, PCA_COLS.index(c)] -= 3.0
    X[:, 0] += shift
    df = pd.DataFrame(X, columns=PCA_COLS)
    df["Time"] = np.sort(rng.uniform(0, 172_800, n))
    df["Amount"] = rng.lognormal(3.0, 1.2, n) * (1 + shift)
    df["Class"] = y
    df["txn_id"] = np.arange(n)
    return df


@pytest.fixture
def frame() -> pd.DataFrame:
    return make_frame()
