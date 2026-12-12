"""Prefect flow: replay traffic -> drift report -> retrain if drifted.

Run:  python -m fraudshield.pipelines.monitoring
"""

from __future__ import annotations

import argparse
import json

from prefect import flow, get_run_logger, task

from . import core
from .training import training_flow


@task
def detect(frames, tag: str):
    return core.replay_and_detect(frames, tag)


@flow(name="fraudshield-monitoring", log_prints=True)
def monitoring_flow(tag: str = "latest", allow_retrain: bool = True) -> dict:
    log = get_run_logger()
    df, _ = core.ingest()
    frames = core.scenario_frames(df, "initial")
    report = detect(frames, tag)
    n, s = report["windows"]["normal"], report["windows"]["shifted"]
    log.info("normal window : drift share %.2f, PR-AUC %.3f", n["evidently"]["drift_share"], n["evaluation"]["pr_auc"])
    log.info("shifted window: drift share %.2f, PR-AUC %.3f, drifted %s", s["evidently"]["drift_share"], s["evaluation"]["pr_auc"], s["evidently"]["drifted"][:6])
    log.info("triggers: %s", report["triggers"] or "none")
    out = {"drift": {"normal": n["evidently"]["drift_share"], "shifted": s["evidently"]["drift_share"]}, "retrain": report["retrain"], "triggers": report["triggers"]}
    if report["retrain"] and allow_retrain:
        core.log_event("retrain_triggered", reasons=report["triggers"])
        log.warning("drift alert -> starting retraining")
        out["training"] = training_flow("retrain")
    else:
        core.write_summary()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="latest")
    ap.add_argument("--no-retrain", action="store_true")
    a = ap.parse_args()
    res = monitoring_flow(a.tag, not a.no_retrain)
    print(json.dumps(res, indent=2, default=str)[:4000])
