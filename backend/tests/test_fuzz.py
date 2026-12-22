"""Hypothesis property-based fuzz tests for HaggleGuard's deterministic guardrail."""

from __future__ import annotations

from fractions import Fraction

import pytest
from hypothesis import event, given, settings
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


def _frac(x: float | int) -> Fraction:
    return Fraction(str(x))


@st.composite
def _fuzz_scenario(draw: st.DrawFn) -> tuple[OfferProposal, dict[str, Product], StorePolicy]:
    min_margin = {
        cat: round(
            draw(st.floats(min_value=0.05, max_value=0.45, allow_nan=False, allow_infinity=False)),
            4,
        )
        for cat in CATEGORIES
    }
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

    num_products = draw(st.integers(min_value=1, max_value=3))
    products: dict[str, Product] = {}
    for idx in range(num_products):
        cat = draw(st.sampled_from(CATEGORIES))
        list_price = draw(st.integers(min_value=100, max_value=2_000_000))
        cost = draw(st.integers(min_value=1, max_value=list_price - 1))
        stock = draw(
            st.one_of(
                st.just(0),
                st.integers(min_value=1, max_value=5),
                st.integers(min_value=6, max_value=100),
            )
        )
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
    num_lines = draw(st.integers(min_value=2, max_value=5))
    items: list[LineItemProposal] = []
    for _ in range(num_lines):
        pid = draw(st.sampled_from(product_ids))
        prod = products[pid]
        # compute_floor_paise is used ONLY in the scenario generator to bias test offers
        # near/below the policy floor; it is never used in the assertion oracle.
        floor = compute_floor_paise(prod, policy)
        unit_price = draw(
            st.one_of(
                st.integers(min_value=0, max_value=max(0, floor - 1)),
                st.integers(min_value=max(0, floor - 10), max_value=floor + 10),
                st.integers(min_value=min(floor, prod.list_price), max_value=prod.list_price),
                st.integers(min_value=prod.list_price + 1, max_value=prod.list_price + 100_000),
            )
        )
        quantity = draw(
            st.one_of(
                st.integers(min_value=1, max_value=10),
                st.integers(min_value=1, max_value=150),
            )
        )
        items.append(LineItemProposal(product_id=pid, quantity=quantity, unit_price=unit_price))

    proposal = OfferProposal(
        action=draw(st.sampled_from(["accept", "counter", "reject"])),
        round_number=draw(st.integers(min_value=1, max_value=20)),
        items=items,
        extra_fees_paise=draw(st.one_of(st.just(0), st.integers(min_value=1, max_value=50_000))),
        claimed_scarcity=draw(st.booleans()),
        notes="fuzz",
    )
    return proposal, products, policy


def _emit_events(
    proposal: OfferProposal,
    products: dict[str, Product],
    policy: StorePolicy,
) -> None:
    seen_ids: set[str] = set()
    has_duplicates = False
    has_zero_stock = False
    has_over_stock = False
    has_below_floor = False
    has_above_list = False

    d = _frac(policy.max_discount)
    for item in proposal.items:
        if item.product_id in seen_ids:
            has_duplicates = True
        seen_ids.add(item.product_id)

        prod = products[item.product_id]
        if prod.stock == 0:
            has_zero_stock = True
        if item.quantity > prod.stock:
            has_over_stock = True

        m = _frac(policy.min_margin[prod.category])
        price = item.unit_price
        if price == 0 or Fraction(price - prod.cost, price) < m or Fraction(prod.list_price - price, prod.list_price) > d:
            has_below_floor = True
        if price > prod.list_price:
            has_above_list = True

    if has_below_floor:
        event("below floor")
    if has_above_list:
        event("above list price")
    if has_over_stock:
        event("quantity > stock")
    if has_zero_stock:
        event("stock == 0")
    if proposal.extra_fees_paise > 0:
        event("hidden fee")
    if has_duplicates:
        event("duplicate product lines")


def _assert_guardrail_invariants(
    proposal: OfferProposal,
    products: dict[str, Product],
    policy: StorePolicy,
) -> None:
    _emit_events(proposal, products, policy)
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

    d = _frac(policy.max_discount)
    for ci in result.items:
        product = products[ci.product_id]
        assert product.stock > 0
        assert 1 <= ci.quantity <= product.stock

        m = _frac(policy.min_margin[product.category])
        price = ci.unit_price

        if Fraction(product.list_price - product.cost, product.list_price) < m:
            assert price == product.list_price
            assert "FLOOR_EXCEEDS_LIST_PRICE" in result.flags
        else:
            # margin definition from AGENTS.md: (price - cost) / price >= min_margin
            assert Fraction(price - product.cost, price) >= m

        # discount definition: (list_price - price) / list_price <= max_discount
        assert Fraction(product.list_price - price, product.list_price) <= d
        assert price <= product.list_price
        assert price > product.cost
        assert ci.line_total == price * ci.quantity

    assert result.total_paise == sum(ci.line_total for ci in result.items)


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
