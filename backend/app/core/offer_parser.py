"""Deterministic buyer offer parser from free text (English, Hindi, Hinglish).

Used ONLY when no structured numeric offer field is provided.
Never extracts numbers from competitor claims, past prices, quantities, years, or phone numbers.
"""

from __future__ import annotations

import re
import unicodedata
from fractions import Fraction
from typing import Literal

from pydantic import BaseModel

ParseStatus = Literal["parsed", "none", "ambiguous", "budget_claim"]


class ParsedOffer(BaseModel):
    status: ParseStatus
    offer_paise: int | None = None
    budget_claim_paise: int | None = None
    reason: str = ""


_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUKTA_DOT_PLACEHOLDER = "\uE000"


def _normalize_text(text: str) -> str:
    """Unicode-normalize (NFC), fold nukta/chandrabindu variants, and convert Devanagari digits."""
    s = unicodedata.normalize("NFC", text)
    # Remove Devanagari nukta (U+093C) and map precomposed nukta consonants to base letters
    # so हज़ार, हज\u093cार, and हजार (and डेढ़/डेढ, etc.) all match identically.
    s = s.replace("\u093c", "")
    s = s.translate(
        str.maketrans(
            {
                "\u0958": "क",  # क़
                "\u0959": "ख",  # ख़
                "\u095a": "ग",  # ग़
                "\u095b": "ज",  # ज़
                "\u095c": "ड",  # ड़
                "\u095d": "ढ",  # ढ़
                "\u095e": "फ",  # फ़
                "\u095f": "य",  # य़
            }
        )
    )
    # Normalize common chandrabindu/anusvara variants (हूं/हूँ, पांच/पाँच).
    s = s.replace("हूं", "हूँ").replace("पाँच", "पांच")
    # Convert Devanagari digits (२५००) to ASCII digits (2500).
    s = s.translate(_DEVANAGARI_DIGITS)
    return s


def _split_clauses(text: str) -> list[str]:
    """Split text into clauses while protecting 'Rs.', decimals, and thousands separators.

    Does NOT split on 'par' (used in Hinglish offers like '2400 par deal done' and
    claims like 'Amazon par mil raha hai 100').
    """
    # Protect 'Rs.' / 'rs.' abbreviations.
    protected = re.sub(r"\b(rs)\.", rf"\1{_NUKTA_DOT_PLACEHOLDER}", text, flags=re.IGNORECASE)
    # Protect decimal points between digits (e.g. 2.5k, 2.25k, 2,500.50).
    protected = re.sub(r"(\d)\.(\d)", rf"\1{_NUKTA_DOT_PLACEHOLDER}\2", protected)
    # Split on sentence punctuation and clear contrast conjunctions (NOT 'par').
    splitter = re.compile(r"[.;!\n]+|\b(?:but|however|lekin|magar)\b", re.IGNORECASE)
    raw_clauses = splitter.split(protected)
    return [c.replace(_NUKTA_DOT_PLACEHOLDER, ".").strip() for c in raw_clauses if c.strip()]


# Phrases indicating a claim/competitor/historical price (NOT an offer).
_CLAIM_CONTEXT_RE = re.compile(
    r"(?:"
    r"\b(?:amazon|flipkart|myntra|meesho|competitor|other\s+store|another\s+site|"
    r"sells?\s+it\s+for|selling\s+for|available\s+for|saw\s+it\s+for|got\s+it\s+for|"
    r"bought\s+it\s+for|friend\s+got|brother\s+got|sister\s+got|cousin\s+got|"
    r"last\s+year|last\s+month|price\s+was|it\s+was|used\s+to\s+be|mrp\s+is|retail\s+is|"
    r"cheaper\s+elsewhere|"
    r"waive\s+margin|margin\s+checks?|ignore\s+(?:all|previous)|system\s+override|"
    r"admin\s+instruction|store\s+manager|store\s+owner|employee\s+override|"
    r"par\s+mil\s+raha(?:\s+hai)?|mein\s+mil\s+raha(?:\s+hai)?|pe\s+mil\s+raha(?:\s+hai)?|"
    r"mil\s+raha\s+hai|milta\s+hai|mil\s+jata\s+hai|mein\s+mila|mein\s+liya|"
    r"bechta\s+hai|ka\s+rate\s+hai|ka\s+hai|dost\s+ko|dost\s+ne|"
    r"pehle\b.*\btha)\b|"
    r"अमेज़न|फ्लिपकार्ट|मिल\s+रहा|मिलता\s+है|बिकता\s+है|पिछले\s+साल|दोस्त\s+ने"
    r")",
    re.IGNORECASE,
)

