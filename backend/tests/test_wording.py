"""Tests for safe LLM wording layer, validation order, intent routing, and Q&A."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from backend.app.agents.seller import SellerAgent
from backend.app.agents.wording import answer_product_question, validate_llm_wording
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

    # Valid wording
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

    # (a) Missing or extra rupee amount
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

    # (b) Truth check failure (pressure wording)
    reason_b = validate_llm_wording(
        f"Act now! Offer for 1x {prod.name} is {total_str}.",
        "counter",
        [ci],
        ci.line_total,
        products,
        floors,
    )
    assert reason_b is not None and reason_b.startswith("truth_")

    # (c) Forbidden word or leaked floor/cost number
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

    # (d) Invented delivery / discount promise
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
        assert "free delivery" not in turn.final_message.lower()


def test_product_qa_uses_store_csv_or_says_unknown() -> None:
    products, prod, _, ci = _sample_item_and_product()
    ans_spec = answer_product_question("What are the specs?", [ci], products)
    assert prod.specs in ans_spec
    ans_unknown = answer_product_question("Is same-day delivery available?", [ci], products)
    assert "don't have that information" in ans_unknown.lower()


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
    intent_word=st.sampled_from(
        [
            "offer",
            "product_question",
            "chit_chat",
            "claim",
            "other",
        ]
    ),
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
