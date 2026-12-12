"""MLflow tracking + model registry helpers.

Lifecycle of a model version:
  register  -> alias "challenger"
  gate pass -> alias "production" moves to it (the previous one is kept as "previous")
  export    -> serving_model/<alias>/ (model.txt + meta.json) baked into the API image
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
import lightgbm as lgb  # noqa: E402
import mlflow  # noqa: E402
from mlflow import MlflowClient  # noqa: E402
from mlflow.exceptions import MlflowException  # noqa: E402

from .config import BUNDLE_DIR, EXPERIMENT, MLFLOW_ARTIFACTS, MLFLOW_URI, MLOPS_DIR, MODEL_NAME  # noqa: E402
from .features import FEATURES  # noqa: E402


def setup() -> MlflowClient:
    MLOPS_DIR.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(MLFLOW_URI)
    mlflow.set_registry_uri(MLFLOW_URI)
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=Path(MLFLOW_ARTIFACTS).absolute().as_uri())
    mlflow.set_experiment(EXPERIMENT)
    return MlflowClient()


def alias_version(client: MlflowClient, alias: str) -> int | None:
    try:
        return int(client.get_model_version_by_alias(MODEL_NAME, alias).version)
    except MlflowException:
        return None


def load_booster(version: int) -> lgb.Booster:
    return mlflow.lightgbm.load_model(f"models:/{MODEL_NAME}/{version}")


def version_meta(client: MlflowClient, version: int) -> dict:
    mv = client.get_model_version(MODEL_NAME, str(version))
    run = client.get_run(mv.run_id)
    return {
        "version": int(version),
        "run_id": mv.run_id,
        "created_at": datetime.fromtimestamp(mv.creation_timestamp / 1000, tz=UTC).isoformat(),
        "aliases": list(mv.aliases),
        "tags": dict(mv.tags),
        "params": dict(run.data.params),
        "metrics": dict(run.data.metrics),
        "run_tags": {k: v for k, v in run.data.tags.items() if not k.startswith("mlflow.")},
    }


def promote(client: MlflowClient, version: int) -> int | None:
    previous = alias_version(client, "production")
    if previous is not None and previous != version:
        client.set_registered_model_alias(MODEL_NAME, "previous", str(previous))
    client.set_registered_model_alias(MODEL_NAME, "production", str(version))
    try:
        client.delete_registered_model_alias(MODEL_NAME, "challenger")
    except MlflowException:
        pass
    return previous


def export_bundle(client: MlflowClient, alias: str, extra: dict | None = None) -> Path | None:
    """Write the model behind `alias` to serving_model/<alias>/ for the API image."""
    version = alias_version(client, alias)
    target = BUNDLE_DIR / alias
    if version is None:
        if target.exists():
            shutil.rmtree(target)
        return None
    booster = load_booster(version)
    target.mkdir(parents=True, exist_ok=True)
    booster.save_model(str(target / "model.txt"))
    meta = version_meta(client, version)
    meta.update({"alias": alias, "features": FEATURES, "exported_at": datetime.now(UTC).isoformat()})
    meta["threshold"] = float(meta["run_tags"].get("threshold", meta["metrics"].get("threshold", 0.5)))
    if extra:
        meta.update(extra)
    (target / "meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    return target
