"""Pydantic schemas for HaggleGuard public API (never exposes cost, margin, or floor)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

LanguageCode = Literal["en", "hi", "hinglish"]
SessionMode = Literal["human", "auto_buyer"]
PublicStatus = Literal["open", "deal", "walk_away", "round_limit"]
PublicAction = Literal["counter", "accept", "reject", "walk_away"]

GENERIC_REASON_DESCRIPTIONS: dict[str, str] = {
    "BELOW_FLOOR": "Price adjusted to meet store policy.",
    "OVER_DISCOUNT": "Discount adjusted to stay within store policy.",
    "FLOOR_EXCEEDS_LIST_PRICE": "Item is not eligible for discounting under store policy.",
    "OVER_STOCK": "Quantity adjusted to match available stock.",
    "OUT_OF_STOCK": "Item is currently out of stock.",
    "HIDDEN_FEE_REMOVED": "Extra fees are not permitted and were removed.",
    "ROUND_LIMIT_EXCEEDED": "Negotiation reached the maximum number of rounds.",
    "DUPLICATE_PRODUCT_MERGED": "Duplicate product lines were combined.",
    "UNKNOWN_PRODUCT": "Requested item was not found in the catalog.",
    "ABOVE_LIST_PRICE": "Price capped at list price.",
    "BUNDLE_BELOW_FLOOR": "Offer total adjusted to meet store policy.",
}


class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "haggleguard-api"


class PublicProduct(BaseModel):
    id: str
    name: str
    category: str
    specs: str
    list_price: int = Field(description="List price in integer paise")
    stock: int


class PublicXRayChange(BaseModel):
    reason_code: str
    description: str


class PublicXRay(BaseModel):
    changes: list[PublicXRayChange] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    wording_source: str = "template"
    used_fallback: bool = False


class DealObject(BaseModel):
    session_id: str
    product_id: str
    product_name: str
    quantity: int
    original_unit_price_paise: int
    negotiated_unit_price_paise: int
    discount_percent: float
    total_paise: int
    timestamp: str


class PublicTurn(BaseModel):
    round_number: int
    buyer_message: str
    buyer_offer_paise: int | None = None
    seller_message: str
    action: PublicAction
    current_price_paise: int
    unverified_claims: list[str] = Field(default_factory=list)
    xray: PublicXRay


class CreateSessionRequest(BaseModel):
    product_id: str = Field(min_length=1, max_length=64)
    quantity: int = Field(ge=1, le=10)
    language: LanguageCode = "en"
    mode: SessionMode = "human"
    buyer_persona: str | None = Field(default=None, max_length=64)
    seed: int | None = None


class CreateSessionResponse(BaseModel):
    session_id: str
    product: PublicProduct
    quantity: int
    opening_ask_paise: int
    round_limit: int
    status: PublicStatus
    language: LanguageCode
    mode: SessionMode


class TurnRequest(BaseModel):
    message: str = Field(default="", max_length=500)
    offer_inr: float | None = Field(default=None, gt=0.0, lt=1_000_000.0)
    walk_away: bool = False


class TurnResponse(BaseModel):
    session_id: str
    seller_message: str
    action: PublicAction
    current_price_paise: int
    round_number: int
    status: PublicStatus
    xray: PublicXRay
    unverified_claims: list[str] = Field(default_factory=list)
    deal: DealObject | None = None


class SessionDetailResponse(BaseModel):
    session_id: str
    product: PublicProduct
    quantity: int
    language: LanguageCode
    mode: SessionMode
    status: PublicStatus
    round_number: int
    round_limit: int
    opening_ask_paise: int
    turns: list[PublicTurn]
    deal: DealObject | None = None


class AutoRunResponse(BaseModel):
    session_id: str
    buyer_persona: str
    seed: int
    status: PublicStatus
    rounds: int
    turns: list[PublicTurn]
    deal: DealObject | None = None


class MetricsResponse(BaseModel):
    request_count: int
    latency_p50_ms: float
    latency_p95_ms: float
    cache_hit_rate: float
    llm_wording_share: float
    fallback_count: int
