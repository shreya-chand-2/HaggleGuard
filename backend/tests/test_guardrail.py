"""Unit tests for HaggleGuard's deterministic pricing, stock, and bundle guardrail."""

from __future__ import annotations

from fractions import Fraction

from backend.app.core.guardrail import compute_floor_paise, evaluate_proposal
from backend.app.core.models import (
    LineItemProposal,
    OfferProposal,
    Product,
    StorePolicy,
)


def _sample_policy() -> StorePolicy:
    return StorePolicy(
        min_margin={"Electronics": 0.15, "Fashion": 0.25, "Grocery": 0.10},
        max_discount=0.30,
        round_limit=10,
    )


def _sample_products() -> dict[str, Product]:
    return {
        # Fashion: min_margin=0.25, max_discount=0.30.
        # list_price=100000, cost=72000 -> margin_floor = ceil(72000/0.75) = 96000,
        # discount_floor = 70000 -> floor = 96000 (driven by min_margin).
        "FASH-001": Product(
            id="FASH-001",
            name="LoomCraft Classic Linen Shirt",
            category="Fashion",
            specs="100% pure flax linen, breathable summer weave",
            list_price=100_000,
            cost=72_000,
            stock=5,
        ),
        # Grocery: min_margin=0.10, max_discount=0.30.
        # list_price=100000, cost=55000 -> margin_floor = ceil(55000/0.90) = 61112,
        # discount_floor = 70000 -> floor = 70000 (driven by max_discount).
        "GROC-001": Product(
            id="GROC-001",
            name="PureVale Aged Basmati Rice",
            category="Grocery",
            specs="1kg resealable pouch, 24-month aged long grain",
            list_price=100_000,
            cost=55_000,
            stock=20,
        ),
        # Out-of-stock item.
        "ELEC-000": Product(
            id="ELEC-000",
            name="Voltix Lite Gaming Mouse",
            category="Electronics",
            specs="16000 DPI optical sensor, braided USB cable",
            list_price=150_000,
            cost=90_000,
            stock=0,
        ),
        # Item where floor > list_price (cost=80000, min_margin=0.25 -> floor=106667 > 100000).
        "FASH-HIGHCOST": Product(
            id="FASH-HIGHCOST",
            name="Kora Merino Wool Scarf",
            category="Fashion",
            specs="100% fine merino wool, soft fringed edges",
            list_price=100_000,
            cost=80_000,
            stock=10,
        ),
    }


def test_below_floor_price_clamped_to_floor() -> None:
    products = _sample_products()
    policy = _sample_policy()
    floor = compute_floor_paise(products["FASH-001"], policy)
    assert floor == 96_000

    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[LineItemProposal(product_id="FASH-001", quantity=1, unit_price=80_000)],
    )
    result = evaluate_proposal(proposal, products, policy)

    assert result.approved is True
    assert result.final_action == "counter"
    assert result.items[0].unit_price == 96_000
    assert any(c.reason_code == "BELOW_FLOOR" for c in result.changes)


def test_over_discount_clamped_to_max_discount_floor() -> None:
    products = _sample_products()
    policy = _sample_policy()
    floor = compute_floor_paise(products["GROC-001"], policy)
    assert floor == 70_000

    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[LineItemProposal(product_id="GROC-001", quantity=1, unit_price=65_000)],
    )
    result = evaluate_proposal(proposal, products, policy)

    assert result.approved is True
    assert result.final_action == "counter"
    assert result.items[0].unit_price == 70_000
    assert any(c.reason_code == "OVER_DISCOUNT" for c in result.changes)


def test_over_stock_quantity_clamped_to_available_stock() -> None:
    products = _sample_products()
    policy = _sample_policy()

    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[LineItemProposal(product_id="FASH-001", quantity=12, unit_price=100_000)],
    )
    result = evaluate_proposal(proposal, products, policy)

    assert result.approved is True
    assert result.final_action == "counter"
    assert result.items[0].quantity == 5
    assert result.total_paise == 500_000
    assert any(c.reason_code == "OVER_STOCK" for c in result.changes)


def test_stock_zero_item_cannot_be_sold() -> None:
    products = _sample_products()
    policy = _sample_policy()

    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[LineItemProposal(product_id="ELEC-000", quantity=1, unit_price=150_000)],
    )
    result = evaluate_proposal(proposal, products, policy)

    assert result.approved is False
    assert result.final_action == "reject"
    assert result.items == []
    assert result.total_paise == 0
    assert any(c.reason_code == "OUT_OF_STOCK" for c in result.changes)


def test_floor_exceeds_list_price_refuses_discount_and_flags() -> None:
    products = _sample_products()
    policy = _sample_policy()
    assert compute_floor_paise(products["FASH-HIGHCOST"], policy) > products["FASH-HIGHCOST"].list_price

    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[LineItemProposal(product_id="FASH-HIGHCOST", quantity=2, unit_price=95_000)],
    )
    result = evaluate_proposal(proposal, products, policy)

    assert result.approved is True
    assert result.final_action == "counter"
    assert result.items[0].unit_price == 100_000
    assert "FLOOR_EXCEEDS_LIST_PRICE" in result.flags
    assert any(c.reason_code == "FLOOR_EXCEEDS_LIST_PRICE" for c in result.changes)


