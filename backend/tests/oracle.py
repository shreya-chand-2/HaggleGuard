"""Independent policy oracle using exact Fraction math (no compute_floor_paise)."""

from __future__ import annotations

from fractions import Fraction

from backend.app.core.models import GuardrailResult, OfferProposal, Product, StorePolicy
from backend.app.core.truth import validate_buyer_message


def frac(x: float | int) -> Fraction:
    return Fraction(str(x))


def assert_guardrail_result_valid(
    proposal: OfferProposal,
    result: GuardrailResult,
    products: dict[str, Product],
    policy: StorePolicy,
) -> None:
    """Verify every GuardrailResult invariant directly from policy definitions."""
    assert validate_buyer_message(result.buyer_message, result.items, products) == []

    if not result.approved:
        assert result.final_action == "reject"
        assert result.items == []
        assert result.total_paise == 0
        return

    assert result.final_action in ("accept", "counter")
    assert proposal.round_number <= policy.round_limit
    assert len(result.items) >= 1

    d = frac(policy.max_discount)
    for ci in result.items:
        product = products[ci.product_id]
        assert product.stock > 0
        assert 1 <= ci.quantity <= product.stock

        m = frac(policy.min_margin[product.category])
        price = ci.unit_price

        if frac(product.list_price - product.cost) / product.list_price < m:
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
