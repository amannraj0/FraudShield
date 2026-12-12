"""A model exported from the registry: LightGBM text model + metadata. No MLflow needed at serve time."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import lightgbm as lgb
import numpy as np

from ..features import FEATURES, transform_records

PRETTY = {"amount_log": "Amount", "hour_sin": "Time of day", "hour_cos": "Time of day"}


@dataclass
class ModelBundle:
    alias: str
    version: int
    threshold: float
    booster: lgb.Booster
    meta: dict

    @classmethod
    def load(cls, path: Path) -> ModelBundle:
        meta = json.loads((path / "meta.json").read_text())
        if meta.get("features") != FEATURES:
            raise ValueError(f"{path}: feature list does not match this code version")
        booster = lgb.Booster(model_file=str(path / "model.txt"))
        booster.params["num_threads"] = 1  # single-row scoring is faster single-threaded
        return cls(meta.get("alias", path.name), int(meta["version"]), float(meta["threshold"]), booster, meta)

    def score(self, records: list[dict]) -> np.ndarray:
        return self.booster.predict(transform_records(records), num_threads=1)

    def explain(self, record: dict, top: int = 5) -> list[dict]:
        x = transform_records([record])
        contrib = self.booster.predict(x, pred_contrib=True, num_threads=1)[0][:-1]
        merged: dict[str, list[float]] = {}
        for name, c, v in zip(FEATURES, contrib, x[0], strict=True):
            key = PRETTY.get(name, name)
            val = record["Amount"] if key == "Amount" else (record["Time"] % 86400 / 3600 if key == "Time of day" else float(v))
            m = merged.setdefault(key, [0.0, val])
            m[0] += float(c)
        ranked = sorted(merged.items(), key=lambda kv: -abs(kv[1][0]))[:top]
        return [{"feature": k, "contribution": round(c, 4), "value": round(v, 4)} for k, (c, v) in ranked]
