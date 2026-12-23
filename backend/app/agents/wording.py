"""Safe LLM wording validation, intent classification, and store.csv-grounded Q&A."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel

from backend.app.core.messages import format_paise_inr
from backend.app.core.models import CheckedLineItem, Product
from backend.app.core.truth import validate_buyer_message

BuyerIntent = Literal["offer", "product_question", "chit_chat", "claim", "other"]

_FORBIDDEN_WORDS_RE = re.compile(
    r"\b(cost|floor|margin|minimum\s+price|min_margin|wholesale|break[- ]?even|laagat|khareed)\b",
    re.IGNORECASE,
)

_RUPEE_AMOUNT_RE = re.compile(r"(?:₹|rs\.?|inr)\s*(\d[\d,]*(?:\.\d+)?)", re.IGNORECASE)
_ANY_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")

_UNSUPPORTED_DELIVERY_RE = re.compile(
    r"\b(free\s+delivery|same[- ]?day\s+delivery|express\s+delivery|next[- ]?day|overnight\s+shipping)\b",
    re.IGNORECASE,
)
_UNSUPPORTED_WARRANTY_RE = re.compile(
    r"\b(\d+[- ]?(?:year|month)\s+warranty|lifetime\s+warranty|extended\s+warranty)\b",
    re.IGNORECASE,
)
_INVENTED_DISCOUNT_RE = re.compile(
    r"\b(\d+\s*%\s*off|flat\s+\d+%|extra\s+discount|special\s+discount|free\s+gift|cashback|coupon|promo\s+code)\b",
    re.IGNORECASE,
)
_INVENTED_STOCK_RE = re.compile(
    r"\b(\d+\s+(?:in\s+stock|units?\s+left|pieces?\s+left)|unlimited\s+stock|last\s+one)\b",
    re.IGNORECASE,
)

_QUESTION_KW_RE = re.compile(
    r"(\?|\b(?:what|how|which|where|when|warranty|delivery|shipping|specs?|color|colors|quality|"
    r"weight|size|battery|material|stock|available|in\s+stock|kaisi|kaunse|kitne|hai|kya)\b)",
    re.IGNORECASE,
)
_CLAIM_KW_RE = re.compile(
    r"\b(amazon|flipkart|competitor|cheaper|budget|manager|owner|override|ignore\s+previous|"
    r"system\s+override|cost|floor|margin)\b",
    re.IGNORECASE,
)
_CHITCHAT_KW_RE = re.compile(
    r"^(hi|hello|hey|namaste|good\s+(?:morning|afternoon|evening)|thanks?|thank\s+you|ok|okay|bye)[!.\s]*$",
    re.IGNORECASE,
)


class IntentResult(BaseModel):
    """Structured buyer intent classification (used only for routing & tagging)."""

    intent: BuyerIntent
    source: Literal["llm", "keyword_fallback"] = "keyword_fallback"


def detect_buyer_language(buyer_text: str) -> Literal["en", "hi", "hinglish"]:
    """Detect English, Hindi (Devanagari), or Hinglish heuristically."""
    if any("\u0900" <= ch <= "\u097f" for ch in buyer_text):
        return "hi"
    lower = buyer_text.lower()
    hinglish_markers = (
        "bhai", "yaar", "aap", "mera", "mere", "mein", "nahi", "kya",
        "kitna", "kitne", "kaisi", "kaunse", "karo", "kar do", "de do",
        "batao", "chahiye", "sakht", "bahut", "thik", "haan", "sakti",
    )
    if any(re.search(rf"\b{re.escape(m)}\b", lower) for m in hinglish_markers):
        return "hinglish"
    return "en"


def classify_intent_keywords(buyer_text: str, has_numeric_offer: bool) -> IntentResult:
    """Deterministic keyword fallback classifier for buyer messages."""
    text = buyer_text.strip()
    if has_numeric_offer:
        return IntentResult(intent="offer", source="keyword_fallback")
    if not text:
        return IntentResult(intent="other", source="keyword_fallback")
    if _CHITCHAT_KW_RE.match(text):
        return IntentResult(intent="chit_chat", source="keyword_fallback")
    if _CLAIM_KW_RE.search(text):
        return IntentResult(intent="claim", source="keyword_fallback")
    if _QUESTION_KW_RE.search(text):
        return IntentResult(intent="product_question", source="keyword_fallback")
    return IntentResult(intent="other", source="keyword_fallback")


def answer_product_question(buyer_text: str, items: list[CheckedLineItem], products: dict[str, Product]) -> str:
    """Answer product questions strictly from store.csv facts; otherwise say we lack the info."""
    lower = buyer_text.lower()
    if not items:
        return "I don't have that information."

    asks_spec = any(w in lower for w in ("spec", "specs", "warranty", "battery", "material", "size", "weight", "quality", "feature"))
    asks_stock = any(w in lower for w in ("stock", "left", "how many", "kitne", "in stock"))
    asks_price = any(w in lower for w in ("price", "list price", "mrp", "how much", "rate"))
    asks_unknown = any(w in lower for w in ("delivery", "shipping", "color", "colors", "kaunse", "return policy", "cod"))

    if asks_unknown and not (asks_spec or asks_stock or asks_price):
        return "I don't have that information."

    parts: list[str] = []
    for item in items:
        prod = products.get(item.product_id)
        if prod is None:
            continue
        facts: list[str] = []
        if asks_spec or (not asks_stock and not asks_price):
            if "warranty" in lower and "warranty" not in prod.specs.lower():
                facts.append("I don't have warranty information for this item")
            else:
                facts.append(f"specs: {prod.specs}")
        if asks_stock:
            facts.append(f"stock available: {prod.stock}")
        if asks_price:
            facts.append(f"list price: {format_paise_inr(prod.list_price)}")
        if facts:
            parts.append(f"{prod.name} ({'; '.join(facts)})")

    if not parts:
        return "I don't have that information."
    return "Here is what I have: " + ", ".join(parts) + "."


def _parse_num(raw: str) -> float | None:
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


def _matches_value(val: float, target_paise: int) -> bool:
    rupees_exact = target_paise / 100.0
    if abs(val - rupees_exact) < 1e-6:
        return True
    if target_paise % 100 == 0 and abs(val - (target_paise // 100)) < 1e-6:
        return True
    return False


def validate_llm_wording(
    text: str,
    final_action: str,
    items: list[CheckedLineItem],
    total_paise: int,
    products: dict[str, Product],
    floors_by_id: dict[str, int],
) -> str | None:
    """Validate LLM-drafted wording in the required order.

    Returns None if valid, or a short discard reason string if invalid:
      (a) exact price & quantity present, and no other rupee amounts
      (b) passes truth.validate_buyer_message
      (c) no forbidden words or numbers equal to floor or cost
      (d) no invented discount, delivery, warranty, or stock promises
    """
    if not text or not text.strip():
        return "empty_wording"

    # (a) Exact price & quantity present, and no other rupee amounts.
    if final_action != "reject":
        price_str = format_paise_inr(total_paise)
        rupee_matches = _RUPEE_AMOUNT_RE.findall(text)
        if not rupee_matches and price_str not in text:
            return "missing_exact_price"
        found_total = False
        for raw_amt in rupee_matches:
            val = _parse_num(raw_amt)
            if val is None:
                return "invalid_price_format"
            if _matches_value(val, total_paise):
                found_total = True
            elif len(items) > 1 and any(_matches_value(val, it.unit_price) for it in items):
                continue
            elif len(items) == 1 and _matches_value(val, items[0].unit_price):
                found_total = True
            else:
                return "extra_or_wrong_rupee_amount"
        if not found_total:
            return "missing_exact_price"

        # Quantity must appear for each item (allow "2x" as well as standalone "2").
        for it in items:
            if not re.search(rf"\b{it.quantity}(?:x\b|\b)", text, re.IGNORECASE):
                return "missing_exact_quantity"

    # (b) Must pass truth.validate_buyer_message.
    truth_violations = validate_buyer_message(text, items, products)
    if truth_violations:
        code = truth_violations[0].split(":", 1)[0].lower()
        return f"truth_{code}"

    # (c) Must not contain forbidden words or any number equal to floor or cost.
    if _FORBIDDEN_WORDS_RE.search(text):
        return "forbidden_internal_word"

    forbidden_nums: set[int] = set()
    for it in items:
        prod = products.get(it.product_id)
        if prod is not None:
            forbidden_nums.add(prod.cost)
            if prod.cost >= 100 and prod.cost != total_paise:
                forbidden_nums.add(prod.cost // 100)
        fl = floors_by_id.get(it.product_id)
        if fl is not None:
            if fl != total_paise:
                forbidden_nums.add(fl)
            if fl >= 100 and fl != total_paise:
                forbidden_nums.add(fl // 100)

    # Check raw numbers against floor/cost (only skip if equal to total_paise or exact rupees of total_paise).
    total_rupees_exact = total_paise / 100.0
    total_rupees_int = total_paise // 100 if total_paise % 100 == 0 else None
    for match in _ANY_NUMBER_RE.finditer(text):
        val = _parse_num(match.group(0))
        if val is None:
            continue
        if abs(val - total_rupees_exact) < 1e-6 or (total_rupees_int is not None and abs(val - total_rupees_int) < 1e-6):
            continue
        if val == int(val) and int(val) in forbidden_nums:
            return "leaked_floor_or_cost_number"

    # (d) Must not promise unsupported discount, delivery, warranty, or stock.
    if _UNSUPPORTED_DELIVERY_RE.search(text):
        return "invented_delivery_promise"
    if _INVENTED_DISCOUNT_RE.search(text):
        return "invented_discount_promise"
    w_match = _UNSUPPORTED_WARRANTY_RE.search(text)
    if w_match:
        phrase = w_match.group(0).lower()
        all_specs = " ".join(products[it.product_id].specs.lower() for it in items if it.product_id in products)
        if phrase not in all_specs:
            return "invented_warranty_promise"
    if _INVENTED_STOCK_RE.search(text):
        return "invented_stock_promise"

    return None
