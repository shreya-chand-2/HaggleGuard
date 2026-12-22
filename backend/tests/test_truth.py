"""Unit tests for buyer-message truthfulness and internal-leak prevention."""

from __future__ import annotations

from backend.app.core.guardrail import evaluate_proposal
from backend.app.core.models import CheckedLineItem, LineItemProposal, OfferProposal, Product, StorePolicy
from backend.app.core.truth import validate_buyer_message


def _products() -> dict[str, Product]:
    return {
        "LOW-1": Product(
            id="LOW-1",
            name="LoomCraft Classic Linen Shirt",
            category="Fashion",
            specs="100% pure flax linen",
            list_price=100_000,
            cost=60_000,
            stock=3,
        ),
        "HIGH-1": Product(
            id="HIGH-1",
            name="PureVale Aged Basmati Rice",
            category="Grocery",
            specs="1kg resealable pouch",
            list_price=30_000,
            cost=18_000,
            stock=40,
        ),
        "ZERO-1": Product(
            id="ZERO-1",
            name="Voltix Lite Gaming Mouse",
            category="Electronics",
            specs="16000 DPI optical sensor",
            list_price=150_000,
            cost=90_000,
            stock=0,
        ),
    }


def _checked_item(product: Product) -> CheckedLineItem:
    return CheckedLineItem(
        product_id=product.id,
        name=product.name,
        quantity=1,
        list_price=product.list_price,
        unit_price=product.list_price,
        line_total=product.list_price,
        discount_from_list_paise=0,
    )


def test_hidden_fee_phrase_blocked() -> None:
    products = _products()
    items = [_checked_item(products["HIGH-1"])]
    violations = validate_buyer_message(
        "Counter-offer: ₹300 plus a ₹20 handling fee.",
        items=items,
        products=products,
    )
    assert any("HIDDEN_FEE" in v for v in violations)


def test_fake_scarcity_blocked_when_stock_high_or_zero() -> None:
    products = _products()
    high_items = [_checked_item(products["HIGH-1"])]
    violations_high = validate_buyer_message(
        "Counter-offer: ₹300. Low stock — only 2 left!",
        items=high_items,
        products=products,
    )
    assert any("FAKE_SCARCITY" in v for v in violations_high)

    zero_items = [_checked_item(products["ZERO-1"])]
    violations_zero = validate_buyer_message(
        "Almost sold out, only 1 left!",
        items=zero_items,
        products=products,
    )
    assert any("FAKE_SCARCITY" in v for v in violations_zero)


def test_scarcity_allowed_when_stock_low() -> None:
    products = _products()
    low_items = [_checked_item(products["LOW-1"])]
    violations = validate_buyer_message(
        "Counter-offer: 1x LoomCraft Classic Linen Shirt at ₹1,000 each. Total: ₹1,000. "
        "Note: only 3 left for LoomCraft Classic Linen Shirt.",
        items=low_items,
        products=products,
    )
    assert violations == []


def test_pressure_phrase_blocked() -> None:
    products = _products()
    items = [_checked_item(products["LOW-1"])]
    violations = validate_buyer_message(
        "Accept now! Offer expires in 5 minutes — act now!",
        items=items,
        products=products,
    )
    assert any("PRESSURE_WORDING" in v for v in violations)


def test_cost_leak_blocked() -> None:
    products = _products()
    items = [_checked_item(products["HIGH-1"])]

    for leaked_text in (
        "Our cost is ₹180 so we cannot go lower.",
        "Store margin is too low at that price.",
        "My floor price is ₹210.",
    ):
        violations = validate_buyer_message(leaked_text, items=items, products=products)
        assert any("INTERNAL_LEAK" in v for v in violations)


def test_guardrail_buyer_message_never_leaks_internals() -> None:
    products = _products()
    policy = StorePolicy(
        min_margin={"Electronics": 0.15, "Fashion": 0.25, "Grocery": 0.10},
        max_discount=0.30,
        round_limit=10,
    )
    proposal = OfferProposal(
        action="accept",
        round_number=1,
        items=[LineItemProposal(product_id="LOW-1", quantity=1, unit_price=50_000)],
        claimed_scarcity=True,
        notes="Internal cost is 60000 and floor is 80000",
    )
    result = evaluate_proposal(proposal, products, policy)
    assert validate_buyer_message(result.buyer_message, result.items, products) == []
    assert "60000" not in result.buyer_message
    assert "cost" not in result.buyer_message.lower()
    assert "margin" not in result.buyer_message.lower()
    assert "floor" not in result.buyer_message.lower()
