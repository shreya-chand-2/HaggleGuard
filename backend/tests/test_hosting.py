"""Hosting-readiness tests: TRUST_PROXY rate limiting, spoofed admin header, fresh DB, /api/version."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.api.main import create_app
from backend.app.api.settings import APISettings

ROOT = Path(__file__).resolve().parents[2]


def _settings(tmp_path: Path, *, trust_proxy: bool = False, admin_mode: bool = False, rpm: int = 2) -> APISettings:
    return APISettings(
        data_dir=ROOT / "data",
        results_dir=ROOT / "results",
        sessions_db_path=tmp_path / "nested" / "fresh.db",
        cors_origins=("http://localhost:5173",),
        rate_limit_rpm=rpm,
        llm_turn_rate_limit_rpm=rpm,
        session_ttl_seconds=3600,
        cache_ttl_seconds=60,
        llm_enabled=False,
        llm_provider="mock",
        wording_mode="template",
        admin_mode=admin_mode,
        parse_text_offers=False,
        trust_proxy=trust_proxy,
        app_version="1.0.0",
        git_commit="abc1234",
        build_time="2026-12-25T00:00:00Z",
    )


def test_spoofed_forwarded_header_does_not_unlock_admin(tmp_path: Path):
    app = create_app(_settings(tmp_path, trust_proxy=True, admin_mode=True, rpm=100))
    # Simulate non-localhost peer via TestClient client tuple
    with TestClient(app, client=("203.0.113.10", 50000)) as client:
        r = client.get("/api/admin/products", headers={"X-Forwarded-For": "127.0.0.1"})
        assert r.status_code == 404


def test_trust_proxy_true_separates_rate_limit_buckets(tmp_path: Path):
    app = create_app(_settings(tmp_path, trust_proxy=True, rpm=1))
    with TestClient(app) as client:
        r1 = client.get("/api/products", headers={"X-Forwarded-For": "198.51.100.1, 10.0.0.1"})
        r2 = client.get("/api/products", headers={"X-Forwarded-For": "198.51.100.2, 10.0.0.1"})
        r3 = client.get("/api/products", headers={"X-Forwarded-For": "198.51.100.1, 10.0.0.1"})
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429


def test_trust_proxy_false_shares_rate_limit_bucket(tmp_path: Path):
    app = create_app(_settings(tmp_path, trust_proxy=False, rpm=1))
    with TestClient(app) as client:
        r1 = client.get("/api/products", headers={"X-Forwarded-For": "198.51.100.1"})
        r2 = client.get("/api/products", headers={"X-Forwarded-For": "198.51.100.2"})
        assert r1.status_code == 200
        assert r2.status_code == 429


def test_startup_creates_missing_db_and_version_endpoint(tmp_path: Path):
    cfg = _settings(tmp_path, rpm=100)
    assert not cfg.sessions_db_path.exists()
    app = create_app(cfg)
    assert cfg.sessions_db_path.exists()
    with TestClient(app) as client:
        r = client.get("/api/version")
        assert r.status_code == 200
        data = r.json()
        assert data == {"version": "1.0.0", "git_commit": "abc1234", "build_time": "2026-12-25T00:00:00Z"}
