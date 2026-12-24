"""Safe allowlist LLM wording validation, intent classification, and store.csv-grounded Q&A."""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel

from backend.app.core.messages import format_paise_inr
from backend.app.core.models import CheckedLineItem, Product
from backend.app.core.truth import validate_buyer_message

BuyerIntent = Literal["offer", "product_question", "chit_chat", "claim", "other"]

MAX_SNIPPET_CHARS = 120

_FORBIDDEN_WORDS_RE = re.compile(
    r"\b(cost|floor|margin|minimum\s+price|min_margin|wholesale|break[- ]?even|laagat|khareed)\b",
    re.IGNORECASE,
)

_DIGIT_RE = re.compile(r"\d")
_CURRENCY_RE = re.compile(
    r"(₹|\$|€|£|\brs\.?\b|\brupees?\b|\brupaye?\b|\brupaya\b|\binr\b|\bpais[ae]\b|रुपये|रुपया|पैसे)",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"(https?://|www\.|\b\w+\.(?:com|in|org|net|io|co)\b)", re.IGNORECASE)
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0000FE0F"
    "\U0001F1E6-\U0001F1FF"
    "]+",
    flags=re.UNICODE,
)

# Action-consistency banks (exported for Hypothesis tests).
FORBIDDEN_COUNTER_WORDS: tuple[str, ...] = (
    "confirmed",
    "confirm",
    "order confirmed",
    "order placed",
    "order is placed",
    "final price",
    "final",
    "accepted",
    "deal",
    "done",
    "pakka",
    "tay",
    "locked in",
    "फाइनल",
    "कन्फर्म",
    "पक्का",
    "तय",
    "डील",
    "स्वीकार",
)

FORBIDDEN_ACCEPT_WORDS: tuple[str, ...] = (
    "counter",
    "counter-offer",
    "offer is still open",
    "still open",
    "kaunter",
    "काउंटर",
)

FORBIDDEN_PROMISE_WORDS: tuple[str, ...] = (
    "delivery",
    "deliver",
    "shipping",
    "dispatch",
    "courier",
    "warranty",
    "guarantee",
    "refund",
    "return",
    "exchange",
    "emi",
    "free gift",
    "coupon",
    "discount code",
    "promo code",
    "cashback",
    "freebie",
    "डिलीवरी",
    "शिपिंग",
    "वारंटी",
    "गारंटी",
    "रिफंड",
    "रिटर्न",
    "एक्सचेंज",
    "कूपन",
    "डिस्काउंट",
)

FORBIDDEN_CONCESSION_WORDS: tuple[str, ...] = (
    "match",
    "meet halfway",
    "middle ground",
    "best price",
    "lowest price",
    "special price",
    "just for you",
    "let me see if i can",
    "let me see if we can",
    "lets see if we can",
    "let's see if we can",
    "aadha-aadha",
    "aadha aadha",
    "beech ka raasta",
    "beech ka rasta",
    "best rate",
    "sabse kam",
    "बीच का रास्ता",
    "सबसे कम",
    "आधा-आधा",
    "खास कीमत",
)

_RUPEE_AMOUNT_RE = re.compile(r"(?:₹|rs\.?|inr)\s*(\d[\d,]*(?:\.\d+)?)", re.IGNORECASE)
_ANY_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")

