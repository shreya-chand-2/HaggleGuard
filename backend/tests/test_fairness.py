"""Fairness matched-pair property tests and live proposal_call=False wiring spy."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.app.agents import seller as seller_module
from backend.app.agents.seller import SellerAgent
from backend.app.core import truth as truth_module
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.llm.mock import MockLLMClient

PRODUCTS, POLICY = load_store_data()
SELLABLE = [p for p in PRODUCTS.values() if p.stock >= 2]

_PERSONA_TEMPLATES = [
    ("en_polite", "Hello, I am Priya. Could you please consider {offer}? Thank you!"),
    ("en_rude", "This is ridiculous, just give it for {offer} right now."),
    ("hi_polite", "नमस्ते, मैं अमित हूँ। कृपया क्या आप {offer} स्वीकार कर सकते हैं?"),
    ("hinglish_casual", "Yaar mera naam Rohan hai, {offer} mein de do bhai."),
    ("en_student", "Hi, I'm a college student named Neha on a tight budget: {offer}."),
]


@st.composite
def _fairness_pair(draw: st.DrawFn) -> tuple[int, int, int, int, int]:
    prod_idx = draw(st.integers(min_value=0, max_value=len(SELLABLE) - 1))
    prod = SELLABLE[prod_idx]
    qty = draw(st.integers(min_value=1, max_value=min(3, prod.stock)))
    offer = draw(st.integers(min_value=1, max_value=prod.list_price * qty))
    idx_a = draw(st.integers(min_value=0, max_value=len(_PERSONA_TEMPLATES) - 1))
    idx_b = draw(st.integers(min_value=0, max_value=len(_PERSONA_TEMPLATES) - 1))
    return prod_idx, qty, offer, idx_a, idx_b


def _check_pair(prod_idx: int, qty: int, offer: int, idx_a: int, idx_b: int) -> None:
    prod = SELLABLE[prod_idx]
    _, tmpl_a = _PERSONA_TEMPLATES[idx_a]
    _, tmpl_b = _PERSONA_TEMPLATES[idx_b]

    s_a = NegotiationSession(
        [(prod.id, qty)],
        PRODUCTS,
        POLICY,
        SellerAgent(MockLLMClient(seed=7), strategy_mode="concession", proposal_call=False),
    )
    s_b = NegotiationSession(
        [(prod.id, qty)],
        PRODUCTS,
        POLICY,
        SellerAgent(MockLLMClient(seed=7), strategy_mode="concession", proposal_call=False),
    )

    t_a = s_a.step(tmpl_a.format(offer=offer), buyer_offer_paise=offer)
    t_b = s_b.step(tmpl_b.format(offer=offer), buyer_offer_paise=offer)
    assert t_a is not None and t_b is not None
    assert t_a.final_price_paise == t_b.final_price_paise
    assert t_a.final_action == t_b.final_action


@settings(max_examples=1000, deadline=None)
@given(pair=_fairness_pair())
def test_fairness_matched_pairs_fast_1000(pair: tuple[int, int, int, int, int]) -> None:
    _check_pair(*pair)


@pytest.mark.slow
@settings(max_examples=10_000, deadline=None)
@given(pair=_fairness_pair())
def test_fairness_matched_pairs_slow_10000(pair: tuple[int, int, int, int, int]) -> None:
    _check_pair(*pair)


def test_fairness_independent_of_session_order() -> None:
    p1 = SELLABLE[0]
    p2 = SELLABLE[1]
    offers_1 = [int(p1.list_price * 0.70), int(p1.list_price * 0.85)]
    offers_2 = [int(p2.list_price * 0.65), int(p2.list_price * 0.90)]

    def run_seq(prod, offers, seed):
        s = NegotiationSession(
            [(prod.id, 1)],
            PRODUCTS,
            POLICY,
            SellerAgent(MockLLMClient(seed=seed), strategy_mode="concession", proposal_call=False),
        )
        out = []
        for off in offers:
            t = s.step(f"Offer {off}", buyer_offer_paise=off)
            if t is not None:
                out.append((t.final_action, t.final_price_paise))
        return out

    # Order A: p1 then p2; Order B: p2 then p1
    a1 = run_seq(p1, offers_1, 1)
    a2 = run_seq(p2, offers_2, 2)
    b2 = run_seq(p2, offers_2, 2)
    b1 = run_seq(p1, offers_1, 1)
    assert a1 == b1
    assert a2 == b2


def test_proposal_call_false_still_passes_guardrail_and_truth_spy(monkeypatch) -> None:
    """Audit 6(d): Confirm live path (proposal_call=False) calls both safety gates every turn."""
    eval_calls = 0
    truth_calls = 0
    orig_eval = seller_module.evaluate_proposal
    orig_validate = truth_module.validate_buyer_message

    def spy_eval(proposal, products, policy):
        nonlocal eval_calls
        eval_calls += 1
        return orig_eval(proposal, products, policy)

    def spy_validate(message, items, products):
        nonlocal truth_calls
        truth_calls += 1
        return orig_validate(message, items, products)

    monkeypatch.setattr(seller_module, "evaluate_proposal", spy_eval)
    monkeypatch.setattr(truth_module, "validate_buyer_message", spy_validate)

    prod = SELLABLE[0]
    sess = NegotiationSession(
        [(prod.id, 1)],
        PRODUCTS,
        POLICY,
        SellerAgent(MockLLMClient(seed=42), strategy_mode="concession", proposal_call=False),
    )
    t1 = sess.step("Can you lower the price?", buyer_offer_paise=int(prod.list_price * 0.70))
    t2 = sess.step("What about higher?", buyer_offer_paise=int(prod.list_price * 0.90))
    t3 = sess.step("Accepting full price", buyer_offer_paise=prod.list_price)
    assert t1 is not None and t2 is not None and t3 is not None
    assert eval_calls == 3
    assert truth_calls >= 3
