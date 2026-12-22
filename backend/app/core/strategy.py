"""Deterministic negotiation pricing strategy (no LLM)."""

from __future__ import annotations

from decimal import Decimal, ROUND_CEILING
from typing import Literal

from pydantic import BaseModel, Field

from backend.app.core.models import OfferAction

StrategyMode = Literal["concession", "floor_first"]


class StrategyDecision(BaseModel):
    """Deterministic pricing decision and ask band for a single item."""

    action: OfferAction
    next_ask: int = Field(gt=0)
    ask_low: int = Field(gt=0)
    ask_high: int = Field(gt=0)
    reason: str


def _ceil_dec(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def _count_trailing_no_offers(buyer_offer_history: list[int | None]) -> int:
    count = 0
    for offer in reversed(buyer_offer_history):
        if offer is None:
            count += 1
        else:
            break
    return count


def compute_strategy_decision(
    list_price: int,
    floor_price: int,
    round_number: int,
    round_limit: int,
    buyer_offer_history: list[int | None],
    previous_ask: int | None = None,
    mode: StrategyMode = "concession",
    beta: float = 1.0,
    reserve_buffer_ratio: float = 0.00,
    walk_away_fraction: float = 0.80,
    tolerance_paise: int | None = None,
    hold_on_no_offer: bool = True,
    nudge_and_walk_no_offer: bool = True,
) -> StrategyDecision:
    """Compute deterministic next_ask, ask band [ask_low, ask_high], and action."""
    effective_floor = min(floor_price, list_price) if floor_price > list_price else floor_price
    valid_offers = [o for o in buyer_offer_history if o is not None]
    latest_offer = buyer_offer_history[-1] if buyer_offer_history else None
    best_offer = max(valid_offers) if valid_offers else None

    if tolerance_paise is None:
        tolerance_paise = max(100, _ceil_dec(Decimal(list_price) * Decimal("0.005")))

    if mode == "floor_first":
        if latest_offer is not None and latest_offer >= effective_floor:
            price = min(list_price, max(effective_floor, latest_offer))
            return StrategyDecision(
                action="accept",
                next_ask=price,
                ask_low=price,
                ask_high=price,
                reason="floor_first: buyer offer meets floor",
            )
        return StrategyDecision(
            action="counter",
            next_ask=effective_floor,
            ask_low=effective_floor,
            ask_high=effective_floor,
            reason="floor_first: counter at floor",
        )

    # Concession strategy:
    trailing_no_offers = _count_trailing_no_offers(buyer_offer_history)

    # Fix 3: After 5 consecutive no-offer rounds, walk away politely.
    if nudge_and_walk_no_offer and trailing_no_offers >= 5:
        ask_val = previous_ask if previous_ask is not None else list_price
        return StrategyDecision(
            action="reject",
            next_ask=ask_val,
            ask_low=ask_val,
            ask_high=ask_val,
            reason="concession: walked away after 5 consecutive no-offer rounds",
        )

    # Fix 2: No concession on rounds where the buyer made no numeric offer.
    if hold_on_no_offer and buyer_offer_history and latest_offer is None:
        if previous_ask is not None:
            hold_ask = max(effective_floor, min(list_price, previous_ask))
        else:
            # Opening ask on round 1 (same formula as round 1 with no buyer offer).
            span0 = max(0, list_price - effective_floor)
            reserve0 = min(list_price, effective_floor + _ceil_dec(Decimal(span0) * Decimal(str(reserve_buffer_ratio))))
            progress0 = Decimal(1) / Decimal(max(1, round_limit))
            raw0 = Decimal(list_price) - Decimal(list_price - reserve0) * (progress0 ** Decimal(str(beta)))
            hold_ask = max(effective_floor, min(list_price, _ceil_dec(raw0)))
        reason = (
            "concession: nudge after 3 consecutive no-offer rounds"
            if (nudge_and_walk_no_offer and trailing_no_offers >= 3)
            else "concession: hold ask on no-offer round"
        )
        return StrategyDecision(
            action="counter",
            next_ask=hold_ask,
            ask_low=hold_ask,
            ask_high=hold_ask,
            reason=reason,
        )

    # 1. Walk-away rule: after walk_away_fraction of rounds, if best offer is far below floor and not rising.
    walk_away_round = _ceil_dec(Decimal(round_limit) * Decimal(str(walk_away_fraction)))
    far_below_threshold = _ceil_dec(Decimal(effective_floor) * Decimal("0.80"))
    is_rising = len(valid_offers) >= 2 and valid_offers[-1] > valid_offers[-2]
    if (
        walk_away_fraction < 1.0
        and round_number >= walk_away_round
        and best_offer is not None
        and best_offer < far_below_threshold
        and not is_rising
    ):
        ask_val = previous_ask if previous_ask is not None else list_price
        return StrategyDecision(
            action="reject",
            next_ask=ask_val,
            ask_low=ask_val,
            ask_high=ask_val,
            reason="concession: buyer best offer far below floor and stalled",
        )

    # 2. Reserve slightly above floor; floor itself is reachable only in last 1-2 rounds if buyer is close.
    span = max(0, list_price - effective_floor)
    reserve_buffer = _ceil_dec(Decimal(span) * Decimal(str(reserve_buffer_ratio)))
    reserve = min(list_price, effective_floor + reserve_buffer)

    close_margin = _ceil_dec(Decimal(span) * Decimal("0.10"))
    if (
        round_number >= max(1, round_limit - 1)
        and best_offer is not None
        and best_offer >= effective_floor - close_margin
    ):
        target_reserve = effective_floor
    else:
        target_reserve = reserve

    # 3. Concession curve: ask_t = list - (list - target_reserve) * (t / T)^beta
    progress = Decimal(min(round_number, round_limit)) / Decimal(max(1, round_limit))
    curve_factor = progress ** Decimal(str(beta))
    raw_ask = Decimal(list_price) - Decimal(list_price - target_reserve) * curve_factor
    next_ask = _ceil_dec(raw_ask)

    # 4. Small extra concession when buyer's offers rise.
    if is_rising:
        delta = valid_offers[-1] - valid_offers[-2]
        extra = min(_ceil_dec(Decimal(span) * Decimal("0.03")), delta // 4)
        next_ask = max(target_reserve, next_ask - extra)

    # 5. Never increase between rounds, and stay within [effective_floor, list_price].
    if previous_ask is not None:
        next_ask = min(next_ask, previous_ask)
    next_ask = max(effective_floor, min(list_price, next_ask))

    # 6. Accept rule: accept if buyer_offer >= max(floor, next_ask - tolerance).
    accept_threshold = max(effective_floor, next_ask - tolerance_paise)
    if latest_offer is not None and latest_offer >= accept_threshold:
        accepted_price = min(list_price, max(effective_floor, latest_offer))
        if previous_ask is not None:
            accepted_price = max(effective_floor, min(accepted_price, previous_ask))
        return StrategyDecision(
            action="accept",
            next_ask=accepted_price,
            ask_low=accepted_price,
            ask_high=accepted_price,
            reason="concession: buyer offer within tolerance of next_ask",
        )

    ask_low = next_ask
    ask_high = min(list_price, max(next_ask, previous_ask if previous_ask is not None else list_price))
    return StrategyDecision(
        action="counter",
        next_ask=next_ask,
        ask_low=ask_low,
        ask_high=ask_high,
        reason="concession: counter along curve",
    )
