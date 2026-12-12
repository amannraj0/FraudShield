"""FastAPI scoring service.

Routing modes (FRAUDSHIELD_ROUTING):
  single : production answers every request
  shadow : production answers; a second model also scores each request in the
           same call and disagreements are counted, but its answer is never used
  canary : FRAUDSHIELD_CANARY_SHARE of traffic (stable hash of transaction id)
           is answered by the candidate model, the rest by production
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .. import __version__
from ..config import BUNDLE_DIR, REPORTS_DIR, ROOT
from ..drift import psi_report
from .bundle import ModelBundle
from .monitor import Monitor
from .schemas import BatchRequest, BatchResponse, Prediction, Transaction

WEB_DIST = Path(os.environ.get("FRAUDSHIELD_WEB_DIST", ROOT / "web" / "dist"))
SHADOW_ORDER = ("candidate", "challenger", "previous")


def _load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _bucket(txn_id: str | None, share: float) -> bool:
    if not txn_id or share <= 0:
        return False
    h = int.from_bytes(hashlib.sha256(txn_id.encode()).digest()[:4], "big") / 2**32
    return h < share


def create_app(bundle_dir: Path | None = None, routing: dict | None = None) -> FastAPI:
    bundle_dir = Path(bundle_dir or os.environ.get("FRAUDSHIELD_BUNDLE_DIR", BUNDLE_DIR))
    routing = routing or {"mode": os.environ.get("FRAUDSHIELD_ROUTING", "shadow"), "canary_share": float(os.environ.get("FRAUDSHIELD_CANARY_SHARE", "0.1"))}
    state: dict = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        models = {}
        for alias in ("production", *SHADOW_ORDER):
            p = bundle_dir / alias
            if (p / "model.txt").exists():
                models[alias] = ModelBundle.load(p)
        state["models"] = models
        state["monitor"] = Monitor(_load_json(bundle_dir / "reference.json", None))
        for a, m in models.items():
            state["monitor"].model_info.labels(a, str(m.version)).set(1)
        state["summary"] = _load_json(bundle_dir / "summary.json", {})
        bench = _load_json(bundle_dir / "benchmark.json", None)
        if bench:
            state["summary"]["benchmark"] = bench
        stream = _load_json(bundle_dir / "stream.json", [])
        state["stream"] = {s: [r for r in stream if r["segment"] == s] for s in ("normal", "shifted")}
        state["shadow"] = next((models[a] for a in SHADOW_ORDER if a in models), None)
        state["candidate"] = models.get("candidate")
        state["ready"] = "production" in models
        # Warm up: the first LightGBM call is slower than the rest.
        if state["ready"]:
            warm = {"Time": 0.0, "Amount": 1.0, **{f"V{i}": 0.0 for i in range(1, 29)}}
            for m in models.values():
                m.score([warm])
                m.explain(warm)
        yield

    app = FastAPI(title="FraudShield", version=__version__, lifespan=lifespan, description="Real-time card-fraud scoring with a full MLOps loop. See /docs for the schema.")
    app.add_middleware(GZipMiddleware, minimum_size=1024)

    class Timing:
        """Pure ASGI middleware (cheaper than BaseHTTPMiddleware): latency histogram + nosniff."""

        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            if scope["type"] != "http":
                return await self.app(scope, receive, send)
            t = time.perf_counter()

            async def send_wrapper(message):
                if message["type"] == "http.response.start":
                    message.setdefault("headers", []).append((b"x-content-type-options", b"nosniff"))
                await send(message)

            await self.app(scope, receive, send_wrapper)
            route = scope.get("route")
            if route is not None and "monitor" in state:
                state["monitor"].http_latency.labels(route.path).observe(time.perf_counter() - t)

    app.add_middleware(Timing)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        if "monitor" in state:
            state["monitor"].invalid.inc()
        errs = [{"field": ".".join(str(p) for p in e["loc"][1:]), "problem": e["msg"]} for e in exc.errors()][:20]
        return JSONResponse({"error": "invalid transaction", "details": errs}, status_code=422)

    def _models() -> dict[str, ModelBundle]:
        if not state.get("ready"):
            raise HTTPException(503, "no production model loaded")
        return state["models"]

    def _score_one(rec: dict, txn_id: str | None, explain: bool) -> Prediction:
        models = _models()
        prod = models["production"]
        mode = routing["mode"]
        serving = prod
        served_by = "production"
        if mode == "canary" and state["candidate"] is not None and _bucket(txn_id, routing["canary_share"]):
            serving, served_by = state["candidate"], "candidate"
        t = time.perf_counter()
        p = float(serving.score([rec])[0])
        latency = time.perf_counter() - t
        decision = "review" if p >= serving.threshold else "approve"
        shadow = None
        if mode == "shadow" and state["shadow"] is not None:
            sm = state["shadow"]
            sp = float(sm.score([rec])[0])
            sd = "review" if sp >= sm.threshold else "approve"
            shadow = {"model_version": sm.version, "alias": sm.alias, "fraud_probability": round(sp, 6), "decision": sd, "agrees": sd == decision}
            if sd != decision:
                state["monitor"].shadow_disagree.inc()
        reasons = serving.explain(rec) if explain else []
        state["monitor"].observe(rec, p, decision, served_by, serving.version, latency)
        return Prediction(
            transaction_id=txn_id,
            fraud_probability=round(p, 6),
            decision=decision,
            threshold=round(serving.threshold, 6),
            model_version=serving.version,
            served_by=served_by,
            shadow=shadow,
            reasons=reasons,
            latency_ms=round(latency * 1000, 4),
        )

    # ------------------------------------------------------------- health
    @app.get("/healthz", tags=["ops"])
    def healthz():
        return {"status": "ok"}

    @app.get("/readyz", tags=["ops"])
    def readyz():
        if not state.get("ready"):
            return JSONResponse({"status": "not ready", "reason": "no production model"}, status_code=503)
        return {"status": "ready", "models": {a: m.version for a, m in state["models"].items()}, "routing": routing["mode"]}

    @app.get("/metrics", tags=["ops"])
    def metrics():
        state["monitor"].drift()
        return Response(generate_latest(state["monitor"].registry), media_type=CONTENT_TYPE_LATEST)

    # ------------------------------------------------------------- scoring
    @app.post("/v1/predict", response_model=Prediction, tags=["scoring"])
    async def predict(txn: Transaction, explain: bool = Query(False)):  # type: ignore[valid-type]
        rec = txn.model_dump()
        return _score_one(rec, rec.pop("transaction_id"), explain)

    @app.post("/v1/predict/batch", response_model=BatchResponse, tags=["scoring"])
    async def predict_batch(req: BatchRequest):
        t = time.perf_counter()
        preds = []
        for txn in req.transactions:
            rec = txn.model_dump()
            preds.append(_score_one(rec, rec.pop("transaction_id"), req.explain))
        return BatchResponse(predictions=preds, latency_ms=round((time.perf_counter() - t) * 1000, 3))

    # ------------------------------------------------------------- dashboard API
    @app.get("/api/stats", tags=["dashboard"])
    def stats():
        mon = state["monitor"]
        return {
            "uptime_s": round(time.time() - mon.started, 1),
            "latency_ms": mon.latency_summary(),
            "decisions": mon.decisions,
            "served_by": mon.by_model,
            "routing": routing,
            "models": {a: {"version": m.version, "threshold": m.threshold} for a, m in state.get("models", {}).items()},
            "shadow_disagreements": int(mon.shadow_disagree._value.get()),
        }

    @app.get("/api/models", tags=["dashboard"])
    def models_info():
        return state.get("summary", {})

    @app.get("/api/stream", tags=["dashboard"])
    def stream(segment: str = Query("normal", pattern="^(normal|shifted)$"), offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500)):
        rows = state["stream"].get(segment, [])
        if not rows:
            return {"segment": segment, "total": 0, "transactions": []}
        off = offset % len(rows)
        chunk = (rows[off:] + rows[:off])[:limit]
        return {"segment": segment, "total": len(rows), "offset": off, "transactions": chunk}

    @app.get("/api/drift", tags=["dashboard"])
    def drift_live():
        return state["monitor"].drift()

    @app.get("/api/drift/simulate", tags=["dashboard"])
    def drift_simulate(segment: str = Query("shifted", pattern="^(normal|shifted)$"), rows: int = Query(2000, ge=100, le=2000)):
        """Stateless: PSI of a replayed segment against training, as the live monitor would see it."""
        import pandas as pd

        ref = state["monitor"].reference
        data = state["stream"].get(segment, [])[:rows]
        if ref is None or not data:
            raise HTTPException(404, "no reference or stream data")
        df = pd.DataFrame(data)
        scores = state["models"]["production"].score(data) if state.get("ready") else None
        rep = psi_report(ref, df, scores)
        rep.update({"segment": segment, "rows": len(df)})
        return rep

    @app.get("/api/drift/report/{name}", tags=["dashboard"], include_in_schema=False)
    def drift_report(name: str):
        allowed = {p.name: p for p in (REPORTS_DIR / "drift").glob("*.html")}
        if name not in allowed:
            raise HTTPException(404, "report not found")
        return FileResponse(allowed[name], media_type="text/html")

    # ------------------------------------------------------------- website
    if (WEB_DIST / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            safe = {p.relative_to(WEB_DIST).as_posix(): p for p in WEB_DIST.iterdir() if p.is_file()}
            if path in safe:
                return FileResponse(safe[path])
            return FileResponse(WEB_DIST / "index.html")

    return app


app = create_app()