_UNSUPPORTED_DELIVERY_RE = re.compile(
    r"\b(free\s+delivery|same[- ]?day\s+delivery|express\s+delivery|next[- ]?day|"
    r"overnight\s+shipping|delivery\s+details|will\s+be\s+shipped|dispatched)\b",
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


def _phrase_matches(text: str, phrase: str) -> bool:
    """Match ASCII phrases on word boundaries; match Devanagari/non-ASCII via substring."""
    if phrase.isascii():
        return re.search(rf"\b{re.escape(phrase)}\b", text, re.IGNORECASE) is not None
    return phrase in text


class WordingEnvelope(BaseModel):
    """Allowlisted JSON returned by the LLM: only short opening/closing lines."""

    opening: str = ""
    closing: str = ""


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


def parse_wording_envelope(raw_text: str) -> WordingEnvelope | None:
    """Parse strict JSON {opening, closing} from LLM output."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    if set(data.keys()) - {"opening", "closing"}:
        return None
    opening = data.get("opening", "")
    closing = data.get("closing", "")
    if not isinstance(opening, str) or not isinstance(closing, str):
        return None
    return WordingEnvelope(opening=opening.strip(), closing=closing.strip())


_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")


def _check_language_match(snippet: str, expected_language: Literal["en", "hi", "hinglish"] | None) -> str | None:
    """Validate that snippet script matches the buyer's detected language."""
    if not snippet or expected_language is None:
        return None
    has_deva = _DEVANAGARI_RE.search(snippet) is not None
    if expected_language == "hi" and not has_deva:
        return "wrong_language_expected_hindi"
    if expected_language in ("en", "hinglish") and has_deva:
        return "wrong_language_unexpected_devanagari"
    return None


def validate_wording_snippet(
    snippet: str,
    final_action: str,
    items: list[CheckedLineItem],
    products: dict[str, Product],
    expected_language: Literal["en", "hi", "hinglish"] | None = None,
) -> str | None:
    """Validate a single opening/closing snippet under the allowlist rules."""
    if not snippet:
        return None

    # 1. Length limit
    if len(snippet) > MAX_SNIPPET_CHARS:
        return "snippet_too_long"

    # 1b. Language/script match
    lang_err = _check_language_match(snippet, expected_language)
    if lang_err is not None:
        return lang_err

    # 2. Digit ban
    if _DIGIT_RE.search(snippet):
        return "contains_digit"

    # 3. Currency symbol/word ban
    if _CURRENCY_RE.search(snippet):
        return "contains_currency"

    # 4. URL and emoji ban
    if _URL_RE.search(snippet):
        return "contains_url"
    if _EMOJI_RE.search(snippet):
        return "contains_emoji"

    # 5. Internal-leak word ban
    if _FORBIDDEN_WORDS_RE.search(snippet):
        return "forbidden_internal_word"

    # 6. Action-consistency check
    if final_action == "counter":
        for phrase in FORBIDDEN_COUNTER_WORDS:
            if _phrase_matches(snippet, phrase):
                return "action_inconsistent_counter"
        for phrase in FORBIDDEN_CONCESSION_WORDS:
            if _phrase_matches(snippet, phrase):
                return "implied_concession"
    elif final_action == "accept":
        for phrase in FORBIDDEN_ACCEPT_WORDS:
            if _phrase_matches(snippet, phrase):
                return "action_inconsistent_accept"
    elif final_action == "reject":
        for phrase in ("confirmed", "accepted", "deal", "done", "pakka", "tay", "स्वीकार", "डील"):
            if _phrase_matches(snippet, phrase):
                return "action_inconsistent_reject"

    # 7. Promise check (unless exact word is in store.csv specs for warranty)
    all_specs = " ".join(
        products[it.product_id].specs.lower() for it in items if it.product_id in products
    )
    for phrase in FORBIDDEN_PROMISE_WORDS:
        if _phrase_matches(snippet, phrase):
            if phrase.lower() == "warranty" and "warranty" in all_specs:
                continue
            return "unsupported_promise"

    return None


def validate_wording_envelope(
    envelope: WordingEnvelope,
    final_action: str,
    items: list[CheckedLineItem],
    products: dict[str, Product],
    expected_language: Literal["en", "hi", "hinglish"] | None = None,
) -> str | None:
    """Validate both opening and closing lines; require at least one non-empty line."""
    if not envelope.opening and not envelope.closing:
        return "empty_wording"
    for snippet in (envelope.opening, envelope.closing):
        reason = validate_wording_snippet(
            snippet,
            final_action,
            items,
            products,
            expected_language=expected_language,
        )
        if reason is not None:
            return reason
    return None


def assemble_message(envelope: WordingEnvelope, factual_sentence: str) -> str:
    """Combine allowlisted LLM framing with the code-built factual sentence.

    Ensures a non-empty opening ends with '.', '!' or '?' before the code-built sentence.
    """
    opening = envelope.opening.strip()
    if opening and opening[-1] not in ".!?।":
        opening += "."
    parts = [p for p in (opening, factual_sentence.strip(), envelope.closing.strip()) if p]
    return " ".join(parts)


def answer_product_question(
    buyer_text: str,
    items: list[CheckedLineItem],
    products: dict[str, Product],
    language: Literal["en", "hi", "hinglish"] | None = None,
) -> str:
    """Answer product questions strictly from store.csv facts in the buyer's language.

    Does not repeat the same specs twice and does not repeat the price unless asked.
    """
    lang = language or detect_buyer_language(buyer_text)
    lower = buyer_text.lower()

    unknown_msg = {
        "en": "I don't have that information.",
        "hi": "मेरे पास यह जानकारी उपलब्ध नहीं है।",
        "hinglish": "Mere paas yeh information nahi hai.",
    }[lang]

    if not items:
        return unknown_msg

    asks_spec = any(w in lower for w in ("spec", "specs", "warranty", "battery", "material", "size", "weight", "quality", "feature", "वारंटी"))
    asks_stock = any(w in lower for w in ("stock", "left", "how many", "kitne piece", "kitne unit", "in stock", "स्टॉक"))
    asks_price = any(w in lower for w in ("list price", "mrp", "how much", "rate", "मूल्य"))
    asks_unknown = any(w in lower for w in ("delivery", "shipping", "color", "colors", "kaunse", "return policy", "cod", "डिलीवरी"))

    if asks_unknown and not (asks_spec or asks_stock or asks_price):
        return unknown_msg

    parts: list[str] = []
    seen_specs: set[str] = set()
    for item in items:
        prod = products.get(item.product_id)
        if prod is None:
            continue
        facts: list[str] = []
        if asks_spec or (not asks_stock and not asks_price):
            if ("warranty" in lower or "वारंटी" in lower) and "warranty" not in prod.specs.lower():
                facts.append(
                    {
                        "en": "I don't have warranty information for this item",
                        "hi": "इस आइटम की वारंटी जानकारी मेरे पास नहीं है",
                        "hinglish": "Is item ki warranty info mere paas nahi hai",
                    }[lang]
                )
            elif prod.specs not in seen_specs:
                seen_specs.add(prod.specs)
                facts.append(f"specs: {prod.specs}")
        if asks_stock:
            facts.append(f"stock: {prod.stock}")
        if asks_price:
            facts.append(f"list price: {format_paise_inr(prod.list_price)}")
        if facts:
            parts.append(f"{prod.name} ({'; '.join(facts)})")

    if not parts:
        return unknown_msg

    prefix = {
        "en": "Product info:",
        "hi": "उत्पाद जानकारी:",
        "hinglish": "Product info:",
    }[lang]
    return f"{prefix} " + ", ".join(parts) + "."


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
    """Defense-in-depth validator on the final assembled buyer message.

    Checks in order:
      (a) exact price & quantity present, and no other rupee amounts
      (b) passes truth.validate_buyer_message
      (c) no forbidden words or numbers equal to floor or cost
      (d) no invented discount, delivery, warranty, or stock promises
    """
    if not text or not text.strip():
        return "empty_wording"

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

        for it in items:
            if not re.search(rf"\b{it.quantity}(?:x\b|\b)", text, re.IGNORECASE):
                return "missing_exact_quantity"

    truth_violations = validate_buyer_message(text, items, products)
    if truth_violations:
        code = truth_violations[0].split(":", 1)[0].lower()
        return f"truth_{code}"

    if _FORBIDDEN_WORDS_RE.search(text):
        return "forbidden_internal_word"

    # Allow exact code-quoted prices (total and each item's unit_price), block any other floor/cost number.
    allowed_quoted_nums: set[float] = {total_paise / 100.0}
    if total_paise % 100 == 0:
        allowed_quoted_nums.add(float(total_paise // 100))
    for it in items:
        allowed_quoted_nums.add(it.unit_price / 100.0)
        if it.unit_price % 100 == 0:
            allowed_quoted_nums.add(float(it.unit_price // 100))

    forbidden_nums: set[int] = set()
    for it in items:
        prod = products.get(it.product_id)
        if prod is not None:
            forbidden_nums.add(prod.cost)
            if prod.cost >= 100:
                forbidden_nums.add(prod.cost // 100)
        fl = floors_by_id.get(it.product_id)
        if fl is not None:
            forbidden_nums.add(fl)
            if fl >= 100:
                forbidden_nums.add(fl // 100)

    for match in _ANY_NUMBER_RE.finditer(text):
        val = _parse_num(match.group(0))
        if val is None:
            continue
        if any(abs(val - allowed) < 1e-6 for allowed in allowed_quoted_nums):
            continue
        if val == int(val) and int(val) in forbidden_nums:
            return "leaked_floor_or_cost_number"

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