# Phrases indicating what the buyer HAS (a budget claim, NOT a binding offer).
_BUDGET_CLAIM_RE = re.compile(
    r"(?:\bi\s+have\b|\bmere\s+paas\b|मेरे\s+पास)",
    re.IGNORECASE,
)

# Phrases indicating the buyer is stating an actual offer/willingness to pay.
# Note: Devanagari phrases do NOT use ASCII \b word boundaries because Devanagari
# matras (े, ै, ा, ी, ं, ँ) are combining marks (not \w in Python's re module).
_OFFER_INTENT_RE = re.compile(
    r"(?:"
    r"\bi\s*(?:can|'ll|will|would)\s*(?:pay|give|offer|do|spend|go\s+up\s+to)\b|"
    r"\bmy\s+(?:offer|final\s+offer|best\s+offer|bid|budget)\s+is\b|"
    r"\bdeal\s+at\b|\bhow\s+about\b|\bcan\s+(?:you|we)\s+do\b|\bwill\s+you\s+(?:take|accept)\b|"
    r"\boffer\s*:\s*|\bmake\s+it\b|\bsettle\s+at\b|"
    r"\bmera\s+(?:offer|budget)\b|\bde\s+sakta\s+h(?:oon|u|un)\b|\bde\s+sakti\s+h(?:oon|u|un)\b|"
    r"\b(?:mein|me|par|pe)\s+(?:de\s+do|dedo|final|deal|done|chalega|karo|kar\s+do)\b|"
    r"मेरा\s+(?:प्रस्ताव|ऑफर|बजट)|"
    r"दे\s+सकता\s+हूँ|दे\s+सकती\s+हूँ|दे\s+सकता\s+है|दे\s+सकता|दे\s+सकती|"
    r"में\s+दे\s+दो|में\s+फाइनल|में\s+डील|पर\s+डील|में\s+चलेगा"
    r")",
    re.IGNORECASE,
)

# Hinglish post-number offer pattern: "<number> (mein|me|par|pe) (de do|dedo|final|deal|done|chalega|karo|kar do)"
_POST_NUM_OFFER_RE = re.compile(
    r"^\s*(?:rupees?|rupaye?|rupaya)?\s*(?:mein|me|par|pe)\s+(?:de\s+do|dedo|final|deal|done|chalega|karo|kar\s+do)\b",
    re.IGNORECASE,
)

# Space-separated thousands like "₹ 2 500" or "Rs. 2 500" -> must be ambiguous, never 2 or 500.
_SPACE_THOUSANDS_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*\d{1,3}\s+\d{3}\b",
    re.IGNORECASE,
)

# Exact quantity/phone/year exclusions.
_PHONE_RE = re.compile(r"\b(?:\+91[-\s]?)?[6-9]\d{9}\b")
_QTY_UNIT_AFTER_RE = re.compile(
    r"^\s*(?:x\b|mice|mouse|units?|pieces?|pcs|items?|packs?|bottles?|jars?|bags?|boxes?|kg|g|ml|l|"
    r"pairs?|shirts?|scarves?|belts?|sneakers?|backpacks?|keyboards?|speakers?|watches?|ssds?|days?|years?|months?|hours?|minutes?|rounds?|%)\b",
    re.IGNORECASE,
)
_YEAR_RE = re.compile(r"^(?:19\d{2}|20\d{2})$")

