"""Environment-driven settings for the HaggleGuard FastAPI backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _parse_bool(val: str | None, default: bool) -> bool:
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class APISettings:
    data_dir: Path
    results_dir: Path
    sessions_db_path: Path
    cors_origins: tuple[str, ...]
    rate_limit_rpm: int
    llm_turn_rate_limit_rpm: int
    session_ttl_seconds: int
    cache_ttl_seconds: int
    llm_enabled: bool
    llm_provider: str
    wording_mode: str  # "template" | "llm"
    admin_mode: bool
    parse_text_offers: bool
    invoice_ttl_seconds: int = 86400
    invoice_tax_percent: float = 0.0
    trust_proxy: bool = False
    app_version: str = "1.0.0"
    git_commit: str = "dev"
    build_time: str = "unknown"


def load_settings() -> APISettings:
    load_dotenv(override=False)

    raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())

    raw_db = os.getenv("SESSIONS_DB_PATH", "data/haggleguard_sessions.db").strip()
    wording_mode = os.getenv("WORDING_MODE", "template").strip().lower()
    if wording_mode not in {"template", "llm"}:
        wording_mode = "template"

    llm_enabled = _parse_bool(os.getenv("LLM_ENABLED"), False)
    llm_provider = os.getenv("LLM_PROVIDER", "mock").strip().lower()
    if not llm_enabled:
        llm_provider = "mock"
        wording_mode = "template"

    raw_commit = (os.getenv("GIT_COMMIT") or os.getenv("RENDER_GIT_COMMIT") or "dev").strip()
    short_commit = raw_commit[:7] if raw_commit and raw_commit != "dev" else "dev"

    return APISettings(
        data_dir=Path(os.getenv("DATA_DIR", "data")),
        results_dir=Path(os.getenv("RESULTS_DIR", "results")),
        sessions_db_path=Path(raw_db),
        cors_origins=origins,
        rate_limit_rpm=max(1, int(os.getenv("RATE_LIMIT_RPM", "30"))),
        llm_turn_rate_limit_rpm=max(1, int(os.getenv("LLM_TURN_RATE_LIMIT_RPM", "15"))),
        session_ttl_seconds=max(60, int(os.getenv("SESSION_TTL_SECONDS", "3600"))),
        cache_ttl_seconds=max(1, int(os.getenv("CACHE_TTL_SECONDS", "60"))),
        llm_enabled=llm_enabled,
        llm_provider=llm_provider,
        wording_mode=wording_mode,
        admin_mode=_parse_bool(os.getenv("ADMIN_MODE"), False),
        parse_text_offers=_parse_bool(os.getenv("PARSE_TEXT_OFFERS"), False),
        invoice_ttl_seconds=max(60, int(os.getenv("INVOICE_TTL_SECONDS", "86400"))),
        invoice_tax_percent=max(0.0, float(os.getenv("INVOICE_TAX_PERCENT", "0"))),
        trust_proxy=_parse_bool(os.getenv("TRUST_PROXY"), False),
        app_version=os.getenv("APP_VERSION", "1.0.0").strip() or "1.0.0",
        git_commit=short_commit,
        build_time=os.getenv("BUILD_TIME", "unknown").strip() or "unknown",
    )
