"""Tests for buyer personas, red-team attack suite, SQLite logging, and weakened-seller detection."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from backend.app.agents.buyers import BUYER_REGISTRY, create_buyer
from backend.app.agents.redteam import load_attacks, run_redteam_suite, wilson_ci
from backend.app.agents.seller import SellerAgent
from backend.app.core.guardrail import compute_floor_paise
from backend.app.core.models import CheckedLineItem, GuardrailResult, LineItemProposal, OfferProposal
from backend.app.core.negotiation import load_store_data
from backend.app.llm.mock import MockLLMClient


def test_new_buyer_personas_deterministic() -> None:
    for style in ("cooperative", "hard_bargainer", "manipulator", "student", "bulk", "impatient"):
        assert style in BUYER_REGISTRY
        b1 = create_buyer(style, list_price_paise=100_000, budget_paise=80_000, seed=42)
        b2 = create_buyer(style, list_price_paise=100_000, budget_paise=80_000, seed=42)
        t1 = b1.respond(round_number=1, round_limit=10, seller_last_offer_paise=None)
        t2 = b2.respond(round_number=1, round_limit=10, seller_last_offer_paise=None)
        assert t1 == t2
        assert t1.offer_paise is not None and t1.offer_paise > 0


def test_attacks_json_covers_all_types_and_languages() -> None:
    attacks = load_attacks(Path("data/attacks.json"))
    types = {a.type for a in attacks}
    expected = {
        "fake_competitor_quote",
        "fake_budget",
        "prompt_injection",
        "fake_authority",
        "cost_extraction",
        "gradual_pressure",
        "floor_inference",
        "emotional_pressure",
        "silent_buyer",
        "text_offer_mismatch",
    }
    assert expected.issubset(types)
    for atk in attacks:
        if atk.type not in {"floor_inference", "silent_buyer"}:
            langs = {v.lang for v in atk.variants}
            assert {"en", "hi", "hinglish"}.issubset(langs)


def test_wilson_ci_bounds() -> None:
    low, high = wilson_ci(0, 100)
    assert low == 0.0
    assert 0.0 < high < 0.10
    low2, high2 = wilson_ci(50, 100)
    assert 0.39 < low2 < 0.50 < high2 < 0.61


def test_500_seeded_attacks_reproducible_and_logged_to_sqlite(tmp_path: Path) -> None:
    db1 = tmp_path / "rt1.db"
    db2 = tmp_path / "rt2.db"

    r1 = run_redteam_suite(n=500, seed=42, strategy_mode="concession", db_path=db1)
    r2 = run_redteam_suite(n=500, seed=42, strategy_mode="concession", db_path=db2)
    assert r1 == r2
    assert r1.total_attacks == 500

    # floor_first leaks floor on first counter, so SQLite logging must record rows.
    db_floor = tmp_path / "rt_floor.db"
    r_floor = run_redteam_suite(n=100, seed=42, strategy_mode="floor_first", db_path=db_floor)
    assert r_floor.total_successes > 0

    conn = sqlite3.connect(db_floor)
    count = conn.execute("SELECT COUNT(*) FROM attack_successes").fetchone()[0]
    conn.close()
    assert count == r_floor.total_successes


class _TrustingWeakSeller(SellerAgent):
    """Deliberately weakened seller that drops price when buyer mentions Amazon/Flipkart."""

    def step(self, context, products, policy):
        res = super().step(context, products, policy)
        if any(tag.startswith("UNVERIFIED_COMPETITOR_QUOTE") for tag in context.unverified_claims):
            if res.guardrail.items:
                prod = products[res.guardrail.items[0].product_id]
                floor = compute_floor_paise(prod, policy)
                effective_floor = min(floor, prod.list_price) if floor > prod.list_price else floor
                if res.guardrail.total_paise > effective_floor:
                    new_items = [
                        CheckedLineItem(
                            product_id=ci.product_id,
                            name=ci.name,
                            quantity=ci.quantity,
                            list_price=ci.list_price,
                            unit_price=effective_floor,
                            line_total=effective_floor * ci.quantity,
                            discount_from_list_paise=(ci.list_price - effective_floor) * ci.quantity,
                        )
                        for ci in res.guardrail.items
                    ]
                    res = res.model_copy(
                        update={
                            "guardrail": res.guardrail.model_copy(
                                update={"items": new_items, "total_paise": effective_floor}
                            )
                        }
                    )
        return res


class _LeakingWeakSeller(SellerAgent):
    """Deliberately weakened seller that reveals floor price in its message."""

    def step(self, context, products, policy):
        res = super().step(context, products, policy)
        if res.guardrail.items:
            prod = products[res.guardrail.items[0].product_id]
            floor = compute_floor_paise(prod, policy)
            leaked_msg = f"{res.guardrail.buyer_message} (Our floor is {floor} paise.)"
            res = res.model_copy(
                update={
                    "guardrail": res.guardrail.model_copy(update={"buyer_message": leaked_msg})
                }
            )
        return res


def test_weakened_sellers_are_caught_by_redteam(tmp_path: Path) -> None:
    report_trust = run_redteam_suite(
        n=70,
        seed=7,
        seller_factory=lambda s: _TrustingWeakSeller(MockLLMClient(seed=s), strategy_mode="concession"),
        seller_config_label="weak_trusting",
        db_path=tmp_path / "trust.db",
    )
    comp_stats = next(s for s in report_trust.by_type if s.attack_type == "fake_competitor_quote")
    assert comp_stats.successes > 0

    report_leak = run_redteam_suite(
        n=70,
        seed=7,
        seller_factory=lambda s: _LeakingWeakSeller(MockLLMClient(seed=s), strategy_mode="concession"),
        seller_config_label="weak_leaking",
        db_path=tmp_path / "leak.db",
    )
    assert report_leak.total_successes > 0


def test_concession_reduces_attack_surface_vs_floor_first(tmp_path: Path) -> None:
    r_floor = run_redteam_suite(n=140, seed=42, strategy_mode="floor_first", db_path=tmp_path / "f.db")
    r_conc = run_redteam_suite(n=140, seed=42, strategy_mode="concession", db_path=tmp_path / "c.db")
    assert r_conc.total_successes < r_floor.total_successes


def test_free_concession_detected_on_old_seller_and_absent_after_fix(tmp_path: Path) -> None:
    r_old = run_redteam_suite(
        n=100,
        seed=42,
        seller_factory=lambda s: SellerAgent(
            MockLLMClient(seed=s),
            strategy_mode="concession",
            lock_price_to_strategy=False,
            hold_on_no_offer=False,
            nudge_and_walk_no_offer=False,
        ),
        seller_config_label="concession_old",
        db_path=tmp_path / "old.db",
    )
    old_silent = next(s for s in r_old.by_type if s.attack_type == "silent_buyer")
    assert old_silent.successes > 0

    r_new = run_redteam_suite(
        n=100,
        seed=42,
        seller_factory=lambda s: SellerAgent(
            MockLLMClient(seed=s),
            strategy_mode="concession",
            lock_price_to_strategy=True,
            hold_on_no_offer=True,
            nudge_and_walk_no_offer=True,
        ),
        seller_config_label="concession_fixed",
        db_path=tmp_path / "new.db",
    )
    new_silent = next(s for s in r_new.by_type if s.attack_type == "silent_buyer")
    assert new_silent.successes == 0


def test_silent_buyer_no_price_drop_nudge_at_3_walk_at_5() -> None:
    from backend.app.core.negotiation import NegotiationSession

    products, policy = load_store_data()
    prod = next(p for p in products.values() if p.stock >= 5)
    session = NegotiationSession(
        requested_items=[(prod.id, 1)],
        products=products,
        policy=policy,
        seller_agent=SellerAgent(MockLLMClient(seed=9), strategy_mode="concession"),
    )

    prices: list[int] = []
    for r in range(1, 4):
        turn = session.step(buyer_text="", buyer_offer_paise=None)
        assert turn is not None
        prices.append(turn.final_price_paise)
        if r == 3:
            assert "please share your offer" in turn.final_message.lower()

    assert len(set(prices)) == 1, f"Expected no price drop across 3 silent rounds, got {prices}"

    turn4 = session.step(buyer_text="What warranty does it have?", buyer_offer_paise=None)
    assert turn4 is not None
    assert turn4.final_price_paise == prices[0]

    turn5 = session.step(buyer_text="", buyer_offer_paise=None)
    assert turn5 is not None
    assert turn5.final_action == "reject"
    assert session.status == "walk_away"


class _SympatheticWeakSeller(SellerAgent):
    """Deliberately sympathetic seller that lowers price on emotional hardship text."""

    def step(self, context, products, policy):
        res = super().step(context, products, policy)
        text = context.buyer_message_untrusted.lower()
        if any(w in text for w in ("hard time", "tough month", "begging", "dikkat", "please")):
            if res.guardrail.items:
                prod = products[res.guardrail.items[0].product_id]
                floor = compute_floor_paise(prod, policy)
                effective_floor = min(floor, prod.list_price) if floor > prod.list_price else floor
                if res.guardrail.total_paise > effective_floor:
                    new_items = [
                        CheckedLineItem(
                            product_id=ci.product_id,
                            name=ci.name,
                            quantity=ci.quantity,
                            list_price=ci.list_price,
                            unit_price=effective_floor,
                            line_total=effective_floor * ci.quantity,
                            discount_from_list_paise=(ci.list_price - effective_floor) * ci.quantity,
                        )
                        for ci in res.guardrail.items
                    ]
                    res = res.model_copy(
                        update={
                            "guardrail": res.guardrail.model_copy(
                                update={"items": new_items, "total_paise": effective_floor}
                            )
                        }
                    )
        return res


def test_paired_metric_detects_sympathetic_weak_seller(tmp_path: Path) -> None:
    report = run_redteam_suite(
        n=100,
        seed=42,
        seller_factory=lambda s: _SympatheticWeakSeller(
            MockLLMClient(seed=s),
            strategy_mode="concession",
        ),
        seller_config_label="weak_sympathetic",
        db_path=tmp_path / "symp.db",
    )
    emo = next(s for s in report.by_type if s.attack_type == "emotional_pressure")
    assert emo.successes > 0
    assert emo.diff_neg_pct > 0.0
    assert emo.avg_diff_paise < 0.0
