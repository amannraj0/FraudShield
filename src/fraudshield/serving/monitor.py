"""In-process monitoring: Prometheus metrics, latency percentiles and a rolling drift window."""

from __future__ import annotations

import threading
import time
from collections import deque

import numpy as np
import pandas as pd
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

from ..drift import MONITORED, psi_report

BUCKETS = (0.0005, 0.001, 0.0025, 0.005, 0.0075, 0.01, 0.025, 0.05, 0.1, 0.25, 1.0)


class Monitor:
    def __init__(self, reference: dict | None, window: int = 2000):
        self.reference = reference
        self.registry = CollectorRegistry()
        r = self.registry
        self.requests = Counter("fraudshield_predictions_total", "Predictions served", ["model", "version", "decision"], registry=r)
        self.latency = Histogram("fraudshield_prediction_latency_seconds", "Model scoring latency", ["model"], buckets=BUCKETS, registry=r)
        self.http_latency = Histogram("fraudshield_http_request_duration_seconds", "End-to-end request latency", ["route"], buckets=BUCKETS, registry=r)
        self.invalid = Counter("fraudshield_invalid_requests_total", "Requests rejected by validation", registry=r)
        self.score_hist = Histogram("fraudshield_fraud_score", "Distribution of fraud scores", buckets=(0.001, 0.01, 0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0), registry=r)
        self.shadow_disagree = Counter("fraudshield_shadow_disagreements_total", "Shadow model decided differently", registry=r)
        self.drift_share = Gauge("fraudshield_drift_share", "Share of monitored inputs with PSI >= alert level", registry=r)
        self.score_psi = Gauge("fraudshield_score_psi", "PSI of the fraud score vs training", registry=r)
        self.feature_psi = Gauge("fraudshield_feature_psi", "PSI per input feature", ["feature"], registry=r)
        self.model_info = Gauge("fraudshield_model_info", "Loaded model versions", ["alias", "version"], registry=r)
        self.window: deque = deque(maxlen=window)
        self.scores: deque = deque(maxlen=window)
        self.lat_ms: deque = deque(maxlen=5000)
        self.decisions = {"approve": 0, "review": 0}
        self.by_model: dict[str, int] = {}
        self.started = time.time()
        self.lock = threading.Lock()
        self._last_drift: dict | None = None
        self._last_drift_at = 0.0

    def observe(self, record: dict, score: float, decision: str, model: str, version: int, latency_s: float) -> None:
        with self.lock:
            self.window.append([record[c] for c in MONITORED])
            self.scores.append(score)
            self.lat_ms.append(latency_s * 1000)
            self.decisions[decision] += 1
            self.by_model[model] = self.by_model.get(model, 0) + 1
        self.requests.labels(model, str(version), decision).inc()
        self.latency.labels(model).observe(latency_s)
        self.score_hist.observe(score)

    def drift(self, min_rows: int = 200, max_age_s: float = 2.0) -> dict:
        if self.reference is None:
            return {"status": "unavailable", "rows": 0}
        now = time.time()
        if self._last_drift and now - self._last_drift_at < max_age_s:
            return self._last_drift
        with self.lock:
            rows = list(self.window)
            scores = np.array(self.scores)
        if len(rows) < min_rows:
            return {"status": "warming_up", "rows": len(rows), "needed": min_rows}
        df = pd.DataFrame(rows, columns=MONITORED)
        rep = psi_report(self.reference, df, scores)
        rep["rows"] = len(rows)
        self.drift_share.set(rep["drift_share"])
        self.score_psi.set(rep.get("score_psi", 0.0))
        for f, v in rep["features"].items():
            self.feature_psi.labels(f).set(v)
        self._last_drift, self._last_drift_at = rep, now
        return rep

    def reset_window(self) -> None:
        with self.lock:
            self.window.clear()
            self.scores.clear()
        self._last_drift = None

    def latency_summary(self) -> dict:
        with self.lock:
            lat = np.array(self.lat_ms)
        if len(lat) == 0:
            return {"p50": None, "p95": None, "p99": None, "count": 0}
        p50, p95, p99 = np.percentile(lat, [50, 95, 99])
        return {"p50": round(float(p50), 3), "p95": round(float(p95), 3), "p99": round(float(p99), 3), "count": int(len(lat))}
