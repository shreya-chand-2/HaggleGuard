"""Pydantic schemas for HaggleGuard's deterministic safety layer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from backend.app.data_gen import CATEGORIES, Category, Product, StorePolicy

OfferAction = Literal["accept", "counter", "reject"]

__all__ = [
    "CATEGORIES",
    "Category",
    "CheckedLineItem",
    "GuardrailChange",
    "GuardrailResult",
    "LineItemProposal",
    "OfferAction",
    "OfferProposal",
    "Product",
    "StorePolicy",
]


class LineItemProposal(BaseModel):
    """A proposed product line item from an LLM or caller."""

    product_id: str = Field(min_length=1)
    quantity: int = Field(ge=1)
    unit_price: int = Field(ge=0, description="Proposed unit price in integer paise")


class OfferProposal(BaseModel):
    """Structured JSON proposal submitted to the deterministic guardrail."""

    action: OfferAction
    round_number: int = Field(ge=1)
    items: list[LineItemProposal] = Field(min_length=1)
    extra_fees_paise: int = Field(default=0, ge=0)
    claimed_scarcity: bool = Field(default=False)
    notes: str = Field(default="")


class CheckedLineItem(BaseModel):
    """A validated and clamped line item safe for buyer-facing output."""

    product_id: str
    name: str
    quantity: int = Field(ge=0)
    list_price: int = Field(gt=0)
    unit_price: int = Field(gt=0)
    line_total: int = Field(ge=0)
    discount_from_list_paise: int = Field(ge=0)


class GuardrailChange(BaseModel):
    """Audit record describing a single correction or rejection by the guardrail."""

    field: str
    product_id: str | None = None
    original_value: str | int | float | bool | None = None
    final_value: str | int | float | bool | None = None
    reason_code: str
    reason: str


class GuardrailResult(BaseModel):
    """Final deterministic decision returned by the guardrail."""

    approved: bool
    final_action: OfferAction
    items: list[CheckedLineItem]
    total_paise: int = Field(ge=0)
    changes: list[GuardrailChange]
    reasons: list[str]
    flags: list[str]
    buyer_message: str
