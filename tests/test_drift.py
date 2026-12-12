import numpy as np

from fraudshield.drift import build_reference, psi_report
from tests.conftest import make_frame


def test_no_drift_on_same_distribution():
    ref = make_frame(6000, seed=1)
    cur = make_frame(3000, seed=2)
    r = psi_report(build_reference(ref, np.zeros(len(ref))), cur)
    assert r["status"] == "ok" and r["drift_share"] == 0


def test_drift_detected_after_shift():
    ref = make_frame(6000, seed=1)
    cur = make_frame(3000, seed=2, shift=1.5)
    r = psi_report(build_reference(ref, np.zeros(len(ref))), cur)
    assert "V1" in r["drifted"] and "Amount" in r["drifted"]