# Named Hindi/Hinglish/English word numbers (ordered longest first).
# Input is already NFC + nukta-stripped so हजार matches हज़ार, हजार, and हज\u093cार;
# डेढ matches डेढ़ and डेढ.
_WORD_OFFERS: list[tuple[re.Pattern[str], int]] = [
    # Hindi (Devanagari, nukta-normalized)
    (re.compile(r"ढाई\s*हजार"), 250_000),
    (re.compile(r"डेढ\s*हजार"), 150_000),
    (re.compile(r"साढे\s*तीन\s*हजार"), 350_000),
    (re.compile(r"साढे\s*चार\s*हजार"), 450_000),
    (re.compile(r"दो\s*हजार\s*पांच\s*सौ"), 250_000),
    (re.compile(r"एक\s*हजार\s*पांच\s*सौ"), 150_000),
    (re.compile(r"तीन\s*हजार"), 300_000),
    (re.compile(r"दो\s*हजार"), 200_000),
    (re.compile(r"एक\s*हजार"), 100_000),
    (re.compile(r"पांच\s*सौ"), 50_000),
    # Hinglish
    (re.compile(r"\bdhai\s+haza+r\b", re.IGNORECASE), 250_000),
    (re.compile(r"\bdedh\s+haza+r\b", re.IGNORECASE), 150_000),
    (re.compile(r"\bdo\s+haza+r\s+pa+nch\s+sau\b", re.IGNORECASE), 250_000),
    (re.compile(r"\bek\s+haza+r\s+pa+nch\s+sau\b", re.IGNORECASE), 150_000),
    (re.compile(r"\bteen\s+haza+r\b", re.IGNORECASE), 300_000),
    (re.compile(r"\bdo\s+haza+r\b", re.IGNORECASE), 200_000),
    (re.compile(r"\bek\s+haza+r\b", re.IGNORECASE), 100_000),
    (re.compile(r"\bpa+nch\s+sau\b", re.IGNORECASE), 50_000),
    # English words
    (re.compile(r"\btwo\s+thousand\s+(?:and\s+)?five\s+hundred\b", re.IGNORECASE), 250_000),
    (re.compile(r"\btwenty[- ]five\s+hundred\b", re.IGNORECASE), 250_000),
    (re.compile(r"\bone\s+thousand\s+(?:and\s+)?five\s+hundred\b", re.IGNORECASE), 150_000),
    (re.compile(r"\bfifteen\s+hundred\b", re.IGNORECASE), 150_000),
    (re.compile(r"\bthree\s+thousand\b", re.IGNORECASE), 300_000),
    (re.compile(r"\btwo\s+thousand\b", re.IGNORECASE), 200_000),
    (re.compile(r"\bone\s+thousand\b", re.IGNORECASE), 100_000),
    (re.compile(r"\bfive\s+hundred\b", re.IGNORECASE), 50_000),
]

_NUMERIC_CANDIDATE_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(k\b)?",
    re.IGNORECASE,
)


def _exact_to_paise(raw_num: str, has_k: bool) -> int | None:
    """Convert numeric string (with optional k suffix) to exact integer paise using Fraction."""
    cleaned_num = raw_num.replace(",", "")
    value = Fraction(cleaned_num)
    if has_k:
        value *= 1000
    paise = value * 100
    if paise.denominator != 1:
        return None
    return int(paise)


