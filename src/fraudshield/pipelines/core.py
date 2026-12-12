"""Pipeline steps as plain functions (easy to test). The Prefect flows in
training.py / monitoring.py wrap these as tasks, adding retries, logging and a UI.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .. import data as D
from ..config import (
    BUNDLE_DIR,
    DRIFT_SHARE_ALERT,
    MLOPS_DIR,
    MODEL_NAME,
    PERF_DROP_ALERT,
    PSI_ALERT,
    REPORTS_DIR,
    SHIFT_INTENSITY,
    SHIFT_LABELLED,
)
from ..drift import build_reference, evidently_report, psi_report, save_json
from ..features import RAW_COLS, transform_frame
from ..gate import GateResult, run_gate
from ..metrics import evaluate
from ..train import Trained, train_baseline, train_lgbm

HISTORY = MLOPS_DIR / "history.json"


def now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def log_event(kind: str, **fields) -> dict:
    """Append to the registry timeline shown on the website."""
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    events = json.loads(HISTORY.read_text()) if HISTORY.exists() else []
    ev = {"at": now(), "kind": kind, **fields}
    events.append(ev)
    HISTORY.write_text(json.dumps(events, indent=2) + "\n")
    return ev


# ------------------------------------------------------------------ data


def ingest() -> tuple[pd.DataFrame, dict]:
    df = D.load()
    m = D.manifest()
    checks = {"rows": len(df), "frauds": int(df["Class"].sum()), "sha256": m["sha256"]}
    if checks["rows"] != m["rows"] or checks["frauds"] != m["frauds"]:
        raise ValueError(f"dataset does not match the manifest: {checks} vs rows={m['rows']} frauds={m['frauds']}")
    return df, checks


def scenario_frames(df: pd.DataFrame, scenario: str, intensity: float = SHIFT_INTENSITY) -> dict[str, pd.DataFrame]:
    """Which rows train, validate and gate each model.

    initial : train on the first 55 % of time, validate on the next 10 %,
              gate on the normal stream (65-78 %).
    retrain : the shifted stream (78-100 %) has arrived; labels came back for its
              first 60 %. Train on everything labelled, validate on the newest
              labelled slice, gate on the most recent 40 % (shifted, unseen).
    """
    s = D.split(df)
    shifted = D.simulate_shift(s.stream_shift, s.train, intensity)
    cut = int(len(shifted) * SHIFT_LABELLED)
    labelled, gate = shifted.iloc[:cut], shifted.iloc[cut:]
    if scenario == "initial":
        return {
            "train": s.train,
            "valid": s.valid,
            "gate": s.stream_normal,
            "reference": s.train,
            "normal": s.stream_normal,
            "shifted": shifted,
            "shifted_labelled": labelled,
            "shifted_gate": gate,
        }
    if scenario == "retrain":
        v = int(len(labelled) * 0.7)
        return {
            "train": pd.concat([s.train, s.valid, s.stream_normal, labelled.iloc[:v]]),
            "valid": labelled.iloc[v:],
            "gate": gate,
            "reference": pd.concat([s.train, s.valid, s.stream_normal, labelled]),
            "normal": s.stream_normal,
            "shifted": shifted,
            "shifted_labelled": labelled,
            "shifted_gate": gate,
        }
    raise ValueError(f"unknown scenario {scenario}")


# ------------------------------------------------------------------ train + register


def train_and_register(frames: dict[str, pd.DataFrame], scenario: str, data_checks: dict) -> tuple[int, Trained, dict]:
    import mlflow

    from .. import registry as R

    client = R.setup()
    tr, va, gate = frames["train"], frames["valid"], frames["gate"]
    with mlflow.start_run(run_name=f"{scenario}-{now()}") as run:
        model = train_lgbm(tr, va)
        base = train_baseline(tr)
        y, amt = gate["Class"].to_numpy(), gate["Amount"].to_numpy()
        ev_model = evaluate(y, model.predict(gate), amt, model.threshold).as_dict()
        ev_base = evaluate(y, base.predict_proba(transform_frame(gate))[:, 1], amt, 0.5).as_dict()
        ev_valid = evaluate(va["Class"].to_numpy(), model.predict(va), va["Amount"].to_numpy(), model.threshold).as_dict()

        mlflow.log_params({k: v for k, v in model.params.items() if k not in ("verbose",)})
        mlflow.log_params(
            {
                "scenario": scenario,
                "train_rows": len(tr),
                "train_frauds": int(tr["Class"].sum()),
                "valid_rows": len(va),
                "gate_rows": len(gate),
                "best_iteration": model.best_iteration,
            }
        )
        mlflow.log_metrics({f"gate_{k}": v for k, v in ev_model.items() if isinstance(v, (int, float))})
        mlflow.log_metrics({f"valid_{k}": v for k, v in ev_valid.items() if isinstance(v, (int, float))})
        mlflow.log_metrics(
            {"baseline_gate_pr_auc": ev_base["pr_auc"], "baseline_gate_recall": ev_base["recall"], "threshold": model.threshold, "train_seconds": model.train_seconds}
        )
        mlflow.set_tags(
            {"threshold": f"{model.threshold:.6f}", "scenario": scenario, "data_sha256": data_checks["sha256"], "data_rows": str(data_checks["rows"]), "model_family": "lightgbm"}
        )
        # MLflow data versioning: the exact training slice is recorded as a dataset input.
        mlflow.log_input(
            mlflow.data.from_pandas(tr[RAW_COLS + ["Class"]].head(1000), source=D.manifest()["url"], name=f"creditcard-{scenario}-train", targets="Class"), context="training"
        )
        imp = dict(zip(model.booster.feature_name(), model.booster.feature_importance("gain").tolist(), strict=True))
        mlflow.log_dict({"feature_importance_gain": imp}, "feature_importance.json")
        info = mlflow.lightgbm.log_model(model.booster, name="model", registered_model_name=MODEL_NAME)
        version = int(info.registered_model_version)
        client.set_registered_model_alias(MODEL_NAME, "challenger", str(version))
        client.set_model_version_tag(MODEL_NAME, str(version), "scenario", scenario)
    log_event(
        "trained",
        version=version,
        scenario=scenario,
        run_id=run.info.run_id,
        gate_pr_auc=ev_model["pr_auc"],
        baseline_pr_auc=ev_base["pr_auc"],
        train_rows=len(tr),
        train_frauds=int(tr["Class"].sum()),
    )
    return version, model, {"model": ev_model, "baseline": ev_base, "valid": ev_valid}


def gate_against_production(version: int, model: Trained, gate_df: pd.DataFrame) -> GateResult:
    from .. import registry as R

    client = R.setup()
    prod = R.alias_version(client, "production")
    champion, champ_thr = None, None
    if prod is not None and prod != version:
        champion = R.load_booster(prod)
        champ_thr = R.version_meta(client, prod)["metrics"].get("threshold", 0.5)
    res = run_gate(model.booster, model.threshold, gate_df, champion, champ_thr)
    client.set_model_version_tag(MODEL_NAME, str(version), "gate", "passed" if res.passed else "failed")
    client.set_model_version_tag(MODEL_NAME, str(version), "gate_reasons", " | ".join(res.reasons))
    log_event(
        "gate",
        version=version,
        against=prod,
        passed=res.passed,
        reasons=res.reasons,
        challenger_pr_auc=res.challenger["pr_auc"],
        champion_pr_auc=(res.champion or {}).get("pr_auc"),
        challenger_recall=res.challenger["recall"],
        champion_recall=(res.champion or {}).get("recall"),
        window_rows=res.window_rows,
        window_frauds=res.window_frauds,
        p99_ms=round(res.challenger_p99_ms, 4),
    )
    return res


# ------------------------------------------------------------------ canary + promotion


def canary_check(version: int, window: pd.DataFrame, share: float = 0.2) -> dict:
    """Route `share` of replayed traffic to the candidate through the real API code
    (in-process), the rest to production, and compare health signals."""
    from fastapi.testclient import TestClient

    from .. import registry as R
    from ..serving.app import create_app

    client = R.setup()
    R.export_bundle(client, "production")
    client.set_registered_model_alias(MODEL_NAME, "candidate", str(version))
    R.export_bundle(client, "candidate")
    app = create_app(bundle_dir=BUNDLE_DIR, routing={"mode": "canary", "canary_share": share})
    sample = window.sample(min(3000, len(window)), random_state=1)
    served: dict[str, list] = {"production": [], "candidate": []}
    errors = 0
    with TestClient(app) as tc:
        for rec in sample[RAW_COLS + ["txn_id"]].to_dict("records"):
            r = tc.post("/v1/predict", json={"transaction_id": f"t{int(rec.pop('txn_id'))}", **rec})
            if r.status_code != 200:
                errors += 1
                continue
            j = r.json()
            served[j["served_by"]].append(j["latency_ms"])
        stats = tc.get("/api/stats").json()
    cand = served["candidate"]
    healthy = errors == 0 and len(cand) > 0 and float(np.percentile(cand, 99)) < 50.0
    result = {
        "version": version,
        "share": share,
        "requests": len(sample),
        "errors": errors,
        "served_by_candidate": len(cand),
        "served_by_production": len(served["production"]),
        "candidate_p99_ms": round(float(np.percentile(cand, 99)), 3) if cand else None,
        "healthy": healthy,
        "api_p99_ms": stats["latency_ms"]["p99"],
    }
    log_event("canary", **result)
    return result


def promote_and_export(version: int, frames: dict[str, pd.DataFrame]) -> dict:
    from .. import registry as R

    client = R.setup()
    previous = R.promote(client, version)
    try:
        client.delete_registered_model_alias(MODEL_NAME, "candidate")
    except Exception:
        pass
    R.export_bundle(client, "production")
    R.export_bundle(client, "previous")
    cand_dir = BUNDLE_DIR / "candidate"
    if cand_dir.exists():
        import shutil

        shutil.rmtree(cand_dir)
    # Reference distributions for online drift monitoring, from the data the new model learned.
    booster = R.load_booster(version)
    ref = frames["reference"]
    ref_sample = ref.sample(min(60_000, len(ref)), random_state=0)
    reference = build_reference(ref_sample, booster.predict(transform_frame(ref_sample)))
    save_json(BUNDLE_DIR / "reference.json", reference)
    log_event("promoted", version=version, previous=previous)
    return {"production": version, "previous": previous}


# ------------------------------------------------------------------ monitoring


def replay_and_detect(frames: dict[str, pd.DataFrame], tag: str) -> dict:
    """Score the replayed stream with production, as the API would log it, and run Evidently."""
    from .. import registry as R

    client = R.setup()
    prod = R.alias_version(client, "production")
    booster = R.load_booster(prod)
    thr = R.version_meta(client, prod)["metrics"].get("threshold", 0.5)
    reference = json.loads((BUNDLE_DIR / "reference.json").read_text())
    out: dict = {"production_version": prod, "windows": {}}
    for name in ("normal", "shifted"):
        cur = frames[name]
        scores = booster.predict(transform_frame(cur))
        ev = evaluate(cur["Class"].to_numpy(), scores, cur["Amount"].to_numpy(), thr).as_dict()
        online = psi_report(reference, cur, scores)
        html = REPORTS_DIR / "drift" / f"{tag}-{name}.html"
        offline = evidently_report(frames["reference"], cur, html)
        out["windows"][name] = {"rows": len(cur), "evaluation": ev, "psi": online, "evidently": offline, "report": str(html.relative_to(REPORTS_DIR.parent))}
    # Performance on the labelled feedback that has come back so far (chargebacks arrive late).
    fb = frames["shifted_labelled"]
    fb_eval = evaluate(fb["Class"].to_numpy(), booster.predict(transform_frame(fb)), fb["Amount"].to_numpy(), thr).as_dict()
    expected = float(R.version_meta(client, prod)["metrics"].get("gate_pr_auc", fb_eval["pr_auc"]))
    out["feedback"] = {"rows": len(fb), "frauds": int(fb["Class"].sum()), "evaluation": fb_eval, "expected_pr_auc": expected}
    for w in out["windows"].values():
        reasons = []
        if w["evidently"]["drift_share"] >= DRIFT_SHARE_ALERT:
            reasons.append(f"data drift: {w['evidently']['drift_share']:.0%} of inputs drifted (alert at {DRIFT_SHARE_ALERT:.0%})")
        if w["psi"].get("score_psi", 0) >= PSI_ALERT:
            reasons.append(f"score drift: PSI {w['psi']['score_psi']:.2f} (alert at {PSI_ALERT})")
        w["triggers"] = reasons
    if fb_eval["pr_auc"] < expected - PERF_DROP_ALERT:
        out["windows"]["shifted"]["triggers"].append(f"performance: PR-AUC {fb_eval['pr_auc']:.2f} on labelled feedback vs {expected:.2f} at release")
    shifted = out["windows"]["shifted"]
    out["retrain"] = bool(shifted["triggers"])
    out["triggers"] = shifted["triggers"]
    log_event(
        "drift",
        production_version=prod,
        normal_share=out["windows"]["normal"]["evidently"]["drift_share"],
        shifted_share=shifted["evidently"]["drift_share"],
        drifted=shifted["evidently"]["drifted"][:8],
        score_psi=shifted["psi"].get("score_psi"),
        shifted_pr_auc=shifted["evaluation"]["pr_auc"],
        normal_pr_auc=out["windows"]["normal"]["evaluation"]["pr_auc"],
        feedback_pr_auc=fb_eval["pr_auc"],
        normal_triggers=out["windows"]["normal"]["triggers"],
        triggers=out["triggers"],
        retrain=out["retrain"],
    )
    save_json(REPORTS_DIR / "drift" / f"{tag}.json", out)
    return out


def export_stream_sample(frames: dict[str, pd.DataFrame], n_legit: int = 900) -> Path:
    """Transactions the website replays: all frauds plus a sample of legitimate ones, per segment."""
    rng = np.random.default_rng(3)
    rows = []
    for seg in ("normal", "shifted"):
        df = frames[seg]
        fraud = df[df["Class"] == 1]
        legit = df[df["Class"] == 0].sample(n_legit, random_state=int(rng.integers(0, 1e6)))
        part = pd.concat([fraud, legit]).sort_values("Time")
        for rec in part[["txn_id", *RAW_COLS, "Class"]].to_dict("records"):
            rec = {k: (round(float(v), 6) if k not in ("txn_id", "Class") else int(v)) for k, v in rec.items()}
            rec["segment"] = seg
            rows.append(rec)
    path = BUNDLE_DIR / "stream.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, separators=(",", ":")))
    return path


def write_summary() -> dict:
    """A compact summary the website and README read (no MLflow needed at serve time)."""
    from .. import registry as R

    client = R.setup()
    versions = []
    for mv in client.search_model_versions(f"name='{MODEL_NAME}'"):
        meta = R.version_meta(client, int(mv.version))
        m = meta["metrics"]
        versions.append(
            {
                "version": meta["version"],
                "created_at": meta["created_at"],
                "aliases": meta["aliases"],
                "scenario": meta["tags"].get("scenario"),
                "gate": meta["tags"].get("gate"),
                "gate_reasons": meta["tags"].get("gate_reasons", "").split(" | ") if meta["tags"].get("gate_reasons") else [],
                "run_id": meta["run_id"],
                "threshold": m.get("threshold"),
                "train_rows": int(float(meta["params"].get("train_rows", 0))),
                "metrics": {k[5:]: v for k, v in m.items() if k.startswith("gate_")},
                "baseline": {"pr_auc": m.get("baseline_gate_pr_auc"), "recall": m.get("baseline_gate_recall")},
                "data_sha256": meta["run_tags"].get("data_sha256"),
            }
        )
    versions.sort(key=lambda v: v["version"])
    history = json.loads(HISTORY.read_text()) if HISTORY.exists() else []
    summary = {"generated_at": now(), "model_name": MODEL_NAME, "versions": versions, "history": history}
    drift_files = sorted((REPORTS_DIR / "drift").glob("*.json"))
    if drift_files:
        summary["latest_drift"] = json.loads(drift_files[-1].read_text())
    save_json(BUNDLE_DIR / "summary.json", summary)
    return summary
