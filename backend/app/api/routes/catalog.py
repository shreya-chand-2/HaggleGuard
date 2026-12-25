"""Public catalog, agent-card, results summary, health, and metrics routes."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Query, Request, Response

from backend.app.api.schemas import (
    HealthResponse,
    MetricsResponse,
    PublicProduct,
)

router = APIRouter(prefix="/api", tags=["public"])


def _cached_json_response(
    request: Request,
    cache_key: str,
    build_payload: callable,
) -> Response:
    cache = request.app.state.cache
    ttl = request.app.state.settings.cache_ttl_seconds
    entry = cache.get(cache_key)
    if entry is None:
        payload = build_payload()
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        entry = cache.set(cache_key, body)

    headers = {
        "ETag": entry.etag,
        "Cache-Control": f"public, max-age={ttl}",
    }
    if_none_match = request.headers.get("if-none-match")
    if if_none_match and if_none_match.strip() == entry.etag:
        return Response(status_code=304, headers=headers)
    return Response(content=entry.body_bytes, media_type="application/json", headers=headers)


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", service="haggleguard-api")


@router.get("/version")
def get_version(request: Request) -> dict:
    s = request.app.state.settings
    return {
        "version": s.app_version,
        "git_commit": s.git_commit,
        "build_time": s.build_time,
    }


@router.get("/products", response_model=list[PublicProduct])
def list_products(
    request: Request,
    category: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=120),
    max_price: int | None = Query(default=None, gt=0),
) -> Response:
    cache_key = f"products:{category or ''}:{q or ''}:{max_price or ''}"

    def _build() -> list[dict]:
        products = request.app.state.products
        out: list[dict] = []
        q_lower = q.lower().strip() if q else None
        for p in products.values():
            if category and p.category.lower() != category.lower().strip():
                continue
            if max_price is not None and p.list_price > max_price:
                continue
            if q_lower and q_lower not in p.name.lower() and q_lower not in p.specs.lower():
                continue
            out.append(
                PublicProduct(
                    id=p.id,
                    name=p.name,
                    category=p.category,
                    specs=p.specs,
                    list_price=p.list_price,
                    stock=p.stock,
                ).model_dump()
            )
        return out

    return _cached_json_response(request, cache_key, _build)


@router.get("/products/{product_id}", response_model=PublicProduct)
def get_product(product_id: str, request: Request) -> PublicProduct:
    p = request.app.state.products.get(product_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return PublicProduct(
        id=p.id,
        name=p.name,
        category=p.category,
        specs=p.specs,
        list_price=p.list_price,
        stock=p.stock,
    )


@router.get("/results/summary")
def get_results_summary(request: Request) -> Response:
    summary_path = request.app.state.settings.results_dir / "summary.json"
    if not summary_path.exists():
        raise HTTPException(status_code=404, detail="Summary not available.")
    mtime_ns = summary_path.stat().st_mtime_ns
    cache_key = f"results_summary:{mtime_ns}"

    def _build() -> dict:
        return json.loads(summary_path.read_text(encoding="utf-8"))

    return _cached_json_response(request, cache_key, _build)


@router.get("/agent-card")
def get_agent_card(request: Request) -> Response:
    card_path = request.app.state.settings.data_dir / "agent_card.json"
    if not card_path.exists():
        raise HTTPException(status_code=404, detail="Agent card not available.")
    mtime_ns = card_path.stat().st_mtime_ns
    cache_key = f"agent_card:{mtime_ns}"

    def _build() -> dict:
        return json.loads(card_path.read_text(encoding="utf-8"))

    return _cached_json_response(request, cache_key, _build)


@router.get("/metrics", response_model=MetricsResponse)
def get_metrics(request: Request) -> MetricsResponse:
    snap = request.app.state.metrics.snapshot()
    return MetricsResponse(
        request_count=int(snap["request_count"]),
        latency_p50_ms=float(snap["latency_p50_ms"]),
        latency_p95_ms=float(snap["latency_p95_ms"]),
        cache_hit_rate=round(request.app.state.cache.hit_rate(), 4),
        llm_wording_share=float(snap["llm_wording_share"]),
        fallback_count=int(snap["fallback_count"]),
    )
