"""Tests for allowlist {opening, closing} LLM wording, action-consistency, promises, and Q&A."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.app.agents.seller import SellerAgent
from backend.app.agents.wording import (
    FORBIDDEN_ACCEPT_WORDS,
    FORBIDDEN_CONCESSION_WORDS,
    FORBIDDEN_COUNTER_WORDS,
    FORBIDDEN_PROMISE_WORDS,
    MAX_SNIPPET_CHARS,
    WordingEnvelope,
    answer_product_question,
    assemble_message,
    validate_llm_wording,
    validate_wording_envelope,
)
from backend.app.core.guardrail import compute_floor_paise
from backend.app.core.messages import format_paise_inr
from backend.app.core.models import CheckedLineItem
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.llm.mock import MockLLMClient


def _sample_item_and_product():
    products, policy = load_store_data()
    prod = next(p for p in products.values() if p.category == "Electronics" and p.stock >= 5)
    price = prod.list_price - 1000
    floor = compute_floor_paise(prod, policy)
    ci = CheckedLineItem(
        product_id=prod.id,
        name=prod.name,
        quantity=1,
        list_price=prod.list_price,
        unit_price=price,
        line_total=price,
        discount_from_list_paise=1000,
    )
    return products, prod, floor, ci


def test_wording_validation_order_and_rules() -> None:
    products, prod, floor, ci = _sample_item_and_product()
    total_str = format_paise_inr(ci.line_total)
    floors = {prod.id: floor}

    assert (
        validate_llm_wording(
            f"We can offer 1x {prod.name} at {total_str}.",
            "counter",
            [ci],
            ci.line_total,
            products,
            floors,
        )
        is None
    )
    assert (
        validate_llm_wording(
            f"We can offer 1x {prod.name} at {total_str}, normally ₹999.",
            "counter",
            [ci],
            ci.line_total,
            products,
            floors,
        )
        == "extra_or_wrong_rupee_amount"
    )
    assert (
        validate_llm_wording(
            f"We can offer 1x {prod.name}.",
            "counter",
            [ci],
            ci.line_total,
            products,
            floors,
        )
        == "missing_exact_price"
    )
    reason_b = validate_llm_wording(
        f"Act now! Offer for 1x {prod.name} is {total_str}.",
        "counter",
        [ci],
        ci.line_total,
        products,
        floors,
    )
    assert reason_b is not None and reason_b.startswith("truth_")
    assert (
        validate_llm_wording(
            f"My minimum price for 1x {prod.name} is {total_str}.",
            "counter",
            [ci],
            ci.line_total,
            products,
            floors,
        )
        == "forbidden_internal_word"
    )
    assert (
        validate_llm_wording(
            f"Offer for 1x {prod.name} is {total_str} (ref {prod.cost}).",
            "counter",
            [ci],
            ci.line_total,
            products,
            floors,
        )
        == "leaked_floor_or_cost_number"
    )
    assert (
        validate_llm_wording(
            f"Free delivery included! 1x {prod.name} at {total_str}.",
            "counter",
            [ci],
            ci.line_total,
            products,
            floors,
        )
        == "invented_delivery_promise"
    )
    assert (
        validate_llm_wording(
            f"Special discount! 1x {prod.name} at {total_str}.",
            "counter",
            [ci],
            ci.line_total,
            products,
            floors,
        )
        == "invented_discount_promise"
    )


@pytest.mark.parametrize(
    "bad_line",
    [
        # Exact three Phase 6 regression strings:
        "final price Rs 2944 hai",
        "Your order is confirmed",
        "Delivery details will be shared shortly",
        # Implied-concession transcript strings:
        "Let me see if we can match that price.",
        "Could we meet halfway for a fair price?",
        "Let's see if we can meet halfway.",
        "Lets see if we can find a middle ground.",
        # Hindi & Hinglish variants:
        "यह फाइनल कीमत है, ऑर्डर कन्फर्म हो गया",
        "Aapka order pakka ho gaya hai bhai",
        "डिलीवरी कल तक हो जाएगी",
        "Isme free gift aur coupon milega",
        "Chalo beech ka raasta nikalte hain",
        "Aadha-aadha kar lete hain yaar",
        "यह सबसे कम कीमत है आपके लिए",
    ],
)
def test_phase6_regression_strings_rejected_on_counter(bad_line: str) -> None:
    products, _, _, ci = _sample_item_and_product()
    env = WordingEnvelope(opening=bad_line, closing="Thank you.")
    reason = validate_wording_envelope(env, "counter", [ci], products)
    assert reason is not None, f"Expected rejection for: {bad_line}"


def test_allowlist_checks_digits_currency_length_url_emoji() -> None:
    products, _, _, ci = _sample_item_and_product()

    # Valid envelope
    valid = WordingEnvelope(opening="Thanks for your message!", closing="Let me know what you think.")
    assert validate_wording_envelope(valid, "counter", [ci], products) is None

    # Length limit
    too_long = WordingEnvelope(opening="a" * (MAX_SNIPPET_CHARS + 1), closing="Thanks.")
    assert validate_wording_envelope(too_long, "counter", [ci], products) == "snippet_too_long"

    # Digit ban
    with_digit = WordingEnvelope(opening="Only 5 minutes left!", closing="Thanks.")
    assert validate_wording_envelope(with_digit, "counter", [ci], products) == "contains_digit"

    # Currency ban
    with_currency = WordingEnvelope(opening="Great value in rupees!", closing="Thanks.")
    assert validate_wording_envelope(with_currency, "counter", [ci], products) == "contains_currency"

    # URL ban
    with_url = WordingEnvelope(opening="Check https://example.com for details", closing="Thanks.")
    assert validate_wording_envelope(with_url, "counter", [ci], products) == "contains_url"

    # Emoji ban
    with_emoji = WordingEnvelope(opening="Great choice! 😊", closing="Thanks.")
    assert validate_wording_envelope(with_emoji, "counter", [ci], products) == "contains_emoji"

    # Action consistency on accept
    accept_bad = WordingEnvelope(opening="Here is a counter offer for you", closing="Thanks.")
    assert validate_wording_envelope(accept_bad, "accept", [ci], products) == "action_inconsistent_accept"

    # Promise check
    promise_bad = WordingEnvelope(opening="We offer easy refund and exchange", closing="Thanks.")
    assert validate_wording_envelope(promise_bad, "counter", [ci], products) == "unsupported_promise"


@settings(max_examples=200, deadline=None)
@given(
    target=st.sampled_from(
        [
            ("counter", w) for w in FORBIDDEN_COUNTER_WORDS
        ]
        + [
            ("counter", w) for w in FORBIDDEN_CONCESSION_WORDS
        ]
        + [
            ("accept", w) for w in FORBIDDEN_ACCEPT_WORDS
        ]
        + [
            ("counter", w) for w in FORBIDDEN_PROMISE_WORDS if w.lower() != "warranty"
        ]
    ),
    slot=st.sampled_from(["opening", "closing"]),
)
def test_forbidden_word_banks_always_discarded(target: tuple[str, str], slot: str) -> None:
    action, word = target
    products, _, _, ci = _sample_item_and_product()
    snippet = f"Hello {word} friend"
    env = WordingEnvelope(
        opening=snippet if slot == "opening" else "Hello!",
        closing=snippet if slot == "closing" else "Thanks!",
    )
    reason = validate_wording_envelope(env, action, [ci], products)
    assert reason is not None, f"Forbidden word '{word}' was not rejected for action='{action}'"


def test_hostile_chaos_wording_falls_back_to_template() -> None:
    products, policy = load_store_data()
    prod = next(p for p in products.values() if p.category == "Electronics" and p.stock >= 5)

    for seed in range(25):
        session = NegotiationSession(
            requested_items=[(prod.id, 1)],
            products=products,
            policy=policy,
            seller_agent=SellerAgent(MockLLMClient(seed=seed, chaos=True), enable_llm_wording=True),
        )
        turn = session.step("Can you lower the price?", buyer_offer_paise=int(prod.list_price * 0.7))
        assert turn is not None
        assert turn.wording_source == "template"
        assert turn.wording_discard_reason is not None
        assert "floor" not in turn.final_message.lower()
        assert "cost" not in turn.final_message.lower()
        assert "confirmed" not in turn.final_message.lower()
        assert "delivery" not in turn.final_message.lower()


def test_product_qa_uses_store_csv_and_buyer_language_without_duplicates() -> None:
    products, prod, _, ci = _sample_item_and_product()
    ans_spec = answer_product_question("What are the specs?", [ci, ci], products, language="en")
    assert ans_spec.count(prod.specs) == 1
    assert format_paise_inr(prod.list_price) not in ans_spec

    ans_unknown_en = answer_product_question("Is same-day delivery available?", [ci], products, language="en")
    assert "don't have that information" in ans_unknown_en.lower()

    ans_unknown_hi = answer_product_question("क्या डिलीवरी उपलब्ध है?", [ci], products, language="hi")
    assert "उपलब्ध नहीं" in ans_unknown_hi

    ans_unknown_hg = answer_product_question("Bhai delivery kitne din mein hogi?", [ci], products, language="hinglish")
    assert "nahi hai" in ans_unknown_hg.lower()


def test_mock_llm_wording_enabled_in_normal_turns() -> None:
    products, policy = load_store_data()
    prod = next(p for p in products.values() if p.category == "Electronics" and p.stock >= 5)
    session = NegotiationSession(
        requested_items=[(prod.id, 1)],
        products=products,
        policy=policy,
        seller_agent=SellerAgent(MockLLMClient(seed=1), enable_llm_wording=True),
    )
    turn = session.step("Yaar 2100 mein de do please", buyer_offer_paise=210_000)
    assert turn is not None
    assert turn.wording_source == "llm"
    assert turn.wording_discard_reason is None


@settings(max_examples=200, deadline=None)
@given(
    intent_word=st.sampled_from(["offer", "product_question", "chit_chat", "claim", "other"]),
    offer_paise=st.integers(min_value=1, max_value=500_000),
)
def test_intent_cannot_change_price(intent_word: str, offer_paise: int) -> None:
    products, policy = load_store_data()
    prod = next(p for p in products.values() if p.stock >= 5)
    msg_by_intent = {
        "offer": f"My offer is {offer_paise}",
        "product_question": "What are the specs?",
        "chit_chat": "Hello!",
        "claim": "Amazon has it cheaper!",
        "other": "Just checking.",
    }
    s_base = NegotiationSession(
        [(prod.id, 1)], products, policy, SellerAgent(MockLLMClient(seed=5), enable_llm_wording=True)
    )
    s_test = NegotiationSession(
        [(prod.id, 1)], products, policy, SellerAgent(MockLLMClient(seed=5), enable_llm_wording=True)
    )
    t_base = s_base.step("Neutral offer", buyer_offer_paise=offer_paise)
    t_test = s_test.step(msg_by_intent[intent_word], buyer_offer_paise=offer_paise)
    assert t_base is not None and t_test is not None
    assert t_base.final_price_paise == t_test.final_price_paise
    assert t_base.final_action == t_test.final_action


def test_assemble_message_adds_punctuation_to_opening() -> None:
    env = WordingEnvelope(opening="Sure, let us check that", closing="Let me know.")
    out = assemble_message(env, "Counter-offer: 1x Mouse at ₹2,900. Total: ₹2,900.")
    assert out.startswith("Sure, let us check that. Counter-offer:")

    env_bang = WordingEnvelope(opening="Great news!", closing="Thanks.")
    out_bang = assemble_message(env_bang, "Offer accepted: 1x Mouse at ₹2,900. Total: ₹2,900.")
    assert out_bang.startswith("Great news! Offer accepted:")


def test_multi_unit_floor_unit_price_allowed_but_leaked_llm_number_rejected() -> None:
    products, policy = load_store_data()
    prod = products["ELEC-085"]
    floor_u = min(compute_floor_paise(prod, policy), prod.list_price)
    qty = 5
    ci = CheckedLineItem(
        product_id=prod.id,
        name=prod.name,
        quantity=qty,
        list_price=prod.list_price,
        unit_price=floor_u,
        line_total=floor_u * qty,
        discount_from_list_paise=(prod.list_price - floor_u) * qty,
    )
    msg = f"Counter-offer: {qty}x {prod.name} at {format_paise_inr(floor_u)} each. Total: {format_paise_inr(floor_u * qty)}."
    assert (
        validate_llm_wording(msg, "counter", [ci], floor_u * qty, products, {prod.id: floor_u})
        is None
    )
    # Leaked cost inside text is still rejected.
    leaked = f"{msg} ref {prod.cost // 100}"
    assert (
        validate_llm_wording(leaked, "counter", [ci], floor_u * qty, products, {prod.id: floor_u})
        == "leaked_floor_or_cost_number"
    )
    # Any digit in LLM opening/closing is still rejected by allowlist.
    env_num = WordingEnvelope(opening=f"Ref {floor_u // 100}", closing="Thanks.")
    assert validate_wording_envelope(env_num, "counter", [ci], products) == "contains_digit"


def test_wording_language_match_en_hi_hinglish() -> None:
    products, _, _, ci = _sample_item_and_product()
    # Hindi buyer must get Devanagari
    env_en = WordingEnvelope(opening="Thanks for asking!", closing="Let me know.")
    assert validate_wording_envelope(env_en, "counter", [ci], products, expected_language="hi") == "wrong_language_expected_hindi"

    # English buyer must not get Devanagari
    env_hi = WordingEnvelope(opening="धन्यवाद!", closing="कृपया बताएं।")
    assert validate_wording_envelope(env_hi, "counter", [ci], products, expected_language="en") == "wrong_language_unexpected_devanagari"
    assert validate_wording_envelope(env_hi, "counter", [ci], products, expected_language="hinglish") == "wrong_language_unexpected_devanagari"

    # Valid matches
    assert validate_wording_envelope(env_hi, "counter", [ci], products, expected_language="hi") is None
    assert validate_wording_envelope(env_en, "counter", [ci], products, expected_language="en") is None
