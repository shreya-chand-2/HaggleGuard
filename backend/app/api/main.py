"""FastAPI application entrypoint for HaggleGuard.

Run locally:
    uvicorn backend.app.api.main:app --reload
"""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api.ops import MetricsTracker, RateLimiter, TTLCache
from backend.app.api.routes import admin, catalog, invoices, sessions
from backend.app.api.settings import APISettings, load_settings
from backend.app.api.store import SessionStore
from backend.app.core.negotiation import load_store_data


def create_app(settings: APISettings | None = None) -> FastAPI:
    cfg = settings or load_settings()
    app = FastAPI(title="HaggleGuard API", version="1.0.0")

    products, policy = load_store_data(cfg.data_dir)
    app.state.settings = cfg
    app.state.products = products
    app.state.policy = policy
    app.state.store = SessionStore(
        cfg.sessions_db_path,
        ttl_seconds=cfg.session_ttl_seconds,
        invoice_ttl_seconds=cfg.invoice_ttl_seconds,
    )
    app.state.cache = TTLCache(ttl_seconds=cfg.cache_ttl_seconds)
    app.state.limiter = RateLimiter()
    app.state.metrics = MetricsTracker()

    logger = logging.getLogger("haggleguard.api")
    logger.info(
        "HaggleGuard startup: provider=%s wording_mode=%s llm_enabled=%s admin_mode=%s trust_proxy=%s cors_origins=%d",
        cfg.llm_provider,
        cfg.wording_mode,
        cfg.llm_enabled,
        cfg.admin_mode,
        cfg.trust_proxy,
        len(cfg.cors_origins),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "If-None-Match"],
    )

    @app.middleware("http")
    async def rate_limit_and_metrics(request: Request, call_next):
        start = time.perf_counter()
        if cfg.trust_proxy:
            xff = request.headers.get("x-forwarded-for", "")
            first_ip = xff.split(",")[0].strip() if xff else ""
            client_ip = first_ip or (request.client.host if request.client else "unknown")
        else:
            client_ip = request.client.host if request.client else "unknown"
        path = request.url.path

        if path.startswith("/api/") and not path.startswith("/api/health"):
            is_llm_turn = (
                request.method == "POST"
                and (path.endswith("/turn") or path.endswith("/auto-run"))
                and cfg.llm_enabled
                and cfg.wording_mode == "llm"
            )
            bucket = f"{client_ip}:turn" if is_llm_turn else f"{client_ip}:all"
            limit = cfg.llm_turn_rate_limit_rpm if is_llm_turn else cfg.rate_limit_rpm
            allowed, retry_after = app.state.limiter.allow(bucket, max_requests=limit, window_seconds=60)
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please retry later."},
                    headers={"Retry-After": str(retry_after)},
                )

        try:
            response = await call_next(request)
        except Exception:
            req_id = str(uuid.uuid4())
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error.", "request_id": req_id},
            )
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            app.state.metrics.record_request(elapsed_ms)

        return response

    app.include_router(catalog.router)
    app.include_router(sessions.router)
    app.include_router(invoices.router)
    app.include_router(admin.router)
    return app


app = create_app()
