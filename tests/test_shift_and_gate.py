import numpy as np

from fraudshield.data import FRAUD_SIGNALS, simulate_shift
from fraudshield.gate import run_gate
from fraudshield.train import train_lgbm
from tests.conftest import make_frame


def test_shift_is_deterministic_and_moves_fraud_towards_legit():
    ref = make_frame(6000, seed=1)
    df = make_frame(3000, seed=2)
    a, b = simulate_shift(df, ref), simulate_shift(df, ref)
    assert a.equals(b)
    fraud = df["Class"] == 1
    c = FRAUD_SIGNALS[0]
    assert abs(a.loc[fraud, c].mean()) < abs(df.loc[fraud, c].mean())
    assert simulate_shift(df, ref, intensity=0).equals(df)


def test_gate_accepts_better_and_rejects_worse():
    train, valid, window = make_frame(6000, seed=1), make_frame(2000, seed=2), make_frame(3000, seed=3)
    good = train_lgbm(train, valid, rounds=200)
    weak_train = train.copy()
    weak_train["Class"] = np.random.default_rng(0).permutation(weak_train["Class"].to_numpy())  # learns noise
    weak = train_lgbm(weak_train, valid, rounds=50)
    up = run_gate(good.booster, good.threshold, window, weak.booster, weak.threshold)
    down = run_gate(weak.booster, weak.threshold, window, good.booster, good.threshold)
    assert up.passed and not down.passed
    assert any("does not beat" in r for r in down.reasons)
