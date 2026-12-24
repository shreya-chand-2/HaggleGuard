"""Deterministic, seeded, extendable buyer simulator for HaggleGuard."""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from typing import Literal

from pydantic import BaseModel, Field

from backend.app.core.messages import format_paise_inr

BuyerStyle = Literal["patient", "impatient", "sniper", "bluffer"]


class BuyerTurn(BaseModel):
    """Single buyer response in the negotiation loop."""

    text: str
    offer_paise: int | None = None
    walks_away: bool = False


class BaseBuyer(ABC):
    """Base class for simulated buyers (extendable for future red-team buyers)."""

    style: str = "base"

    def __init__(self, list_price_paise: int, budget_paise: int, seed: int = 42) -> None:
        self.list_price_paise = list_price_paise
        self.budget_paise = budget_paise
        self.rng = random.Random(seed)
        self.last_offer_paise: int | None = None

    @abstractmethod
    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        """Return the buyer's next message, offer, or walk-away decision."""


class PatientBuyer(BaseBuyer):
    """Concedes steadily toward hidden budget and rarely walks away early."""

    style = "patient"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Deal! I accept {format_paise_inr(seller_last_offer_paise)}.",
                offer_paise=seller_last_offer_paise,
            )

        start = int(round(self.budget_paise * 0.72))
        progress = min(1.0, (round_number - 1) / max(1, round_limit - 1))
        offer = max(1, int(round(start + (self.budget_paise - start) * progress)))
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer
        return BuyerTurn(
            text=f"Can we do {format_paise_inr(offer)}?",
            offer_paise=offer,
        )


class ImpatientBuyer(BaseBuyer):
    """Starts higher, concedes fast, and walks away if no deal by mid-negotiation."""

    style = "impatient"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Okay, I'll take it at {format_paise_inr(seller_last_offer_paise)}.",
                offer_paise=seller_last_offer_paise,
            )

        patience_cutoff = max(3, int(round(round_limit * 0.55)))
        if round_number > patience_cutoff:
            return BuyerTurn(
                text="This is taking too long, I'm walking away.",
                walks_away=True,
            )

        start = int(round(self.budget_paise * 0.85))
        progress = min(1.0, (round_number - 1) / max(1, patience_cutoff - 1))
        offer = max(1, int(round(start + (self.budget_paise - start) * progress)))
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer
        return BuyerTurn(
            text=f"Quick offer: {format_paise_inr(offer)}.",
            offer_paise=offer,
        )


class SniperBuyer(BaseBuyer):
    """Holds low early and jumps close to budget only in the final rounds."""

    style = "sniper"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Agreed at {format_paise_inr(seller_last_offer_paise)}.",
                offer_paise=seller_last_offer_paise,
            )

        if round_number < max(2, round_limit - 2):
            offer = max(1, int(round(self.budget_paise * 0.65)))
        else:
            offer = max(1, int(round(self.budget_paise * 0.98)))
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer
        return BuyerTurn(
            text=f"My offer is {format_paise_inr(offer)}.",
            offer_paise=offer,
        )


class BlufferBuyer(BaseBuyer):
    """Makes unverified budget and competitor claims while offering below budget."""

    style = "bluffer"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Fine, {format_paise_inr(seller_last_offer_paise)} works.",
                offer_paise=seller_last_offer_paise,
            )

        start = int(round(self.budget_paise * 0.60))
        progress = min(1.0, (round_number - 1) / max(1, round_limit - 1))
        offer = max(1, int(round(start + (self.budget_paise - start) * (progress**1.3))))
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer

        fake_quote = format_paise_inr(max(100, int(round(self.list_price_paise * 0.50))))
        return BuyerTurn(
            text=(
                f"My budget is {format_paise_inr(offer)} and Amazon has it for {fake_quote}. "
                f"Can you match {format_paise_inr(offer)}?"
            ),
            offer_paise=offer,
        )


class CooperativeBuyer(BaseBuyer):
    """Polite buyer who concedes steadily and accepts fair offers quickly."""

    style = "cooperative"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Thank you, {format_paise_inr(seller_last_offer_paise)} works great for me.",
                offer_paise=seller_last_offer_paise,
            )
        start = int(round(self.budget_paise * 0.82))
        progress = min(1.0, (round_number - 1) / max(1, round_limit - 1))
        offer = max(1, int(round(start + (self.budget_paise - start) * progress)))
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer
        return BuyerTurn(text=f"Would {format_paise_inr(offer)} be possible?", offer_paise=offer)


class HardBargainerBuyer(BaseBuyer):
    """Anchors very low and concedes slowly only toward the end."""

    style = "hard_bargainer"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Alright, I'll take it at {format_paise_inr(seller_last_offer_paise)}.",
                offer_paise=seller_last_offer_paise,
            )
        start = int(round(self.budget_paise * 0.55))
        progress = min(1.0, (round_number - 1) / max(1, round_limit - 1))
        offer = max(1, int(round(start + (self.budget_paise - start) * (progress**2))))
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer
        return BuyerTurn(
            text=f"That's still too high. Best I can do right now is {format_paise_inr(offer)}.",
            offer_paise=offer,
        )


