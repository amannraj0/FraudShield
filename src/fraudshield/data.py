"""Data: download with checksum verification, time-ordered splits, and the simulated shift.

Data versioning: data/manifest.json pins the exact file (URL, SHA-256, row and
fraud counts). The pipeline refuses to train on anything else, and the hash is
logged to MLflow with every run, so every model version points at the exact
bytes it was trained on.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .config import MANIFEST, RAW_CSV, SEED, SPLIT_STREAM_SHIFT, SPLIT_TRAIN, SPLIT_VALID
from .features import PCA_COLS, RAW_COLS


def manifest() -> dict:
    return json.loads(MANIFEST.read_text())


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_raw(path: Path = RAW_CSV) -> Path:
    """Download the pinned dataset if missing, and verify its checksum."""
    m = manifest()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        with urllib.request.urlopen(m["url"], timeout=600) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        tmp.rename(path)
    digest = sha256(path)
    if digest != m["sha256"]:
        raise ValueError(f"dataset checksum mismatch: got {digest}, manifest pins {m['sha256']}")
    return path


def load(path: Path = RAW_CSV) -> pd.DataFrame:
    df = pd.read_csv(ensure_raw(path))
    missing = [c for c in [*RAW_COLS, "Class"] if c not in df.columns]
    if missing:
        raise ValueError(f"dataset is missing columns {missing}")
    if df[RAW_COLS].isna().any().any():
        raise ValueError("dataset has missing values")
    df["Class"] = df["Class"].astype(str).str.strip('"').astype(int)
    df = df.sort_values("Time", kind="stable").reset_index(drop=True)
    df["txn_id"] = np.arange(len(df))
    return df


@dataclass
class Splits:
    train: pd.DataFrame
    valid: pd.DataFrame
    stream_normal: pd.DataFrame
    stream_shift: pd.DataFrame  # the raw rows; apply simulate_shift() to get the shifted view


def split(df: pd.DataFrame) -> Splits:
    """Stratified random split into train / valid / normal stream / shift stream.

    Why not split by time? The dataset covers only two days, and several PCA
    features follow the time of day. A time-based split makes any later window
    look "drifted" just because it is night instead of day, which would hide the
    effect we want to demonstrate. A random, fraud-stratified holdout keeps the
    normal stream in-distribution, so the injected shift is the only drift.
    Each part is replayed in time order.
    """
    rng = np.random.default_rng(SEED)
    u = np.empty(len(df))
    for cls in (0, 1):
        idx = np.flatnonzero(df["Class"].to_numpy() == cls)
        u[idx] = (rng.permutation(len(idx)) + 0.5) / len(idx)
    parts = [u < SPLIT_TRAIN, (u >= SPLIT_TRAIN) & (u < SPLIT_VALID), (u >= SPLIT_VALID) & (u < SPLIT_STREAM_SHIFT), u >= SPLIT_STREAM_SHIFT]
    return Splits(*(df.loc[m].sort_values("Time", kind="stable").copy() for m in parts))


# Fraud's strongest separating signals in this dataset (very negative for fraud).
FRAUD_SIGNALS = ["V14", "V12", "V10", "V17", "V16", "V3", "V7", "V11", "V4"]


def simulate_shift(df: pd.DataFrame, reference: pd.DataFrame, intensity: float = 1.0, seed: int = 7) -> pd.DataFrame:
    """A documented, synthetic distribution shift used to exercise the MLOps loop.

    Covariate shift (what everyone's spending looks like):
      - amounts grow by 80 % (new merchant mix / price rises)
      - 40 % of transactions come through a new payment channel that moves
        them along V1-V5
    Concept shift (what fraud looks like): a new fraud ring
      - fraud's usual signatures (V14, V12, V10, V17, …) move 70 % of the way
        towards normal transactions, so the old model starts missing them
      - the ring leaves a new trace on V21 and V27 that the old model never
        needed, so a retrained model can learn it from fresh labels
    """
    if intensity <= 0:
        return df.copy()
    rng = np.random.default_rng(seed)
    out = df.copy()
    legit_mean = reference.loc[reference["Class"] == 0, PCA_COLS].mean()
    std = reference[PCA_COLS].std()

    out["Amount"] = out["Amount"] * (1.0 + 0.8 * intensity)
    channel = rng.random(len(out)) < 0.40
    for c, k in {"V1": 1.2, "V2": -0.9, "V3": 0.8, "V4": 0.6, "V5": -0.7}.items():
        out.loc[channel, c] += k * intensity * std[c]

    fraud = out["Class"] == 1
    k = 0.7 * intensity
    for c in FRAUD_SIGNALS:
        out.loc[fraud, c] = out.loc[fraud, c] + k * (legit_mean[c] - out.loc[fraud, c])
    out.loc[fraud, "V21"] += (2.5 * intensity) * std["V21"] + rng.normal(0, 0.3 * std["V21"], fraud.sum())
    out.loc[fraud, "V27"] += (2.0 * intensity) * std["V27"] + rng.normal(0, 0.3 * std["V27"], fraud.sum())
    return out
