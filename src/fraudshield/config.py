"""Central configuration. Every path and number the pipeline depends on lives here."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("FRAUDSHIELD_ROOT", Path(__file__).resolve().parents[2]))
DATA_DIR = Path(os.environ.get("FRAUDSHIELD_DATA", ROOT / "data"))
RAW_CSV = DATA_DIR / "creditcard.csv"
MANIFEST = ROOT / "data" / "manifest.json"

MLOPS_DIR = ROOT / "mlops"
MLFLOW_URI = os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{(MLOPS_DIR / 'mlflow.db').as_posix()}")
# The committed registry uses /mlops/artifacts (a symlink to ./mlops in CI, a volume in docker-compose),
# so the paths stored in mlflow.db are valid on every machine that mounts mlops/ there.
MLFLOW_ARTIFACTS = os.environ.get("FRAUDSHIELD_ARTIFACT_ROOT", (MLOPS_DIR / "artifacts").as_posix())
EXPERIMENT = "fraudshield"
MODEL_NAME = "fraudshield-lgbm"

BUNDLE_DIR = Path(os.environ.get("FRAUDSHIELD_BUNDLE", ROOT / "serving_model"))
REPORTS_DIR = ROOT / "reports"

SEED = 42

# Time-based split of the 48-hour dataset (fractions of rows ordered by time).
SPLIT_TRAIN = 0.60  # share of rows used for training
SPLIT_VALID = 0.70  # next 10 %: validation (early stopping, threshold)
SPLIT_STREAM_SHIFT = 0.82  # next 12 %: normal stream; last 18 %: stream with a simulated shift
SHIFT_LABELLED = 0.50  # labels have come back for the first half of the shifted stream; the rest is the gate window

# Business costs used to pick the decision threshold.
REVIEW_COST = 10.0  # cost of manually reviewing one flagged transaction
MIN_FRAUD_LOSS = 5.0  # a missed fraud costs at least this much, otherwise its amount

# Quality gate.
GATE_MIN_PR_AUC = 0.70  # absolute floor for the very first production model
GATE_MIN_DELTA = 0.0  # challenger must beat the champion's PR-AUC by more than this
GATE_MAX_RECALL_DROP = 0.02  # and may not lose more recall than this at the operating point
LATENCY_BUDGET_MS = 10.0  # p99 single-prediction latency target for the API

# Drift.
PSI_WARN = 0.10
PSI_ALERT = 0.25
DRIFT_SHARE_ALERT = 0.15  # data-drift alert when at least this share of monitored inputs drift
MAX_ALERT_RATE = 0.01  # never flag more than 1 % of transactions (keeps the review team sane)
SHIFT_INTENSITY = 1.0  # strength of the simulated shift used by the drift demo
PERF_DROP_ALERT = 0.15  # retrain if PR-AUC on labelled feedback falls this far below the gate result
