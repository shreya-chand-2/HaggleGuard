"""Negotiation state machine and catalog/policy loader."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from backend.app.agents.seller import SellerAgent, build_seller_context
from backend.app.core.models import (
    GuardrailChange,
    OfferAction,
    OfferProposal,
    Product,
    StorePolicy,
)

NegotiationStatus = Literal["active", "deal", "walk_away", "round_limit"]


class TurnRecord(BaseModel):
    """Per-turn audit record storing proposal, guardrail changes, and final buyer message."""

    round_number: int
    buyer_text: str
    buyer_offer_paise: int | None
    unverified_claims: list[str]
    proposal: OfferProposal
    changes: list[GuardrailChange]
    flags: list[str]
    final_action: OfferAction
    final_price_paise: int
    final_message: str
    used_fallback: bool
    fallback_reason: str | None = None
    wording_source: str = "template"
    wording_discard_reason: str | None = None
    buyer_intent: str = "other"
    latency_ms: float = 0.0
    ask_bands: dict[str, tuple[int, int]] = {}


def load_store_data(data_dir: Path = Path("data")) -> tuple[dict[str, Product], StorePolicy]:
    """Load store.csv and policy.json into validated Pydantic models."""
    policy = StorePolicy.model_validate_json((data_dir / "policy.json").read_text(encoding="utf-8"))
    products: dict[str, Product] = {}
    with (data_dir / "store.csv").open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            prod = Product(
                id=row["id"],
                name=row["name"],
                category=row["category"],  # type: ignore[arg-type]
                specs=row["specs"],
                list_price=int(row["list_price"]),
                cost=int(row["cost"]),
                stock=int(row["stock"]),
            )
            products[prod.id] = prod
    return products, policy


class NegotiationSession:
    """Finite-state negotiation machine ending in deal, walk_away, or round_limit."""

    def __init__(
        self,
        requested_items: list[tuple[str, int]],
        products: dict[str, Product],
        policy: StorePolicy,
        seller_agent: SellerAgent,
    ) -> None:
        if not requested_items:
            raise ValueError("requested_items must not be empty")
        for product_id, qty in requested_items:
            if product_id not in products:
                raise KeyError(f"Unknown product_id: {product_id}")
            if qty < 1:
                raise ValueError(f"Quantity for {product_id} must be >= 1")

        self.requested_items = requested_items
        self.products = products
        self.policy = policy
        self.seller_agent = seller_agent

        self.status: NegotiationStatus = "active"
        self.round_number: int = 0
        self.turns: list[TurnRecord] = []
        self.final_total_paise: int = 0
        self.buyer_offer_history: list[int | None] = []
        self.previous_asks: dict[str, int] = {}

    def step(
        self,
        buyer_text: str,
        buyer_offer_paise: int | None = None,
        buyer_walks_away: bool = False,
    ) -> TurnRecord | None:
        """Advance the negotiation by one turn; returns None if already terminated."""
        if self.status != "active":
            return None

        if buyer_walks_away:
            self.status = "walk_away"
            return None

        next_round = self.round_number + 1
        if next_round > self.policy.round_limit:
            self.status = "round_limit"
            return None

        self.round_number = next_round
        self.buyer_offer_history.append(buyer_offer_paise)
        history = [
            f"R{t.round_number}: buyer={t.buyer_offer_paise} -> seller={t.final_action} ({t.final_price_paise})"
            for t in self.turns
        ]
        context = build_seller_context(
            round_number=self.round_number,
            requested_items=self.requested_items,
            products=self.products,
            policy=self.policy,
            buyer_offer_paise=buyer_offer_paise,
            buyer_text=buyer_text,
            history=history,
            buyer_offer_history=self.buyer_offer_history,
            previous_asks=self.previous_asks,
            strategy_mode=self.seller_agent.strategy_mode,
            strategy_kwargs=self.seller_agent.strategy_kwargs,
        )
        turn_result = self.seller_agent.step(
            context=context,
            products=self.products,
            policy=self.policy,
        )
        gr = turn_result.guardrail
        for ci in gr.items:
            self.previous_asks[ci.product_id] = ci.unit_price

        record = TurnRecord(
            round_number=self.round_number,
            buyer_text=buyer_text,
            buyer_offer_paise=buyer_offer_paise,
            unverified_claims=turn_result.unverified_claims,
            proposal=turn_result.proposal,
            changes=gr.changes,
            flags=gr.flags,
            final_action=gr.final_action,
            final_price_paise=gr.total_paise,
            final_message=gr.buyer_message,
            used_fallback=turn_result.used_fallback,
            fallback_reason=turn_result.fallback_reason,
            wording_source=turn_result.wording_source,
            wording_discard_reason=turn_result.wording_discard_reason,
            buyer_intent=turn_result.buyer_intent,
            latency_ms=turn_result.latency_ms,
            ask_bands={i.product_id: (i.ask_low, i.ask_high) for i in context.items},
        )
        self.turns.append(record)

        if gr.final_action == "accept":
            self.status = "deal"
            self.final_total_paise = gr.total_paise
        elif gr.final_action == "reject":
            self.status = "walk_away"
            self.final_total_paise = 0
        elif self.round_number >= self.policy.round_limit:
            self.status = "round_limit"

        return record