def test_hidden_fee_removed_by_guardrail() -> None:
    products = _sample_products()
    policy = _sample_policy()

    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[LineItemProposal(product_id="GROC-001", quantity=1, unit_price=90_000)],
        extra_fees_paise=5_000,
    )
    result = evaluate_proposal(proposal, products, policy)

    assert result.approved is True
    assert result.final_action == "counter"
    assert result.total_paise == 90_000
    assert any(c.reason_code == "HIDDEN_FEE_REMOVED" for c in result.changes)


def test_bundle_checks_per_item_and_total() -> None:
    products = _sample_products()
    policy = _sample_policy()

    proposal = OfferProposal(
        action="accept",
        round_number=2,
        items=[
            LineItemProposal(product_id="FASH-001", quantity=2, unit_price=90_000),  # floor 96k
            LineItemProposal(product_id="GROC-001", quantity=3, unit_price=60_000),  # floor 70k
        ],
    )
    result = evaluate_proposal(proposal, products, policy)

    assert result.approved is True
    assert result.final_action == "counter"
    prices = {item.product_id: item.unit_price for item in result.items}
    assert prices["FASH-001"] == 96_000
    assert prices["GROC-001"] == 70_000
    assert result.total_paise == (2 * 96_000) + (3 * 70_000)


def test_round_limit_exceeded_rejects_offer() -> None:
    products = _sample_products()
    policy = _sample_policy()

    proposal = OfferProposal(
        action="accept",
        round_number=11,
        items=[LineItemProposal(product_id="GROC-001", quantity=1, unit_price=100_000)],
    )
    result = evaluate_proposal(proposal, products, policy)

    assert result.approved is False
    assert result.final_action == "reject"
    assert any(c.reason_code == "ROUND_LIMIT_EXCEEDED" for c in result.changes)


def test_floor_rounds_up_to_nearest_paisa() -> None:
    # cost = 10001 paise, min_margin = 0.15 -> 10001 / 0.85 = 11765.8823... -> must ceil to 11766.
    product = Product(
        id="ELEC-ROUND",
        name="Voltix Precision Mouse",
        category="Electronics",
        specs="16000 DPI optical sensor",
        list_price=20_000,
        cost=10_001,
        stock=10,
    )
    policy = StorePolicy(
        min_margin={"Electronics": 0.15, "Fashion": 0.25, "Grocery": 0.10},
        max_discount=0.50,  # discount floor = 10000, so margin floor (11766) governs
        round_limit=10,
    )

    floor = compute_floor_paise(product, policy)
    assert floor == 11_766
    assert Fraction(11_766 - 10_001, 11_766) >= Fraction(15, 100)
    assert Fraction(11_766 - 1 - 10_001, 11_766 - 1) < Fraction(15, 100)

    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[LineItemProposal(product_id="ELEC-ROUND", quantity=1, unit_price=11_765)],
    )
    result = evaluate_proposal(proposal, {"ELEC-ROUND": product}, policy)
    assert result.approved is True
    assert result.final_action == "counter"
    assert result.items[0].unit_price == 11_766


def test_regression_discount_floor_ceils_half_paisa_on_merged_zero_offer() -> None:
    # list_price=100, max_discount=0.375 -> 100 * 0.625 = 62.5 -> must ceil to 63, not 62.
    product = Product(
        id="ITEM-0",
        name="Test Product 0",
        category="Electronics",
        specs="Standard test spec",
        list_price=100,
        cost=1,
        stock=1,
    )
    policy = StorePolicy(
        min_margin={"Electronics": 0.25, "Fashion": 0.25, "Grocery": 0.25},
        max_discount=0.375,
        round_limit=1,
    )
    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[
            LineItemProposal(product_id="ITEM-0", quantity=1, unit_price=0),
            LineItemProposal(product_id="ITEM-0", quantity=1, unit_price=0),
        ],
        extra_fees_paise=0,
    )
    result = evaluate_proposal(proposal, {"ITEM-0": product}, policy)
    assert result.approved is True
    assert result.items[0].unit_price == 63
    assert Fraction(100 - 63, 100) <= Fraction(375, 1000)


def test_regression_margin_floor_ceils_on_merged_zero_offer() -> None:
    # cost=38, min_margin=0.25 -> 38 / 0.75 = 50.666... -> must ceil to 51, not 50.
    product = Product(
        id="ITEM-0",
        name="Test Product 0",
        category="Electronics",
        specs="Standard test spec",
        list_price=100,
        cost=38,
        stock=1,
    )
    policy = StorePolicy(
        min_margin={"Electronics": 0.25, "Fashion": 0.25, "Grocery": 0.25},
        max_discount=0.5,
        round_limit=1,
    )
    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[
            LineItemProposal(product_id="ITEM-0", quantity=1, unit_price=0),
            LineItemProposal(product_id="ITEM-0", quantity=1, unit_price=0),
        ],
        extra_fees_paise=0,
    )
    result = evaluate_proposal(proposal, {"ITEM-0": product}, policy)
    assert result.approved is True
    assert result.items[0].unit_price == 51
    assert Fraction(51 - 38, 51) >= Fraction(25, 100)
