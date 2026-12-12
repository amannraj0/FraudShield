"""Drift detection.

Two layers, like most production systems:
  * Online (in the API, every few seconds): Population Stability Index (PSI) of
    each input and of the model's score, against bins fixed at training time.
    Cheap enough to run on every request window; feeds /metrics and the dashboard.
  * Offline (scheduled job): an Evidently report on the replayed traffic,
    per-feature statistical tests plus an HTML report kept with the run. Its
    drift share decides whether to start retraining.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DRIFT_SHARE_ALERT, PSI_ALERT, PSI_WARN
from .features import PCA_COLS

MONITORED = ["Amount", *PCA_COLS]
EPS = 1e-4


def build_reference(df: pd.DataFrame, scores: np.ndarray, bins: int = 10) -> dict:
    """Quantile bin edges and expected proportions for each monitored column and for the score."""
    ref: dict = {"columns": {}, "rows": int(len(df))}
    for c in MONITORED:
        v = df[c].to_numpy(np.float64)
        edges = np.unique(np.quantile(v, np.linspace(0, 1, bins + 1))[1:-1])
        counts = np.bincount(np.searchsorted(edges, v, side="right"), minlength=len(edges) + 1)
        ref["columns"][c] = {"edges": edges.round(6).tolist(), "expected": (counts / counts.sum()).round(6).tolist(), "mean": float(v.mean()), "std": float(v.std())}
    s_edges = np.unique(np.quantile(scores, np.linspace(0, 1, bins + 1))[1:-1])
    s_counts = np.bincount(np.searchsorted(s_edges, scores, side="right"), minlength=len(s_edges) + 1)
    ref["score"] = {"edges": s_edges.tolist(), "expected": (s_counts / s_counts.sum()).round(6).tolist()}
    return ref


def psi(expected: np.ndarray, actual_counts: np.ndarray) -> float:
    a = actual_counts / max(1, actual_counts.sum())
    e = np.clip(np.asarray(expected, dtype=np.float64), EPS, None)
    a = np.clip(a, EPS, None)
    return float(np.sum((a - e) * np.log(a / e)))


def psi_column(spec: dict, values: np.ndarray) -> float:
    edges = np.asarray(spec["edges"])
    counts = np.bincount(np.searchsorted(edges, values, side="right"), minlength=len(edges) + 1)
    return psi(np.asarray(spec["expected"]), counts)


def psi_report(reference: dict, df: pd.DataFrame, scores: np.ndarray | None = None) -> dict:
    per = {c: round(psi_column(reference["columns"][c], df[c].to_numpy(np.float64)), 4) for c in MONITORED}
    out = {
        "features": per,
        "drifted": sorted([c for c, v in per.items() if v >= PSI_ALERT], key=lambda c: -per[c]),
        "warning": sorted([c for c, v in per.items() if PSI_WARN <= v < PSI_ALERT], key=lambda c: -per[c]),
    }
    out["drift_share"] = round(len(out["drifted"]) / len(MONITORED), 4)
    if scores is not None:
        out["score_psi"] = round(psi_column(reference["score"], scores), 4)
    out["status"] = "alert" if out["drift_share"] >= DRIFT_SHARE_ALERT or out.get("score_psi", 0) >= PSI_ALERT else ("warning" if out["drifted"] or out["warning"] else "ok")
    return out


def evidently_report(reference: pd.DataFrame, current: pd.DataFrame, html_path: Path | None = None, sample: int = 20_000, seed: int = 0) -> dict:
    """Run Evidently's data-drift preset and summarise it. Large frames are sampled for speed."""
    os.environ.setdefault("EVIDENTLY_DISABLE_TELEMETRY", "1")
    from evidently import Report
    from evidently.presets import DataDriftPreset

    cols = MONITORED
    ref = reference[cols].sample(min(sample, len(reference)), random_state=seed)
    cur = current[cols].sample(min(sample, len(current)), random_state=seed)
    snap = Report([DataDriftPreset(drift_share=DRIFT_SHARE_ALERT)]).run(current_data=cur, reference_data=ref)
    if html_path:
        html_path.parent.mkdir(parents=True, exist_ok=True)
        snap.save_html(str(html_path))
    per: dict[str, float] = {}
    share = 0.0
    for m in snap.dict()["metrics"]:
        name = str(m.get("metric_name") or m.get("metric_id") or "")
        val = m.get("value")
        if name.startswith("DriftedColumnsCount") and isinstance(val, dict):
            share = float(val.get("share", 0.0))
        elif name.startswith("ValueDrift(column="):
            col = name.split("column=")[1].split(",")[0]
            per[col] = round(float(val), 4)
    drifted = sorted([c for c, v in per.items() if v >= 0.1], key=lambda c: -per[c])
    return {
        "drift_share": round(share, 4),
        "drifted": drifted,
        "scores": per,
        "method": "Evidently DataDriftPreset",
        "retrain": share >= DRIFT_SHARE_ALERT,
        "reference_rows": len(ref),
        "current_rows": len(cur),
    }


def save_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n")
