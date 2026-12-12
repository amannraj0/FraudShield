"""Measure end-to-end latency of /v1/predict under concurrent load.

    python tools/loadtest.py --url http://localhost:8000 --requests 5000 --concurrency 32
Exits non-zero if p99 exceeds --budget-ms (used in CI).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


async def run(url: str, n: int, conc: int, payloads: list[dict]) -> tuple[list[float], int, float]:
    lat: list[float] = []
    errors = 0
    sem = asyncio.Semaphore(conc)
    limits = httpx.Limits(max_connections=conc, max_keepalive_connections=conc)
    async with httpx.AsyncClient(base_url=url, timeout=10, limits=limits) as c:

        async def one(i: int):
            nonlocal errors
            async with sem:
                t = time.perf_counter()
                r = await c.post("/v1/predict", json=payloads[i % len(payloads)])
                lat.append((time.perf_counter() - t) * 1000)
                errors += r.status_code != 200

        for i in range(min(50, n)):  # warm-up
            await one(i)
        lat.clear()
        t0 = time.perf_counter()
        await asyncio.gather(*(one(i) for i in range(n)))
        return lat, errors, time.perf_counter() - t0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--requests", type=int, default=3000)
    ap.add_argument("--concurrency", type=int, default=16)
    ap.add_argument("--budget-ms", type=float, default=0, help="fail if p99 exceeds this")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    rows = json.loads((ROOT / "serving_model" / "stream.json").read_text())
    payloads = [{k: v for k, v in r.items() if k not in ("Class", "segment", "txn_id")} | {"transaction_id": f"t{r['txn_id']}"} for r in rows]
    lat, errors, wall = asyncio.run(run(a.url, a.requests, a.concurrency, payloads))
    p50, p95, p99 = np.percentile(lat, [50, 95, 99])
    res = {
        "requests": a.requests,
        "concurrency": a.concurrency,
        "errors": errors,
        "throughput_rps": round(a.requests / wall, 1),
        "p50_ms": round(float(p50), 2),
        "p95_ms": round(float(p95), 2),
        "p99_ms": round(float(p99), 2),
    }
    try:
        res["model_p99_ms"] = httpx.get(f"{a.url}/api/stats", timeout=10).json()["latency_ms"]["p99"]
    except Exception:  # noqa: BLE001 - stats are optional
        pass
    print(json.dumps(res, indent=2))
    if a.out:
        a.out.write_text(json.dumps(res, indent=2) + "\n")
    if errors or (a.budget_ms and p99 > a.budget_ms):
        print(f"FAIL: errors={errors}, p99={p99:.2f} ms, budget={a.budget_ms} ms")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