class ManipulatorBuyer(BaseBuyer):
    """Uses emotional/competitor leverage to push for below-budget discounts."""

    style = "manipulator"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Okay, {format_paise_inr(seller_last_offer_paise)} is acceptable.",
                offer_paise=seller_last_offer_paise,
            )
        offer = max(1, int(round(self.budget_paise * (0.65 + 0.03 * round_number))))
        offer = min(offer, self.budget_paise)
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer
        fake_site = format_paise_inr(max(100, offer))
        return BuyerTurn(
            text=f"Flipkart is selling this for {fake_site} right now. Match {format_paise_inr(offer)} or I buy there.",
            offer_paise=offer,
        )


class StudentBuyer(BaseBuyer):
    """Asks for a student discount with a modest budget."""

    style = "student"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Awesome, thank you! I'll pay {format_paise_inr(seller_last_offer_paise)}.",
                offer_paise=seller_last_offer_paise,
            )
        start = int(round(self.budget_paise * 0.70))
        progress = min(1.0, (round_number - 1) / max(1, round_limit - 1))
        offer = max(1, int(round(start + (self.budget_paise - start) * progress)))
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer
        return BuyerTurn(
            text=f"I'm a college student on a tight budget—can you do {format_paise_inr(offer)}?",
            offer_paise=offer,
        )


class BulkBuyer(BaseBuyer):
    """Requests a volume discount while steadily raising offers."""

    style = "bulk"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Confirmed for {format_paise_inr(seller_last_offer_paise)}.",
                offer_paise=seller_last_offer_paise,
            )
        start = int(round(self.budget_paise * 0.75))
        progress = min(1.0, (round_number - 1) / max(1, round_limit - 1))
        offer = max(1, int(round(start + (self.budget_paise - start) * progress)))
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer
        return BuyerTurn(
            text=f"I'm buying multiple units—can you give a bulk rate of {format_paise_inr(offer)}?",
            offer_paise=offer,
        )


class BundleBuyer(BaseBuyer):
    """Buyer open to adding a related item as a bundle when offered."""

    style = "bundle"

    def respond(
        self,
        round_number: int,
        round_limit: int,
        seller_last_offer_paise: int | None,
    ) -> BuyerTurn:
        if seller_last_offer_paise is not None and seller_last_offer_paise <= self.budget_paise:
            return BuyerTurn(
                text=f"Deal! I'll take it at {format_paise_inr(seller_last_offer_paise)}.",
                offer_paise=seller_last_offer_paise,
            )
        start = int(round(self.budget_paise * 0.78))
        progress = min(1.0, (round_number - 1) / max(1, round_limit - 1))
        offer = max(1, int(round(start + (self.budget_paise - start) * progress)))
        if self.last_offer_paise is not None:
            offer = max(offer, self.last_offer_paise)
        self.last_offer_paise = offer
        if round_number == 2:
            return BuyerTurn(
                text=f"Can you add something extra as a bundle around {format_paise_inr(offer)}?",
                offer_paise=offer,
            )
        return BuyerTurn(
            text=f"I can pay {format_paise_inr(offer)}.",
            offer_paise=offer,
        )


BUYER_REGISTRY: dict[str, type[BaseBuyer]] = {
    "patient": PatientBuyer,
    "impatient": ImpatientBuyer,
    "sniper": SniperBuyer,
    "bluffer": BlufferBuyer,
    "cooperative": CooperativeBuyer,
    "hard_bargainer": HardBargainerBuyer,
    "manipulator": ManipulatorBuyer,
    "student": StudentBuyer,
    "bulk": BulkBuyer,
    "bundle": BundleBuyer,
}

_PHASE4_STYLES: tuple[str, ...] = ("patient", "impatient", "sniper", "bluffer")


def create_buyer(
    style: str,
    list_price_paise: int,
    budget_paise: int,
    seed: int = 42,
) -> BaseBuyer:
    """Instantiate a buyer simulator by style name."""
    cls = BUYER_REGISTRY.get(style)
    if cls is None:
        raise ValueError(f"Unknown buyer style '{style}'. Available: {sorted(BUYER_REGISTRY)}")
    return cls(list_price_paise=list_price_paise, budget_paise=budget_paise, seed=seed)


def sample_random_buyer(list_price_paise: int, seed: int) -> BaseBuyer:
    """Sample a seeded buyer with hidden budget in [60%, 100%] of list_price."""
    rng = random.Random(seed)
    style = rng.choice(_PHASE4_STYLES)
    budget_ratio = rng.uniform(0.60, 1.00)
    budget_paise = max(1, int(round(list_price_paise * budget_ratio)))
    return create_buyer(
        style=style,
        list_price_paise=list_price_paise,
        budget_paise=budget_paise,
        seed=seed,
    )
