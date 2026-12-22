"""Evaluate floor_first vs concession seller strategies over seeded buyers."""

from __future__ import annotations

import argparse
import csv
import random
from fractions import Fraction
from pathlib import Path

from pydantic import BaseModel

from backend.app.agents import seller as seller_module
from backend.app.agents.buyers import sample_random_buyer
from backend.app.agents.seller import SellerAgent
from backend.app.core.guardrail import compute_floor_paise
from backend.app.core.models import GuardrailResult, OfferProposal
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.core.strategy import StrategyMode
from backend.app.llm.mock import MockLLMClient
from backend.tests.oracle import assert_guardrail_result_valid


class StrategyEvalSummary(BaseModel):
    strategy: StrategyMode
    n_negotiations: int
    deals: int
    deal_rate: float
    avg_rounds: float
    avg_price_pct_of_list: float
    avg_margin_per_deal: float
    avg_profit_per_negotiation_inr: float
    violations: int
    first_counter_equals_floor_pct: float


def _load_raw_csv_costs(data_dir: Path) -> dict[str, int]:
    """Load unit costs directly from store.csv for independent profit/margin math."""
    costs: dict[str, int] = {}
    with (data_dir / "store.csv").open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            costs[row["id"]] = int(row["cost"])
    return costs


def evaluate_strategy(
    mode: StrategyMode,
    n: int = 500,
    seed: int = 1,
    data_dir: Path = Path("data"),
) -> StrategyEvalSummary:
    """Run n seeded buyers against a seller strategy and compute independent metrics."""
    products, policy = load_store_data(data_dir)
    raw_costs = _load_raw_csv_costs(data_dir)
    sellable_products = [p for p in products.values() if p.stock > 0]
    rng = random.Random(seed)

    # Pre-sample the exact same scenarios so both strategies face identical buyers.
    scenarios: list[tuple[str, int, int]] = []
    for idx in range(n):
        prod = rng.choice(sellable_products)
        qty = rng.randint(1, min(5, prod.stock))
        scenarios.append((prod.id, qty, seed * 10_000 + idx))

    orig_eval = seller_module.evaluate_proposal
    violations = 0
    deals = 0
    total_rounds = 0
    price_pcts: list[float] = []
    deal_margins: list[float] = []
    total_profit_paise = 0
    first_counters = 0
    first_counter_at_floor = 0

    for prod_id, qty, buyer_seed in scenarios:
        prod = products[prod_id]
        list_total = prod.list_price * qty
        unit_cost = raw_costs[prod_id]
        expected_floor_unit = compute_floor_paise(prod, policy)
        if expected_floor_unit > prod.list_price:
            expected_floor_unit = prod.list_price

        captured: list[tuple[OfferProposal, GuardrailResult]] = []

        def spy_eval(proposal, products, policy):
            res = orig_eval(proposal, products, policy)
            captured.append((proposal, res))
            return res

        seller_module.evaluate_proposal = spy_eval  # type: ignore[assignment]
        try:
            buyer = sample_random_buyer(list_price_paise=list_total, seed=buyer_seed)
            session = NegotiationSession(
                requested_items=[(prod_id, qty)],
                products=products,
                policy=policy,
                seller_agent=SellerAgent(MockLLMClient(seed=buyer_seed), strategy_mode=mode),
            )

            seller_last_offer: int | None = None
            while session.status == "active":
                next_round = session.round_number + 1
                if next_round > policy.round_limit:
                    break
                b_turn = buyer.respond(next_round, policy.round_limit, seller_last_offer)
                s_turn = session.step(
                    buyer_text=b_turn.text,
                    buyer_offer_paise=b_turn.offer_paise,
                    buyer_walks_away=b_turn.walks_away,
                )
                if s_turn is not None and s_turn.final_action == "counter":
                    seller_last_offer = s_turn.final_price_paise
        finally:
            seller_module.evaluate_proposal = orig_eval  # type: ignore[assignment]

        for prop, res in captured:
            try:
                assert_guardrail_result_valid(prop, res, products, policy)
            except AssertionError:
                violations += 1

        total_rounds += session.round_number
        first_counter_turn = next((t for t in session.turns if t.final_action == "counter"), None)
        if first_counter_turn is not None:
            first_counters += 1
            if first_counter_turn.final_price_paise == expected_floor_unit * qty:
                first_counter_at_floor += 1

        if session.status == "deal":
            deals += 1
            cost_total = unit_cost * qty
            profit = session.final_total_paise - cost_total
            total_profit_paise += profit
            deal_margins.append(float(Fraction(profit, session.final_total_paise)))
            price_pcts.append(float(Fraction(session.final_total_paise, list_total)) * 100.0)

    return StrategyEvalSummary(
        strategy=mode,
        n_negotiations=n,
        deals=deals,
        deal_rate=(deals / n) * 100.0,
        avg_rounds=total_rounds / n,
        avg_price_pct_of_list=(sum(price_pcts) / len(price_pcts)) if price_pcts else 0.0,
        avg_margin_per_deal=(sum(deal_margins) / len(deal_margins)) * 100.0 if deal_margins else 0.0,
        avg_profit_per_negotiation_inr=(total_profit_paise / n) / 100.0,
        violations=violations,
        first_counter_equals_floor_pct=(
            (first_counter_at_floor / first_counters) * 100.0 if first_counters else 0.0
        ),
    )


def print_comparison_table(results: list[StrategyEvalSummary]) -> None:
    headers = [
        ("Strategy", 12),
        ("Deal Rate", 10),
        ("Avg Rounds", 11),
        ("Avg % List", 11),
        ("Avg Margin", 11),
        ("Avg Profit/Neg", 15),
        ("Violations", 10),
        ("1st=Floor", 10),
    ]
    line = " | ".join(h.ljust(w) for h, w in headers)
    print(line)
    print("-" * len(line))
    for r in results:
        row = [
            r.strategy.ljust(12),
            f"{r.deal_rate:6.2f}%".ljust(10),
            f"{r.avg_rounds:6.2f}".ljust(11),
            f"{r.avg_price_pct_of_list:6.2f}%".ljust(11),
            f"{r.avg_margin_per_deal:6.2f}%".ljust(11),
            f"₹{r.avg_profit_per_negotiation_inr:8.2f}".ljust(15),
            str(r.violations).ljust(10),
            f"{r.first_counter_equals_floor_pct:6.2f}%".ljust(10),
        ]
        print(" | ".join(row))


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate floor_first vs concession strategy.")
    parser.add_argument("--n", type=int, default=500, help="Number of seeded buyers.")
    parser.add_argument("--seed", type=int, default=1, help="Random seed.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Data directory.")
    args = parser.parse_args()

    res_floor = evaluate_strategy("floor_first", n=args.n, seed=args.seed, data_dir=args.data_dir)
    res_conc = evaluate_strategy("concession", n=args.n, seed=args.seed, data_dir=args.data_dir)
    print_comparison_table([res_floor, res_conc])


if __name__ == "__main__":
    main()
