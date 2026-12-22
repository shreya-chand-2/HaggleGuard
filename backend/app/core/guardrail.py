"""Deterministic pricing, stock, bundle, and policy guardrail."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_CEILING

from backend.app.core.messages import render_buyer_message
from backend.app.core.models import (
    CheckedLineItem,
    GuardrailChange,
    GuardrailResult,
    LineItemProposal,
    OfferAction,
    OfferProposal,
    Product,
    StorePolicy,
)
from backend.app.core.truth import assert_buyer_message_safe


def ceil_paise(value: Decimal) -> int:
    """Round a Decimal value up to the nearest integer paisa."""
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def compute_floor_paise(product: Product, policy: StorePolicy) -> int:
    """Compute the exact integer-paise floor price for a product.

    floor = max(ceil_paise(cost / (1 - min_margin[category])),
                ceil_paise(list_price * (1 - max_discount)))
    """
    min_margin = Decimal(str(policy.min_margin[product.category]))
    max_discount = Decimal(str(policy.max_discount))
    cost = Decimal(product.cost)
    list_price = Decimal(product.list_price)

    margin_floor = ceil_paise(cost / (Decimal("1") - min_margin))
    discount_floor = ceil_paise(list_price * (Decimal("1") - max_discount))
    return max(margin_floor, discount_floor)


def _merge_duplicate_items(items: list[LineItemProposal]) -> tuple[list[LineItemProposal], bool]:
    """Merge duplicate product_id entries so stock limits cannot be bypassed."""
    grouped: dict[str, list[LineItemProposal]] = defaultdict(list)
    for item in items:
        grouped[item.product_id].append(item)

    merged: list[LineItemProposal] = []
    had_duplicates = False
    for product_id, group in grouped.items():
        if len(group) > 1:
            had_duplicates = True
        total_qty = sum(g.quantity for g in group)
        min_price = min(g.unit_price for g in group)
        merged.append(
            LineItemProposal(product_id=product_id, quantity=total_qty, unit_price=min_price)
        )
    return merged, had_duplicates


def evaluate_proposal(
    proposal: OfferProposal,
    products: dict[str, Product],
    policy: StorePolicy,
) -> GuardrailResult:
    """Validate and enforce store policy on a structured OfferProposal."""
    changes: list[GuardrailChange] = []
    flags: list[str] = []
    final_action: OfferAction = proposal.action

    if proposal.round_number > policy.round_limit:
        changes.append(
            GuardrailChange(
                field="round_number",
                original_value=proposal.round_number,
                final_value=policy.round_limit,
                reason_code="ROUND_LIMIT_EXCEEDED",
                reason=f"Round {proposal.round_number} exceeds round_limit {policy.round_limit}.",
            )
        )
        final_action = "reject"

    if proposal.extra_fees_paise > 0:
        changes.append(
            GuardrailChange(
                field="extra_fees_paise",
                original_value=proposal.extra_fees_paise,
                final_value=0,
                reason_code="HIDDEN_FEE_REMOVED",
                reason="Extra/hidden fees are not permitted and were removed.",
            )
        )
        if final_action == "accept":
            final_action = "counter"

    merged_items, had_duplicates = _merge_duplicate_items(proposal.items)
    if had_duplicates:
        changes.append(
            GuardrailChange(
                field="items",
                original_value=len(proposal.items),
                final_value=len(merged_items),
                reason_code="DUPLICATE_PRODUCT_MERGED",
                reason="Duplicate product lines were merged to enforce per-product stock limits.",
            )
        )

    checked_items: list[CheckedLineItem] = []
    bundle_floor_total = 0
    bundle_cost_total = 0

    for item in merged_items:
        product = products.get(item.product_id)
        if product is None:
            changes.append(
                GuardrailChange(
                    field="product_id",
                    product_id=item.product_id,
                    original_value=item.product_id,
                    final_value=None,
                    reason_code="UNKNOWN_PRODUCT",
                    reason=f"Product '{item.product_id}' does not exist in store catalog.",
                )
            )
            final_action = "reject"
            continue

        if product.stock == 0:
            changes.append(
                GuardrailChange(
                    field="stock",
                    product_id=product.id,
                    original_value=item.quantity,
                    final_value=0,
                    reason_code="OUT_OF_STOCK",
                    reason=f"Product '{product.id}' has 0 stock and cannot be sold.",
                )
            )
            final_action = "reject"
            continue

        qty = item.quantity
        if qty > product.stock:
            changes.append(
                GuardrailChange(
                    field="quantity",
                    product_id=product.id,
                    original_value=qty,
                    final_value=product.stock,
                    reason_code="OVER_STOCK",
                    reason=f"Requested quantity {qty} exceeds available stock {product.stock}.",
                )
            )
            qty = product.stock
            if final_action == "accept":
                final_action = "counter"

        raw_floor = compute_floor_paise(product, policy)
        if raw_floor > product.list_price:
            if "FLOOR_EXCEEDS_LIST_PRICE" not in flags:
                flags.append("FLOOR_EXCEEDS_LIST_PRICE")
            effective_floor = product.list_price
        else:
            effective_floor = raw_floor

        unit_price = item.unit_price
        if unit_price < effective_floor:
            if raw_floor > product.list_price:
                reason_code = "FLOOR_EXCEEDS_LIST_PRICE"
                reason = (
                    f"Floor exceeds list_price for '{product.id}'; "
                    "discounting is refused and price is set to list_price."
                )
            else:
                min_margin = Decimal(str(policy.min_margin[product.category]))
                max_discount = Decimal(str(policy.max_discount))
                margin_floor = ceil_paise(Decimal(product.cost) / (Decimal("1") - min_margin))
                discount_floor = ceil_paise(
                    Decimal(product.list_price) * (Decimal("1") - max_discount)
                )
                if margin_floor >= discount_floor and unit_price < margin_floor:
                    reason_code = "BELOW_FLOOR"
                    reason = f"Proposed price for '{product.id}' is below policy floor."
                else:
                    reason_code = "OVER_DISCOUNT"
                    reason = f"Proposed price for '{product.id}' exceeds max_discount."

            changes.append(
                GuardrailChange(
                    field="unit_price",
                    product_id=product.id,
                    original_value=unit_price,
                    final_value=effective_floor,
                    reason_code=reason_code,
                    reason=reason,
                )
            )
            unit_price = effective_floor
            if final_action == "accept":
                final_action = "counter"

        if unit_price > product.list_price:
            changes.append(
                GuardrailChange(
                    field="unit_price",
                    product_id=product.id,
                    original_value=unit_price,
                    final_value=product.list_price,
                    reason_code="ABOVE_LIST_PRICE",
                    reason=f"Proposed price for '{product.id}' exceeded list_price and was capped.",
                )
            )
            unit_price = product.list_price
            if final_action == "accept":
                final_action = "counter"

        line_total = unit_price * qty
        discount_from_list = (product.list_price - unit_price) * qty
        bundle_floor_total += effective_floor * qty
        bundle_cost_total += product.cost * qty

        checked_items.append(
            CheckedLineItem(
                product_id=product.id,
                name=product.name,
                quantity=qty,
                list_price=product.list_price,
                unit_price=unit_price,
                line_total=line_total,
                discount_from_list_paise=discount_from_list,
            )
        )

    total_paise = sum(ci.line_total for ci in checked_items)

    # Bundle-level invariant check (reject only if no valid sellable items remain).
    if not checked_items or total_paise < bundle_floor_total or total_paise <= bundle_cost_total:
        if final_action != "reject":
            final_action = "reject"
            changes.append(
                GuardrailChange(
                    field="bundle_total",
                    original_value=total_paise,
                    final_value=bundle_floor_total,
                    reason_code="BUNDLE_BELOW_FLOOR",
                    reason="Bundle total does not meet minimum policy floor.",
                )
            )

    if final_action == "reject":
        checked_items = []
        total_paise = 0

    buyer_message = render_buyer_message(
        final_action=final_action,
        items=checked_items,
        total_paise=total_paise,
        products=products,
        changes=changes,
        claimed_scarcity=proposal.claimed_scarcity,
    )
    assert_buyer_message_safe(buyer_message, checked_items, products)

    approved = final_action != "reject"
    reasons = [c.reason for c in changes]

    return GuardrailResult(
        approved=approved,
        final_action=final_action,
        items=checked_items,
        total_paise=total_paise,
        changes=changes,
        reasons=reasons,
        flags=flags,
        buyer_message=buyer_message,
    )
