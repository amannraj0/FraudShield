"""FraudShield: real-time card-fraud scoring with a full MLOps loop."""

import os as _os

__version__ = "1.0.0"
for _k, _v in {
    "MLFLOW_DISABLE_TELEMETRY": "true",
    "DO_NOT_TRACK": "1",
    "PREFECT_SERVER_ANALYTICS_ENABLED": "false",
    "EVIDENTLY_DISABLE_TELEMETRY": "1",
    "GIT_PYTHON_REFRESH": "quiet",
}.items():
    _os.environ.setdefault(_k, _v)