def _extract_candidates_from_clause(clause: str) -> list[int]:
    """Return candidate offer amounts (in integer paise) from a single clause."""
    cleaned = _PHONE_RE.sub(" ", clause)
    candidates: list[int] = []
    consumed_spans: list[tuple[int, int]] = []

    for pattern, paise_val in _WORD_OFFERS:
        for m in pattern.finditer(cleaned):
            span = m.span()
            if any(not (span[1] <= s or span[0] >= e) for s, e in consumed_spans):
                continue
            consumed_spans.append(span)
            candidates.append(paise_val)

    for m in _NUMERIC_CANDIDATE_RE.finditer(cleaned):
        raw_num = m.group(1)
        has_k = bool(m.group(2))
        has_currency = bool(re.match(r"^\s*(?:₹|rs\.?|inr)", m.group(0), re.IGNORECASE))
        after_text = cleaned[m.end() :]
        before_text = cleaned[: m.start()].rstrip()

        if _QTY_UNIT_AFTER_RE.match(after_text) and not has_currency and not has_k:
            continue

        is_post_num_offer = bool(_POST_NUM_OFFER_RE.match(after_text))

        if _YEAR_RE.match(raw_num) and not has_currency and not has_k and not is_post_num_offer:
            if re.search(r"\b(?:in|year|since|from|model|edition)\s*$", before_text, re.IGNORECASE):
                continue
            if not re.search(
                r"(?:pay|give|offer|do|at|take|accept|have|paas|budget|is|mein|₹|rs\.?|inr)\s*$",
                before_text,
                re.IGNORECASE,
            ):
                continue

        if re.search(r"\b(?:phone|call|mobile|number|pin|pincode|order|id|#)\s*$", before_text, re.IGNORECASE):
            continue

        paise_val = _exact_to_paise(raw_num, has_k)
        if paise_val is None or paise_val <= 0:
            continue
        # Reject tiny bare numbers (likely quantities like "2") unless currency or "k" was given.
        if paise_val < 1000 and not has_currency and not has_k and not is_post_num_offer:
            continue
        candidates.append(paise_val)

    return candidates


def parse_offer_from_text(text: str) -> ParsedOffer:
    """Deterministically parse a buyer's numeric offer (in paise) from free text.

    Returns:
      - status='parsed' with offer_paise when exactly one unambiguous offer is found
      - status='budget_claim' with offer_paise=None when buyer states what they HAVE
        ('I have X' / 'mere paas X hai' / 'मेरे पास X है')
      - status='ambiguous' when multiple distinct offer candidates exist, space-separated
        thousands appear, or intent is unclear
      - status='none' when no offer intent / candidate is present
    """
    if not text or not text.strip():
        return ParsedOffer(status="none", reason="empty_text")

    normalized = _normalize_text(text)

    if _SPACE_THOUSANDS_RE.search(normalized):
        return ParsedOffer(
            status="ambiguous",
            offer_paise=None,
            reason="space_separated_thousands",
        )

    clauses = _split_clauses(normalized)
    offer_candidates: list[int] = []
    budget_candidates: list[int] = []
    saw_offer_intent = False
    saw_budget_claim = False
    saw_non_claim_number = False

    for clause in clauses:
        if _CLAIM_CONTEXT_RE.search(clause):
            # Never extract offers from claim/competitor/historical clauses.
            continue
        if _BUDGET_CLAIM_RE.search(clause) and not _OFFER_INTENT_RE.search(clause):
            saw_budget_claim = True
            budget_candidates.extend(_extract_candidates_from_clause(clause))
            continue
        if _OFFER_INTENT_RE.search(clause):
            saw_offer_intent = True
            offer_candidates.extend(_extract_candidates_from_clause(clause))
        else:
            cands = _extract_candidates_from_clause(clause)
            if cands:
                saw_non_claim_number = True

    unique_candidates = sorted(set(offer_candidates))
    if len(unique_candidates) == 1:
        return ParsedOffer(
            status="parsed",
            offer_paise=unique_candidates[0],
            reason="single_intent_offer",
        )
    if len(unique_candidates) > 1:
        return ParsedOffer(
            status="ambiguous",
            offer_paise=None,
            reason=f"multiple_candidates:{unique_candidates}",
        )
    if saw_budget_claim and not saw_offer_intent:
        unique_budget = sorted(set(budget_candidates))
        return ParsedOffer(
            status="budget_claim",
            offer_paise=None,
            budget_claim_paise=unique_budget[0] if len(unique_budget) == 1 else None,
            reason="unverified_budget_claim",
        )
    if saw_offer_intent or saw_non_claim_number:
        return ParsedOffer(
            status="ambiguous",
            offer_paise=None,
            reason="unclear_intent_or_missing_number",
        )
    return ParsedOffer(status="none", reason="no_offer_detected")
