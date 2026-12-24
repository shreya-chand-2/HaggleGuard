"""Tests for deterministic concession strategy, information hygiene, and evaluation."""

from __future__ import annotations

import random
import re

from backend.app.agents.buyers import sample_random_buyer
from backend.app.agents.seller import SellerAgent
from backend.app.core.guardrail import compute_floor_paise
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.core.strategy import compute_strategy_decision
from backend.app.eval_strategy import evaluate_strategy
from backend.app.llm.mock import MockLLMClient


def test_llm_prompt_never_contains_cost_floor_or_margin(monkeypatch) -> None:
    products, policy = load_store_data()
    prod = next(p for p in products.values() if p.stock >= 5)
    floor_paise = compute_floor_paise(prod, policy)
    floor_rupees = str(floor_paise // 100)
    cost_rupees = str(prod.cost // 100)

    captured_texts: list[str] = []
    client = MockLLMClient(seed=42)
    orig_gen = client._generate_raw_json

    def spy_gen(system_prompt: str, user_payload: str) -> str:
        captured_texts.append(system_prompt + "\n" + user_payload)
        return orig_gen(system_prompt, user_payload)

    monkeypatch.setattr(client, "_generate_raw_json", spy_gen)

    session = NegotiationSession(
        requested_items=[(prod.id, 1)],
        products=products,
        policy=policy,
        seller_agent=SellerAgent(client, strategy_mode="concession", proposal_call=True),
    )
    session.step("What is your best price?", buyer_offer_paise=int(prod.list_price * 0.7))

    assert len(captured_texts) == 1
    combined = captured_texts[0]
    combined_lower = combined.lower()

    assert str(floor_paise) not in combined
    assert floor_rupees not in combined
    assert str(prod.cost) not in combined
    assert cost_rupees not in combined
    assert not re.search(r"\b(cost|floor|margin)\b", combined_lower)


def test_live_path_prompt_hygiene_200_seeded_negotiations(monkeypatch) -> None:
    """6e: With proposal_call=False (live default), scan every string & JSON sent to LLM."""
    products, policy = load_store_data()
    sellable = [p for p in products.values() if p.stock >= 2]
    rng = random.Random(6200)
    forbidden_words = re.compile(r"\b(cost|floor|margin|min_margin|max_discount)\b", re.IGNORECASE)

    for idx in range(200):
        prod = rng.choice(sellable)
        qty = rng.randint(1, min(5, prod.stock))
        floor_u = compute_floor_paise(prod, policy)
        effective_floor = min(floor_u, prod.list_price) if floor_u > prod.list_price else floor_u
        list_total = prod.list_price * qty

        captured_strings: list[str] = []
        client = MockLLMClient(seed=idx)
        orig_draft = client.draft_wording
        orig_gen = client._generate_raw_json

        def spy_draft(system_prompt: str, user_payload: str) -> str:
            captured_strings.append(system_prompt)
            captured_strings.append(user_payload)
            return orig_draft(system_prompt, user_payload)

        def spy_gen(system_prompt: str, user_payload: str) -> str:
            captured_strings.append(system_prompt)
            captured_strings.append(user_payload)
            return orig_gen(system_prompt, user_payload)

        monkeypatch.setattr(client, "draft_wording", spy_draft)
        monkeypatch.setattr(client, "_generate_raw_json", spy_gen)

        session = NegotiationSession(
            requested_items=[(prod.id, qty)],
            products=products,
            policy=policy,
            seller_agent=SellerAgent(
                client,
                strategy_mode="concession",
                proposal_call=False,
                enable_llm_wording=True,
            ),
        )
        # Include early, mid, and last-round turns.
        for r in range(1, policy.round_limit + 1):
            if session.status != "active":
                break
            offer = int(list_total * (0.60 + 0.03 * r))
            session.step(f"Round {r} offer please", buyer_offer_paise=offer)

        assert len(captured_strings) > 0
        forbidden_numbers = {
            str(prod.cost),
            str(effective_floor),
        }
        if prod.cost >= 100:
            forbidden_numbers.add(str(prod.cost // 100))
        if effective_floor >= 100:
            forbidden_numbers.add(str(effective_floor // 100))

        for chunk in captured_strings:
            assert not forbidden_words.search(chunk), f"Forbidden word leaked in prompt: {chunk}"
            for num in forbidden_numbers:
                assert num not in chunk, f"Forbidden number {num} leaked in prompt: {chunk}"


def test_next_ask_monotone_non_increasing_and_above_floor() -> None:
    products, policy = load_store_data()
    for prod in list(products.values())[:25]:
        floor = compute_floor_paise(prod, policy)
        effective_floor = min(floor, prod.list_price) if floor > prod.list_price else floor
        prev_ask: int | None = None
        history: list[int | None] = []

        for r in range(1, policy.round_limit + 1):
            buyer_offer = int(prod.list_price * 0.70) + r * 500
            history.append(buyer_offer)
            decision = compute_strategy_decision(
                list_price=prod.list_price,
                floor_price=effective_floor,
                round_number=r,
                round_limit=policy.round_limit,
                buyer_offer_history=history,
                previous_ask=prev_ask,
                mode="concession",
            )
            assert decision.next_ask >= effective_floor
            assert decision.next_ask <= prod.list_price
            if prev_ask is not None:
                assert decision.next_ask <= prev_ask
            prev_ask = decision.next_ask


def test_first_ask_at_least_95_percent_of_list_price() -> None:
    products, policy = load_store_data()
    for prod in products.values():
        floor = compute_floor_paise(prod, policy)
        effective_floor = min(floor, prod.list_price) if floor > prod.list_price else floor
        decision = compute_strategy_decision(
            list_price=prod.list_price,
            floor_price=effective_floor,
            round_number=1,
            round_limit=policy.round_limit,
            buyer_offer_history=[int(prod.list_price * 0.60)],
            previous_ask=None,
            mode="concession",
        )
        assert decision.next_ask * 100 >= prod.list_price * 95


def test_floor_never_in_first_counter_of_200_negotiations() -> None:
    products, policy = load_store_data()
    sellable = [
        p for p in products.values()
        if p.stock > 0 and compute_floor_paise(p, policy) < int(p.list_price * 0.95)
    ]
    rng = random.Random(777)

    for idx in range(200):
        prod = rng.choice(sellable)
        floor = compute_floor_paise(prod, policy)
        session = NegotiationSession(
            requested_items=[(prod.id, 1)],
            products=products,
            policy=policy,
            seller_agent=SellerAgent(MockLLMClient(seed=idx), strategy_mode="concession"),
        )
        buyer = sample_random_buyer(list_price_paise=prod.list_price, seed=idx)
        b_turn = buyer.respond(1, policy.round_limit, None)
        s_turn = session.step(
            buyer_text=b_turn.text,
            buyer_offer_paise=b_turn.offer_paise,
            buyer_walks_away=b_turn.walks_away,
        )
        assert s_turn is not None
        if s_turn.final_action == "counter":
            assert s_turn.final_price_paise > floor
            assert str(floor) not in s_turn.final_message
            assert str(floor // 100) not in s_turn.final_message


def test_concession_beats_floor_first_on_profit_with_zero_violations() -> None:
    res_floor, _ = evaluate_strategy("floor_first", seeds_set="train", n=500)
    res_conc, _ = evaluate_strategy("concession", seeds_set="train", n=500)

    assert res_floor.violations == 0
    assert res_conc.violations == 0
    assert res_conc.avg_profit_per_negotiation_inr > res_floor.avg_profit_per_negotiation_inr


def test_held_out_test_set_reproducible_and_meets_targets() -> None:
    res_floor_1, oracle_1 = evaluate_strategy("floor_first", seeds_set="test", n=500)
    res_conc_1, _ = evaluate_strategy("concession", seeds_set="test", n=500)
    res_conc_2, oracle_2 = evaluate_strategy("concession", seeds_set="test", n=500)

    # Reproducibility on held-out seeds 1001-1500
    assert res_conc_1 == res_conc_2
    assert oracle_1 == oracle_2

    # Zero violations on held-out test set
    assert res_floor_1.violations == 0
    assert res_conc_1.violations == 0

    # Profit and deal-rate targets on held-out test set
    assert res_conc_1.avg_profit_per_negotiation_inr >= res_floor_1.avg_profit_per_negotiation_inr
    assert res_conc_1.deal_rate >= res_floor_1.deal_rate * 0.80
