"""CI quality gate: does this commit's training code still produce a model at
least as good as the one in production?

Trains a candidate with the current code on the retraining data and scores it
against the committed production model on the same held-out window. Promotion
in the pipeline needs a strict improvement; in CI a tolerance of 0.005 PR-AUC
lets a refactor that reproduces the same model pass while any real regression
fails the build.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fraudshield import data as D  # noqa: E402
from fraudshield.config import BUNDLE_DIR  # noqa: E402
from fraudshield.gate import run_gate  # noqa: E402
from fraudshield.pipelines.core import scenario_frames  # noqa: E402
from fraudshield.serving.bundle import ModelBundle  # noqa: E402
from fraudshield.train import train_lgbm  # noqa: E402

TOLERANCE = -0.005


def main() -> int:
    df = D.load()
    prod = ModelBundle.load(BUNDLE_DIR / "production")
    scenario = prod.meta.get("tags", {}).get("scenario", "retrain")
    frames = scenario_frames(df, scenario)
    cand = train_lgbm(frames["train"], frames["valid"])
    res = run_gate(cand.booster, cand.threshold, frames["gate"], prod.booster, prod.threshold, min_delta=TOLERANCE)
    ch, pr = res.challenger, res.champion
    md = [
        f"## Model quality gate: {'PASSED' if res.passed else 'FAILED'}",
        "",
        f"Candidate trained by this commit vs production **v{prod.version}**, on {res.window_rows:,} unseen transactions ({res.window_frauds} frauds).",
        "",
        "| metric | production | candidate |",
        "|---|---:|---:|",
        *[f"| {k} | {pr[k]:.4f} | {ch[k]:.4f} |" for k in ("pr_auc", "roc_auc", "recall", "precision", "recall_at_1pct_fpr")],
        f"| p99 latency (ms) | | {res.challenger_p99_ms:.3f} |",
        "",
        *[f"- {r}" for r in res.reasons],
    ]
    text = "\n".join(md)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(text + "\n")
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "quality_gate.json").write_text(json.dumps(res.as_dict(), indent=2) + "\n")
    return 0 if res.passed else 1


if __name__ == "__main__":
    sys.exit(main())
