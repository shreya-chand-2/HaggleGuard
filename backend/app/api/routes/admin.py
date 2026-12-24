"""Localhost-only admin routes, disabled by default (404 unless ADMIN_MODE=true)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from backend.app.core.guardrail import compute_floor_paise

router = APIRouter(prefix="/api/admin", tags=["admin"])

_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def _require_admin(request: Request) -> None:
    settings = request.app.state.settings
    client_host = request.client.host if request.client else ""
    if not settings.admin_mode or client_host not in _LOCAL_HOSTS:
        raise HTTPException(status_code=404, detail="Not found.")


@router.get("/products")
def admin_products(request: Request) -> list[dict]:
    _require_admin(request)
    products = request.app.state.products
    policy = request.app.state.policy
    return [
        {
            "id": p.id,
            "name": p.name,
            "category": p.category,
            "list_price": p.list_price,
            "cost": p.cost,
            "floor_price": compute_floor_paise(p, policy),
            "stock": p.stock,
        }
        for p in products.values()
    ]


@router.get("/sessions")
def admin_sessions(request: Request) -> list[dict]:
    _require_admin(request)
    return request.app.state.store.list_sessions_summary()


@router.get("/deals")
def admin_deals(request: Request) -> list[dict]:
    _require_admin(request)
    return request.app.state.store.list_deals()
