import numpy as np

from fraudshield.metrics import best_threshold, evaluate


def test_threshold_respects_alert_cap():
    rng = np.random.default_rng(1)
    y = (rng.random(20_000) < 0.01).astype(int)
    p = np.clip(rng.normal(0.02, 0.01, len(y)) + y * 0.3, 0, 1)
    amount = np.full(len(y), 500.0)  # expensive frauds would tempt a very low threshold
    t = best_threshold(y, p, amount, max_alert_rate=0.01)
    assert (p >= t).mean() <= 0.0105


def test_evaluate_perfect_model():
    y = np.array([0, 0, 0, 1, 1])
    ev = evaluate(y, y.astype(float), np.ones(5) * 10, 0.5)
    assert ev.pr_auc == 1.0 and ev.recall == 1.0 and ev.precision == 1.0
    assert ev.fraud_amount_caught == ev.fraud_amount
