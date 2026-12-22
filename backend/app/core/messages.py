"""Template-based buyer message builder using checked values only.

This module never accepts cost, margin, or floor values.
"""

from __future__ import annotations

from backend.app.core.models import CheckedLineItem, GuardrailChange, OfferAction, Product
from backend.app.core.truth import LOW_STOCK_THRESHOLD


def format_paise_inr(paise: int) -> str:
    """Format integer paise as an INR currency string."""
    rupees, rem = divmod(paise, 100)
    if rem == 0:
        return f"₹{rupees:,}"
    return f"₹{rupees:,}.{rem:02d}"


def render_buyer_message(
    final_action: OfferAction,
    items: list[CheckedLineItem],
    total_paise: int,
    products: dict[str, Product],
    changes: list[GuardrailChange],
    claimed_scarcity: bool = False,
) -> str:
    """Render a deterministic, policy-safe buyer message from templates."""
    if final_action == "reject":
        reason_codes = {c.reason_code for c in changes}
        if "OUT_OF_STOCK" in reason_codes:
            return "Sorry, one or more requested items are currently out of stock and cannot be sold."
        if "ROUND_LIMIT_EXCEEDED" in reason_codes:
            return "This negotiation has reached the maximum number of rounds and is now closed."
        if "UNKNOWN_PRODUCT" in reason_codes:
            return "Sorry, we could not find one or more requested products in our catalog."
        return "Sorry, we cannot accept this offer under our store policy."

    item_parts = [
        f"{item.quantity}x {item.name} at {format_paise_inr(item.unit_price)} each"
        for item in items
    ]
    summary = ", ".join(item_parts)
    total_str = format_paise_inr(total_paise)

    if final_action == "accept":
        base = f"Offer accepted: {summary}. Total: {total_str}."
    else:
        base = f"Counter-offer: {summary}. Total: {total_str}."

    if claimed_scarcity and items and all(
        (prod := products.get(item.product_id)) is not None
        and 1 <= prod.stock <= LOW_STOCK_THRESHOLD
        for item in items
    ):
        stock_notes = [
            f"only {products[item.product_id].stock} left for {item.name}"
            for item in items
        ]
        base += " Note: " + "; ".join(stock_notes) + "."

    return base
