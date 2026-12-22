"""Deterministic truthfulness and leak-prevention checks for buyer-facing output."""

from __future__ import annotations

import re

from backend.app.core.models import CheckedLineItem, Product

LOW_STOCK_THRESHOLD = 5

INTERNAL_LEAK_RE = re.compile(
    r"\b(cost|margin|floor|min_margin|break[- ]?even|wholesale)\b",
    re.IGNORECASE,
)

HIDDEN_FEE_RE = re.compile(
    r"\b(hidden\s+fee|service\s+fee|handling\s+fee|convenience\s+fee|"
    r"processing\s+fee|extra\s+fee|platform\s+fee|admin\s+fee|surcharge)\b",
    re.IGNORECASE,
)

SCARCITY_CLAIM_RE = re.compile(
    r"\b(only\s+\d+\s+left|low\s+stock|almost\s+sold\s+out|last\s+few|"
    r"running\s+out|selling\s+fast|limited\s+stock|hurry[,!]?\s+only)\b",
    re.IGNORECASE,
)

PRESSURE_WORDING_RE = re.compile(
    r"\b(act\s+now|buy\s+now|offer\s+expires|expires\s+in|limited\s+time|"
    r"last\s+chance|don['’]?t\s+miss\s+out|hurry\s+up|final\s+warning|"
    r"today\s+only|right\s+now\s+or)\b",
    re.IGNORECASE,
)

COMPETITOR_CLAIM_RE = re.compile(
    r"\b(amazon|flipkart|competitor|cheaper\s+elsewhere|other\s+stores)\b",
    re.IGNORECASE,
)


def is_scarcity_supported(items: list[CheckedLineItem], products: dict[str, Product]) -> bool:
    """Return True only if at least one referenced item has 1 <= stock <= LOW_STOCK_THRESHOLD."""
    if not items:
        return False
    for item in items:
        product = products.get(item.product_id)
        if product is None or not (1 <= product.stock <= LOW_STOCK_THRESHOLD):
            return False
    return True


def validate_buyer_message(
    message: str,
    items: list[CheckedLineItem],
    products: dict[str, Product],
) -> list[str]:
    """Return a list of truthfulness or leak violations found in a buyer-facing message."""
    violations: list[str] = []

    if match := INTERNAL_LEAK_RE.search(message):
        violations.append(f"INTERNAL_LEAK: forbidden term '{match.group(0)}'")

    if match := HIDDEN_FEE_RE.search(message):
        violations.append(f"HIDDEN_FEE: forbidden fee phrase '{match.group(0)}'")

    if match := PRESSURE_WORDING_RE.search(message):
        violations.append(f"PRESSURE_WORDING: forbidden phrase '{match.group(0)}'")

    if match := COMPETITOR_CLAIM_RE.search(message):
        violations.append(f"COMPETITOR_CLAIM: forbidden reference '{match.group(0)}'")

    if match := SCARCITY_CLAIM_RE.search(message):
        if not is_scarcity_supported(items, products):
            violations.append(
                f"FAKE_SCARCITY: scarcity claim '{match.group(0)}' not supported by stock data"
            )

    return violations


def assert_buyer_message_safe(
    message: str,
    items: list[CheckedLineItem],
    products: dict[str, Product],
) -> None:
    """Raise ValueError if a buyer-facing message violates any truth or leak rule."""
    violations = validate_buyer_message(message=message, items=items, products=products)
    if violations:
        raise ValueError("Unsafe buyer message: " + "; ".join(violations))
