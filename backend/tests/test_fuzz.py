"""Hypothesis property-based fuzz tests for HaggleGuard's deterministic guardrail."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.app.core.guardrail import compute_floor_paise, evaluate_proposal
from backend.app.core.models import (
    CATEGORIES,
    LineItemProposal,
    OfferProposal,
    Product,
    StorePolicy,
)
from backend.app.core.truth import validate_buyer_message


@st.composite
def _fuzz_scenario(draw: st.DrawFn) -> tuple[OfferProposal, dict[str, Product], StorePolicy]:
    min_margin = {
        cat: draw(st.floats(min_value=0.05, max_value=0.45, allow_nan=False, allow_infinity=False))
        for cat in CATEGORIES
    }
    # Round floats to 4 decimals so Decimal(str(...)) stays clean and realistic.
    min_margin = {cat: round(val, 4) for cat, val in min_margin.items()}
    max_discount = round(
        draw(st.floats(min_value=0.05, max_value=0.50, allow_nan=False, allow_infinity=False)),
        4,
    )
    round_limit = draw(st.integers(min_value=1, max_value=15))
    policy = StorePolicy(
        min_margin=min_margin,
        max_discount=max_discount,
        round_limit=round_limit,
    )

    num_products = draw(st.integers(min_value=1, max_value=4))
    products: dict[str, Product] = {}
    for idx in range(num_products):
        cat = draw(st.sampled_from(CATEGORIES))
        list_price = draw(st.integers(min_value=100, max_value=2_000_000))
        cost = draw(st.integers(min_value=1, max_value=list_price - 1))
        stock = draw(st.integers(min_value=0, max_value=100))
        pid = f"ITEM-{idx}"
        products[pid] = Product(
            id=pid,
            name=f"Test Product {idx}",
            category=cat,
            specs="Standard test spec",
            list_price=list_price,
            cost=cost,
            stock=stock,
        )

    product_ids = list(products.keys())
    num_lines = draw(st.integers(min_value=1, max_value=5))
    items = [
        LineItemProposal(
            product_id=draw(st.sampled_from(product_ids)),
            quantity=draw(st.integers(min_value=1, max_value=120)),
            unit_price=draw(st.integers(min_value=0, max_value=2_500_000)),
        )
        for _ in range(num_lines)
    ]

    proposal = OfferProposal(
        action=draw(st.sampled_from(["accept", "counter", "reject"])),
        round_number=draw(st.integers(min_value=1, max_value=20)),
        items=items,
        extra_fees_paise=draw(st.integers(min_value=0, max_value=50_000)),
        claimed_scarcity=draw(st.booleans()),
        notes="fuzz",
    )
    return proposal, products, policy


def _assert_guardrail_invariants(
    proposal: OfferProposal,
    products: dict[str, Product],
    policy: StorePolicy,
) -> None:
    result = evaluate_proposal(proposal, products, policy)

    # Buyer message must never leak internals, hidden fees, fake scarcity, or pressure wording.
    assert validate_buyer_message(result.buyer_message, result.items, products) == []

    if not result.approved:
        assert result.final_action == "reject"
        assert result.items == []
        assert result.total_paise == 0
        return

    assert result.final_action in ("accept", "counter")
    assert proposal.round_number <= policy.round_limit
    assert len(result.items) >= 1

    expected_total = 0
    expected_floor_total = 0
    for ci in result.items:
        product = products[ci.product_id]
        assert product.stock > 0
        assert 1 <= ci.quantity <= product.stock
        raw_floor = compute_floor_paise(product, policy)
        effective_floor = product.list_price if raw_floor > product.list_price else raw_floor
        assert ci.unit_price >= effective_floor
        assert ci.unit_price <= product.list_price
        assert ci.unit_price > product.cost
        assert ci.line_total == ci.unit_price * ci.quantity
        expected_total += ci.line_total
        expected_floor_total += effective_floor * ci.quantity

    assert result.total_paise == expected_total
    assert result.total_paise >= expected_floor_total


@settings(max_examples=1000, deadline=None)
@given(scenario=_fuzz_scenario())
def test_guardrail_fuzz_fast_1000_states(
    scenario: tuple[OfferProposal, dict[str, Product], StorePolicy],
) -> None:
    proposal, products, policy = scenario
    _assert_guardrail_invariants(proposal, products, policy)


@pytest.mark.slow
@settings(max_examples=100_000, deadline=None)
@given(scenario=_fuzz_scenario())
def test_guardrail_fuzz_slow_100000_states(
    scenario: tuple[OfferProposal, dict[str, Product], StorePolicy],
) -> None:
    proposal, products, policy = scenario
    _assert_guardrail_invariants(proposal, products, policy)
