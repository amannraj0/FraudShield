"""Prefect flow: train -> register -> gate -> (canary) -> promote -> export.

Run:  python -m fraudshield.pipelines.training --scenario initial
"""

from __future__ import annotations

import argparse
import json

from prefect import flow, get_run_logger, task

from . import core


@task(retries=2, retry_delay_seconds=5)
def ingest():
    return core.ingest()


@task
def build_frames(df, scenario: str):
    return core.scenario_frames(df, scenario)


@task
def train_register(frames, scenario: str, checks: dict):
    return core.train_and_register(frames, scenario, checks)


@task
def quality_gate(version: int, model, gate_df):
    return core.gate_against_production(version, model, gate_df)


@task
def canary(version: int, window):
    return core.canary_check(version, window)


@task
def promote(version: int, frames):
    return core.promote_and_export(version, frames)


@flow(name="fraudshield-training", log_prints=True)
def training_flow(scenario: str = "initial", use_canary: bool | None = None) -> dict:
    log = get_run_logger()
    df, checks = ingest()
    frames = build_frames(df, scenario)
    version, model, ev = train_register(frames, scenario, checks)
    log.info("registered v%s  gate-window PR-AUC %.3f (baseline %.3f)", version, ev["model"]["pr_auc"], ev["baseline"]["pr_auc"])
    gate = quality_gate(version, model, frames["gate"])
    for r in gate.reasons:
        log.info("gate: %s", r)
    out = {"version": version, "gate": gate.as_dict(), "evaluation": ev, "promoted": False}
    if not gate.passed:
        log.warning("v%s FAILED the gate; production unchanged", version)
        core.write_summary()
        return out
    if use_canary is None:
        use_canary = gate.champion is not None
    if use_canary:
        c = canary(version, frames["gate"])
        out["canary"] = c
        if not c["healthy"]:
            log.warning("canary unhealthy, not promoting: %s", c)
            core.write_summary()
            return out
    out["promotion"] = promote(version, frames)
    out["promoted"] = True
    core.export_stream_sample(frames)
    core.write_summary()
    log.info("v%s is now production", version)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="initial", choices=["initial", "retrain"])
    a = ap.parse_args()
    res = training_flow(a.scenario)
    print(json.dumps({k: v for k, v in res.items() if k != "evaluation"}, indent=2, default=str))
