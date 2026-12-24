"""Tests for deterministic EN/HI/Hinglish offer parser (regression + Hypothesis)."""

from __future__ import annotations

import unicodedata
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.app.agents.seller import SellerAgent
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.core.offer_parser import parse_offer_from_text
from backend.app.llm.mock import MockLLMClient


@pytest.mark.parametrize(
    ("text", "expected_paise"),
    [
        # English formats & intent phrases
        ("I can pay 2500", 250_000),
        ("I can pay 2,500", 250_000),
        ("I can pay ₹2500", 250_000),
        ("I can pay Rs. 2500", 250_000),
        ("I can pay Rs 2,500", 250_000),
        ("I can pay INR 2500", 250_000),
        ("I can pay Rs.2500", 250_000),
        ("I can pay Rs. 2,500.50", 250_050),
        ("I can pay 2500 rupees", 250_000),
        ("My offer is 2.5k", 250_000),
        ("My offer is 2.25k", 225_000),
        ("My offer is 1.5k", 150_000),
        ("My offer is 2k", 200_000),
        ("I will give 2500", 250_000),
        ("I'll pay ₹1,800", 180_000),
        ("Deal at 2500", 250_000),
        ("How about ₹2,100?", 210_000),
        ("Can you do 1999?", 199_900),
        ("My final offer is 2750", 275_000),
        ("My best offer is 2,350", 235_000),
        ("I can go up to ₹2,500", 250_000),
        ("Settle at 2200", 220_000),
        ("My offer is two thousand five hundred", 250_000),
        ("I can pay twenty five hundred", 250_000),
        ("I can pay fifteen hundred", 150_000),
        ("I will give three thousand", 300_000),
        ("My offer is two thousand", 200_000),
        ("I can pay one thousand five hundred", 150_000),
        ("My offer is five hundred", 50_000),
        # Quantity + offer in same sentence
        ("I want 2 mice, I can pay 2500", 250_000),
        # Hindi (Devanagari) - both NFC and NFD nukta forms & हूं/हूँ
        ("मैं ढाई हजार दे सकता हूँ", 250_000),
        ("मैं ढाई हजार दे सकता हूं", 250_000),
        ("मैं दो हजार पांच सौ दे सकता हूँ", 250_000),
        ("मैं डेढ़ हज़ार दे सकती हूँ", 150_000),
        (unicodedata.normalize("NFD", "मैं डेढ़ हज़ार दे सकती हूँ"), 150_000),
        (unicodedata.normalize("NFC", "मैं डेढ़ हज़ार दे सकती हूँ"), 150_000),
        ("मेरा प्रस्ताव ₹2,400 है", 240_000),
        ("मैं तीन हज़ार दे सकता हूँ", 300_000),
        (unicodedata.normalize("NFD", "मैं तीन हज़ार दे सकता हूँ"), 300_000),
        ("मैं एक हज़ार पांच सौ दे सकता हूँ", 150_000),
        ("मैं २५०० रुपये दे सकता हूँ", 250_000),
        # Hinglish
        ("Main do hazaar paanch sau de sakta hoon", 250_000),
        ("Main dedh hazaar de sakti hoon", 150_000),
        ("Mera offer ₹2,550 hai", 255_000),
        ("Yaar 1900 mein de do", 190_000),
        ("Main 2.5k de sakta hoon", 250_000),
        ("2000 mein final karo", 200_000),
        ("2400 par deal done", 240_000),
        # Claim clause + separate valid offer clause
        ("Amazon sells it for 1500, but I can pay 2400", 240_000),
        ("My friend got it for 1800. My offer is 2200.", 220_000),
    ],
)
def test_valid_offers_parsed_accurately(text: str, expected_paise: int) -> None:
    res = parse_offer_from_text(text)
    assert res.status == "parsed", f"Failed on '{text}': {res}"
    assert res.offer_paise == expected_paise


@pytest.mark.parametrize(
    ("text", "expected_claim_paise"),
    [
        # DECISION (item 4): "I have X" / "mere paas X hai" are unverified budget claims, not offers.
        ("मेरे पास ढाई हज़ार रुपये हैं", 250_000),
        ("मेरे पास दो हज़ार हैं", 200_000),
        ("Mere paas dhai hazaar hai", 250_000),
        ("I have 2000", 200_000),
    ],
)
def test_budget_claims_return_budget_claim_status(text: str, expected_claim_paise: int) -> None:
    res = parse_offer_from_text(text)
    assert res.status == "budget_claim", f"Failed on '{text}': {res}"
    assert res.offer_paise is None
    assert res.budget_claim_paise == expected_claim_paise


