"""Deterministic invoice generation, sanitization, tax math, and integrity hashing.

Built strictly from public deal data. Never reads or emits cost, margin, or floor.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any

_SCRIPT_TAG_RE = re.compile(r"<script[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"[<>]")
_WS_RE = re.compile(r"\s+")


def sanitize_invoice_text(raw: str | None, max_len: int, default: str = "") -> str:
    """Strip control characters, angle brackets, and script tags; collapse spaces."""
    if not raw:
        return default
    text = _SCRIPT_TAG_RE.sub(" ", raw)
    # Remove ASCII/Unicode control characters (keep normal letters, Devanagari, punctuation).
    cleaned_chars = [
        ch
        for ch in text
        if not unicodedata.category(ch).startswith("C")
    ]
    text = "".join(cleaned_chars)
    text = _TAG_RE.sub("", text)
    text = _WS_RE.sub(" ", text).strip()
    if len(text) > max_len:
        text = text[:max_len].strip()
    return text if text else default


def round_half_up_percent(numerator: int, denominator: int) -> float:
    """Compute (numerator / denominator) * 100 using Fraction, rounded HALF_UP to 2 decimals."""
    if denominator <= 0:
        return 0.0
    frac = Fraction(numerator * 100, denominator)
    dec = Decimal(frac.numerator) / Decimal(frac.denominator)
    rounded = dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(rounded)


def compute_tax_paise(payable_paise: int, tax_percent: float | str | Decimal) -> int:
    """Compute tax in integer paise using Decimal ROUND_HALF_UP."""
    pct = Decimal(str(tax_percent))
    if pct <= 0 or payable_paise <= 0:
        return 0
    raw = (Decimal(payable_paise) * pct) / Decimal(100)
    return int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def canonical_json(data: dict[str, Any]) -> str:
    """Serialize invoice dict canonically with sorted keys for SHA-256 hashing."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_content_hash(data: dict[str, Any]) -> str:
    """Compute SHA-256 hex digest over invoice content excluding content_hash."""
    payload = {k: v for k, v in data.items() if k != "content_hash"}
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def build_invoice_content(
    *,
    invoice_number: str,
    created_at: str,
    deal: dict[str, Any],
    session_id: str,
    rounds: int,
    buyer_name: str,
    buyer_note: str,
    tax_percent: float = 0.0,
) -> dict[str, Any]:
    """Construct the public invoice JSON strictly from public deal fields."""
    quantity = int(deal["quantity"])
    orig_unit = int(deal["original_unit_price_paise"])
    neg_unit = int(deal["negotiated_unit_price_paise"])
    line_total = int(deal["total_paise"])

    subtotal_list = orig_unit * quantity
    total_payable = line_total
    total_discount = max(0, subtotal_list - total_payable)
    discount_per_unit = max(0, orig_unit - neg_unit)
    discount_percent = round_half_up_percent(total_discount, subtotal_list)

    tax_pct_dec = float(Decimal(str(tax_percent)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    tax_amount = compute_tax_paise(total_payable, tax_percent)
    grand_total = total_payable + tax_amount
    if tax_amount == 0 and tax_pct_dec <= 0:
        tax_label = "Prices as negotiated; no tax applied (demo)"
    else:
        pct_str = str(int(tax_pct_dec)) if tax_pct_dec == int(tax_pct_dec) else f"{tax_pct_dec:.2f}"
        tax_label = f"Demo tax ({pct_str}% applied)"

    content: dict[str, Any] = {
        "invoice_number": invoice_number,
        "issued_date": created_at[:10],
        "created_at": created_at,
        "seller": {
            "name": "HaggleGuard Demo Store",
            "note": "Synthetic demo data",
        },
        "buyer": {
            "name": buyer_name,
            "note": buyer_note,
        },
        "reference": {
            "session_id_short": session_id[:8],
            "rounds": int(rounds),
        },
        "items": [
            {
                "product_id": deal["product_id"],
                "product_name": deal["product_name"],
                "quantity": quantity,
                "original_unit_price_paise": orig_unit,
                "negotiated_unit_price_paise": neg_unit,
                "discount_per_unit_paise": discount_per_unit,
                "discount_percent": discount_percent,
                "line_total_paise": line_total,
            }
        ],
        "subtotal_list_paise": subtotal_list,
        "total_discount_paise": total_discount,
        "total_payable_paise": total_payable,
        "you_saved_paise": total_discount,
        "you_saved_percent": discount_percent,
        "tax": {
            "tax_percent": tax_pct_dec,
            "tax_amount_paise": tax_amount,
            "grand_total_paise": grand_total,
            "label": tax_label,
        },
        "footer": "Demo invoice for a simulated negotiation. Not a tax invoice.",
    }
    content["content_hash"] = compute_content_hash(content)
    return content
