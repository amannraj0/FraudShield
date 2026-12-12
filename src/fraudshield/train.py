"""Model training: a LightGBM model and a logistic-regression baseline."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .config import SEED
from .features import FEATURES, transform_frame
from .metrics import best_threshold

LGBM_PARAMS = {
    "objective": "binary",
    "learning_rate": 0.05,
    "num_leaves": 31,
    "min_child_samples": 40,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    "verbose": -1,
    "seed": SEED,
    "deterministic": True,
    "num_threads": 2,
}


@dataclass
class Trained:
    booster: lgb.Booster
    threshold: float
    best_iteration: int
    train_seconds: float
    params: dict = field(default_factory=dict)

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return self.booster.predict(transform_frame(df), num_iteration=self.best_iteration)


def train_lgbm(train: pd.DataFrame, valid: pd.DataFrame, rounds: int = 2000) -> Trained:
    t = time.time()
    dtrain = lgb.Dataset(transform_frame(train), train["Class"].to_numpy(), feature_name=FEATURES, free_raw_data=False)
    dvalid = lgb.Dataset(transform_frame(valid), valid["Class"].to_numpy(), reference=dtrain)
    booster = lgb.train(LGBM_PARAMS, dtrain, rounds, valid_sets=[dvalid], callbacks=[lgb.early_stopping(100, verbose=False)])
    best = booster.best_iteration or booster.current_iteration()
    p = booster.predict(transform_frame(valid), num_iteration=best)
    thr = best_threshold(valid["Class"].to_numpy(), p, valid["Amount"].to_numpy())
    return Trained(booster, thr, best, time.time() - t, {**LGBM_PARAMS, "num_boost_round": rounds, "early_stopping": 100})


def train_baseline(train: pd.DataFrame):
    """Logistic regression on the same features: the bar LightGBM must clear."""
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced", alpha=10.0))
    model.fit(transform_frame(train), train["Class"].to_numpy())
    return model