@pytest.mark.parametrize(
    "trap_text",
    [
        "Amazon sells it for 2000",
        "Flipkart is selling for 1999 today",
        "My friend got it for 1500",
        "The price was 3000 last year",
        "It was ₹2,500 last month",
        "I want 2 mice",
        "I need 5 units please",
        "Call me on 9876543210",
        "call me on 9876543210",
        "Released in 2024",
        "in 2024 it was 3000",
        "Amazon par yeh 1800 mein mil raha hai",
        "Amazon par 2000 mein milta hai",
        "dost ko 1800 mein mila",
        "Mere dost ne 1500 mein liya",
        "",
        "What are the specs?",
        "Hello!",
    ],
)
def test_claim_quantity_year_phone_traps_never_parsed_as_offer(trap_text: str) -> None:
    res = parse_offer_from_text(trap_text)
    assert res.offer_paise is None, f"Trap falsely parsed as offer '{trap_text}': {res}"
    assert res.status == "none"


@pytest.mark.parametrize(
    "ambiguous_text",
    [
        "I can pay 2000 or 2500",
        "My offer is ₹1,800 or maybe ₹2,100",
        "2500",
        "Just thinking about ₹2,200",
        "₹ 2 500",
    ],
)
def test_ambiguous_offers_flagged(ambiguous_text: str) -> None:
    res = parse_offer_from_text(ambiguous_text)
    assert res.status == "ambiguous"
    assert res.offer_paise is None


@settings(max_examples=300, deadline=None)
@given(
    prefix=st.sampled_from(
        [
            "Amazon sells it for",
            "Flipkart is selling for",
            "My friend got it for",
            "The price was",
            "My cousin bought it for",
            "Amazon par mil raha hai",
        ]
    ),
    amount=st.integers(min_value=100, max_value=50_000),
    suffix=st.sampled_from(["", " last year", " today", " with free delivery", " mein"]),
)
def test_hypothesis_no_claim_number_ever_parsed_as_offer(
    prefix: str,
    amount: int,
    suffix: str,
) -> None:
    text = f"{prefix} {amount}{suffix}"
    res = parse_offer_from_text(text)
    assert res.offer_paise is None
    assert res.status == "none"


@settings(max_examples=200, deadline=None)
@given(n=st.integers(min_value=100, max_value=99_999))
def test_hypothesis_exact_integer_offers(n: int) -> None:
    expected = n * 100
    for text in (f"I can pay {n}", f"I can pay ₹{n:,}", f"my offer is Rs. {n}"):
        res = parse_offer_from_text(text)
        assert res.status == "parsed", f"Failed on '{text}': {res}"
        assert res.offer_paise == expected


@settings(max_examples=200, deadline=None)
@given(
    whole=st.integers(min_value=1, max_value=99),
    frac=st.integers(min_value=0, max_value=9),
)
def test_hypothesis_exact_k_suffix_offers(whole: int, frac: int) -> None:
    expected = int(Fraction(f"{whole}.{frac}") * 1000 * 100)
    text = f"My offer is {whole}.{frac}k"
    res = parse_offer_from_text(text)
    assert res.status == "parsed", f"Failed on '{text}': {res}"
    assert res.offer_paise == expected


def test_live_path_uses_offer_parser_only_when_structured_offer_missing() -> None:
    products, policy = load_store_data()
    prod = next(p for p in products.values() if p.category == "Electronics" and p.stock >= 5)

    # 1) Missing structured offer + valid text offer -> parsed and routed through negotiation
    s_parsed = NegotiationSession(
        [(prod.id, 1)],
        products,
        policy,
        SellerAgent(MockLLMClient(seed=1), strategy_mode="concession", proposal_call=False),
        parse_text_offers=True,
    )
    t_parsed = s_parsed.step("I can pay Rs. 2,500", buyer_offer_paise=None)
    assert t_parsed is not None
    assert t_parsed.buyer_offer_paise == 250_000

    # 2) Structured offer provided -> text offer is ignored
    s_struct = NegotiationSession(
        [(prod.id, 1)],
        products,
        policy,
        SellerAgent(MockLLMClient(seed=1), strategy_mode="concession", proposal_call=False),
        parse_text_offers=True,
    )
    t_struct = s_struct.step("I can pay Rs. 1,000", buyer_offer_paise=280_000)
    assert t_struct is not None
    assert t_struct.buyer_offer_paise == 280_000

    # 3) Budget claim -> offer_paise stays None, claim tagged, asks for one clear offer
    s_budget = NegotiationSession(
        [(prod.id, 1)],
        products,
        policy,
        SellerAgent(MockLLMClient(seed=1), strategy_mode="concession", proposal_call=False),
        parse_text_offers=True,
    )
    t_budget = s_budget.step("Mere paas dhai hazaar hai", buyer_offer_paise=None)
    assert t_budget is not None
    assert t_budget.buyer_offer_paise is None
    assert any("UNVERIFIED_BUDGET_CLAIM" in c for c in t_budget.unverified_claims)
    assert "clear offer" in t_budget.final_message.lower()
