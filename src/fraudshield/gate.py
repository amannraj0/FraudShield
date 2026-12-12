"""The quality gate: a challenger replaces production only if it is measurably better.

Both models are scored on the SAME, most recent labelled window, which neither
was trained on. The challenger must:
  1. beat production's PR-AUC by more than GATE_MIN_DELTA,
  2. not lose more than GATE_MAX_RECALL_DROP recall at its operating threshold,
  3. keep p99 single-prediction latency under LATENCY_BUDGET_MS.
With no production model yet, it must clear an absolute PR-AUC floor.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass

import lightgbm as lgb
import numpy as np
import pandas as pd

from .config import GATE_MAX_RECALL_DROP, GATE_MIN_DELTA, GATE_MIN_PR_AUC, LATENCY_BUDGET_MS
from .features import transform_frame
from .metrics import evaluate


@dataclass
class GateResult:
    passed: bool
    reasons: list[str]
    challenger: dict
    champion: dict | None
    window_rows: int
    window_frauds: int
    challenger_p99_ms: float

    def as_dict(self) -> dict:
        return asdict(self)


def p99_latency_ms(booster: lgb.Booster, df: pd.DataFrame, n: int = 500) -> float:
    x = transform_frame(df.iloc[:1])
    times = []
    for _ in range(n):
        t = time.perf_counter()
        booster.predict(x)
        times.append((time.perf_counter() - t) * 1000)
    return float(np.percentile(times, 99))


def run_gate(
    challenger: lgb.Booster, challenger_thr: float, window: pd.DataFrame, champion: lgb.Booster | None = None, champion_thr: float | None = None, min_delta: float = GATE_MIN_DELTA
) -> GateResult:
    y, amount = window["Class"].to_numpy(), window["Amount"].to_numpy()
    x = transform_frame(window)
    ch = evaluate(y, challenger.predict(x), amount, challenger_thr).as_dict()
    p99 = p99_latency_ms(challenger, window)
    reasons: list[str] = []
    passed = True
    champ = None
    if champion is None:
        if ch["pr_auc"] < GATE_MIN_PR_AUC:
            passed = False
            reasons.append(f"PR-AUC {ch['pr_auc']:.3f} is below the floor {GATE_MIN_PR_AUC:.2f}")
        else:
            reasons.append(f"first model: PR-AUC {ch['pr_auc']:.3f} clears the floor {GATE_MIN_PR_AUC:.2f}")
    else:
        champ = evaluate(y, champion.predict(x), amount, champion_thr if champion_thr is not None else 0.5).as_dict()
        delta = ch["pr_auc"] - champ["pr_auc"]
        if delta <= min_delta if min_delta >= 0 else delta < min_delta:
            passed = False
            reasons.append(f"PR-AUC {ch['pr_auc']:.3f} does not beat production {champ['pr_auc']:.3f}")
        else:
            verb = "beats" if delta > 0.0005 else "matches"
            reasons.append(f"PR-AUC {ch['pr_auc']:.3f} {verb} production {champ['pr_auc']:.3f} ({delta:+.3f})")
        if ch["recall"] < champ["recall"] - GATE_MAX_RECALL_DROP:
            passed = False
            reasons.append(f"recall {ch['recall']:.2f} drops more than {GATE_MAX_RECALL_DROP:.2f} below production {champ['recall']:.2f}")
        else:
            reasons.append(f"recall {ch['recall']:.2f} vs production {champ['recall']:.2f}")
    if p99 > LATENCY_BUDGET_MS:
        passed = False
        reasons.append(f"p99 latency {p99:.2f} ms exceeds {LATENCY_BUDGET_MS} ms")
    else:
        reasons.append(f"p99 latency {p99:.3f} ms is within {LATENCY_BUDGET_MS} ms")
    return GateResult(passed, reasons, ch, champ, int(len(window)), int(y.sum()), p99)
