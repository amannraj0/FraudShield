"""API tests against the committed production bundle (serving_model/)."""

import pytest
from fastapi.testclient import TestClient

from fraudshield.config import BUNDLE_DIR
from fraudshield.serving.app import create_app

pytestmark = pytest.mark.skipif(not (BUNDLE_DIR / "production" / "model.txt").exists(), reason="no exported bundle")

TXN = {"transaction_id": "t-1", "Time": 40_000.0, "Amount": 120.5, **{f"V{i}": 0.1 for i in range(1, 29)}}


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(routing={"mode": "shadow", "canary_share": 0.0})) as c:
        yield c


def test_health(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    r = client.get("/readyz").json()
    assert r["status"] == "ready" and "production" in r["models"]


def test_predict_with_reasons(client):
    r = client.post("/v1/predict?explain=true", json=TXN)
    assert r.status_code == 200
    j = r.json()
    assert 0 <= j["fraud_probability"] <= 1 and j["decision"] in ("approve", "review")
    assert j["served_by"] == "production" and len(j["reasons"]) == 5
    assert j["shadow"] is None or "agrees" in j["shadow"]


@pytest.mark.parametrize(
    "bad",
    [
        {k: v for k, v in TXN.items() if k != "V7"},  # missing feature
        {**TXN, "Amount": -5},  # negative amount
        {**TXN, "V3": "abc"},  # wrong type
        {**TXN, "merchant": "x"},  # unknown field
        {**TXN, "V1": 1e9},  # out of range
    ],
)
def test_validation_rejects_bad_input(client, bad):
    r = client.post("/v1/predict", json=bad)
    assert r.status_code == 422 and r.json()["error"] == "invalid transaction"


def test_batch_and_metrics(client):
    r = client.post("/v1/predict/batch", json={"transactions": [TXN, {**TXN, "transaction_id": "t-2"}]})
    assert r.status_code == 200 and len(r.json()["predictions"]) == 2
    m = client.get("/metrics").text
    assert "fraudshield_predictions_total" in m and "fraudshield_prediction_latency_seconds_bucket" in m


def test_known_fraud_is_flagged(client):
    rows = client.get("/api/stream", params={"segment": "normal", "limit": 500}).json()["transactions"]
    frauds = [r for r in rows if r["Class"] == 1][:20]
    flagged = 0
    for f in frauds:
        body = {k: v for k, v in f.items() if k not in ("Class", "segment", "txn_id")}
        flagged += client.post("/v1/predict", json=body).json()["decision"] == "review"
    assert frauds and flagged / len(frauds) >= 0.6


def test_drift_simulation_separates_normal_and_shifted(client):
    n = client.get("/api/drift/simulate", params={"segment": "normal"}).json()
    s = client.get("/api/drift/simulate", params={"segment": "shifted"}).json()
    assert s["drift_share"] > n["drift_share"]
    assert "Amount" in s["drifted"] + s["warning"]


def test_canary_routing_is_sticky():
    with TestClient(create_app(routing={"mode": "canary", "canary_share": 0.5})) as c:
        if "candidate" not in c.get("/readyz").json()["models"]:
            pytest.skip("no candidate bundle exported")
        a = c.post("/v1/predict", json=TXN).json()["served_by"]
        assert all(c.post("/v1/predict", json=TXN).json()["served_by"] == a for _ in range(5))
