"""Evaluation metrics, including the business view (money saved)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from .config import MAX_ALERT_RATE, MIN_FRAUD_LOSS, REVIEW_COST


def recall_at_fpr(y: np.ndarray, p: np.ndarray, fpr: float) -> float:
    """Recall when the threshold lets through at most `fpr` of legitimate transactions as alerts."""
    legit = np.sort(p[y == 0])[::-1]
    k = int(np.floor(fpr * len(legit)))
    thr = legit[k] if k < len(legit) else 0.0
    return float((p[y == 1] > thr).mean()) if (y == 1).any() else 0.0


def expected_cost(y: np.ndarray, p: np.ndarray, amount: np.ndarray, thr: float) -> float:
    flag = p >= thr
    missed = (y == 1) & ~flag
    return float(flag.sum() * REVIEW_COST + np.maximum(amount[missed], MIN_FRAUD_LOSS).sum())


def best_threshold(y: np.ndarray, p: np.ndarray, amount: np.ndarray, max_alert_rate: float = MAX_ALERT_RATE) -> float:
    """Threshold that minimises review cost + money lost to missed fraud,
    subject to flagging at most `max_alert_rate` of transactions."""
    floor = float(np.quantile(p, 1.0 - max_alert_rate))
    cands = np.unique(np.quantile(p, np.linspace(0.90, 0.99999, 400)))
    cands = np.concatenate([cands, np.linspace(0.02, 0.98, 49)])
    cands = cands[cands >= floor]
    if len(cands) == 0:
        return floor
    costs = [expected_cost(y, p, amount, t) for t in cands]
    return float(cands[int(np.argmin(costs))])


@dataclass
class Evaluation:
    rows: int
    frauds: int
    pr_auc: float
    roc_auc: float
    recall_at_0_1pct_fpr: float
    recall_at_1pct_fpr: float
    threshold: float
    precision: float
    recall: float
    flagged: int
    fraud_amount: float
    fraud_amount_caught: float
    review_cost: float
    net_savings: float

    def as_dict(self) -> dict:
        return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in asdict(self).items()}


def evaluate(y: np.ndarray, p: np.ndarray, amount: np.ndarray, threshold: float) -> Evaluation:
    flag = p >= threshold
    tp = int(((y == 1) & flag).sum())
    caught = float(amount[(y == 1) & flag].sum())
    review = float(flag.sum() * REVIEW_COST)
    return Evaluation(
        rows=int(len(y)),
        frauds=int(y.sum()),
        pr_auc=float(average_precision_score(y, p)) if y.any() else 0.0,
        roc_auc=float(roc_auc_score(y, p)) if 0 < y.sum() < len(y) else 0.0,
        recall_at_0_1pct_fpr=recall_at_fpr(y, p, 0.001),
        recall_at_1pct_fpr=recall_at_fpr(y, p, 0.01),
        threshold=float(threshold),
        precision=float(tp / flag.sum()) if flag.any() else 0.0,
        recall=float(tp / y.sum()) if y.any() else 0.0,
        flagged=int(flag.sum()),
        fraud_amount=float(amount[y == 1].sum()),
        fraud_amount_caught=caught,
        review_cost=review,
        net_savings=caught - review,
    )
