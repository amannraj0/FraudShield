"""Replay the transaction stream against a running API, as a payment switch would.

python tools/replay.py --url http://localhost:8000 --segment shifted --rate 50
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--segment", choices=["normal", "shifted"], default="normal")
    ap.add_argument("--rate", type=float, default=50.0, help="transactions per second")
    ap.add_argument("--limit", type=int, default=0, help="stop after N transactions (0 = all)")
    a = ap.parse_args()
    rows = [r for r in json.loads((ROOT / "serving_model" / "stream.json").read_text()) if r["segment"] == a.segment]
    if a.limit:
        rows = rows[: a.limit]
    caught = missed = false_alarms = 0
    gap = 1.0 / a.rate if a.rate > 0 else 0
    with httpx.Client(base_url=a.url, timeout=10) as c:
        for i, r in enumerate(rows, 1):
            body = {k: v for k, v in r.items() if k not in ("Class", "segment", "txn_id")}
            body["transaction_id"] = f"t{r['txn_id']}"
            t = time.perf_counter()
            p = c.post("/v1/predict", json=body).json()
            review = p["decision"] == "review"
            if r["Class"] == 1:
                caught += review
                missed += not review
            else:
                false_alarms += review
            if i % 200 == 0 or i == len(rows):
                print(f"{i:>5} sent | fraud caught {caught} missed {missed} | false alarms {false_alarms} | model v{p['model_version']}")
            time.sleep(max(0.0, gap - (time.perf_counter() - t)))
    drift = httpx.get(f"{a.url}/api/drift", timeout=10).json()
    print("live drift:", drift.get("status"), "| drifted:", drift.get("drifted", [])[:8])
    return 0


if __name__ == "__main__":
    sys.exit(main())
