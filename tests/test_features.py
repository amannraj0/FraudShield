import numpy as np

from fraudshield.features import FEATURES, RAW_COLS, transform_frame, transform_records


def test_online_offline_parity(frame):
    """Training (pandas) and serving (dict) feature code must agree exactly."""
    batch = transform_frame(frame)
    online = transform_records(frame[RAW_COLS].to_dict("records"))
    assert batch.shape == (len(frame), len(FEATURES))
    np.testing.assert_allclose(batch, online, rtol=0, atol=1e-12)


def test_time_of_day_is_cyclic():
    a = transform_records([{"Time": 0.0, "Amount": 1.0, **{f"V{i}": 0.0 for i in range(1, 29)}}])
    b = transform_records([{"Time": 86_400.0, "Amount": 1.0, **{f"V{i}": 0.0 for i in range(1, 29)}}])
    np.testing.assert_allclose(a, b, atol=1e-9)
