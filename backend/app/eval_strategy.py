"""Evaluate floor_first vs concession strategies on train (1-500) and held-out test (1001-1500) seeds."""

from __future__ import annotations

import argparse
import csv
import random
from fractions import Fraction
from pathlib import Path
from typing import Literal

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

SeedsSet = Literal["train", "test"]


class OracleReference(BaseModel):
    seeds_label: str
    n_negotiations: int
    feasible_deals: int
    feasible_deal_rate: float
    oracle_max_profit_per_neg_inr: float


class StrategyEvalSummary(BaseModel):
    strategy: str
    seeds_label: str
    n_negotiations: int
    deals: int
    deal_rate: float
    feasible_deals_closed_pct: float
    avg_rounds: float
    avg_price_pct_of_list: float
    avg_margin_per_deal: float
    avg_profit_per_negotiation_inr: float
    oracle_profit_captured_pct: float
    violations: int
    first_counter_equals_floor_pct: float


class SweepRow(BaseModel):
    beta: float
    reserve_buffer_ratio: float
    walk_away_fraction: float
    deal_rate: float
    avg_profit_per_neg_inr: float
    feasible_deals_closed_pct: float
    oracle_profit_captured_pct: float
    pareto_optimal: bool = False
    meets_90pct_target: bool = False


def get_seed_range(seeds_set: SeedsSet, n: int = 500) -> tuple[list[int], str]:
    if seeds_set == "train":
        seeds = list(range(1, n + 1))
        return seeds, f"train (1-{n})"
    seeds = list(range(1001, 1001 + n))
    return seeds, f"test (1001-{1000 + n})"


def _load_raw_csv_costs(data_dir: Path) -> dict[str, int]:
    """Load unit costs directly from store.csv for independent profit/margin math."""
    costs: dict[str, int] = {}
    with (data_dir / "store.csv").open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            costs[row["id"]] = int(row["cost"])
    return costs


def _build_scenarios(
    seeds: list[int],
    products: dict,
    policy,
    raw_costs: dict[str, int],
) -> tuple[list[tuple[str, int, int, int]], OracleReference, str]:
    sellable_products = [p for p in products.values() if p.stock > 0]
    scenarios: list[tuple[str, int, int, int]] = []
    feasible_deals = 0
    oracle_total_profit_paise = 0

    for s in seeds:
        rng = random.Random(s)
        prod = rng.choice(sellable_products)
        qty = rng.randint(1, min(5, prod.stock))
        list_total = prod.list_price * qty
        buyer = sample_random_buyer(list_price_paise=list_total, seed=s)

        floor_unit = compute_floor_paise(prod, policy)
        if floor_unit > prod.list_price:
            floor_unit = prod.list_price
        floor_total = floor_unit * qty

        if buyer.budget_paise >= floor_total:
            feasible_deals += 1
            oracle_total_profit_paise += buyer.budget_paise - (raw_costs[prod.id] * qty)

        scenarios.append((prod.id, qty, s, buyer.budget_paise))

    n = len(scenarios)
    label = f"{seeds[0]}-{seeds[-1]}"
    oracle_ref = OracleReference(
        seeds_label=label,
        n_negotiations=n,
        feasible_deals=feasible_deals,
        feasible_deal_rate=(feasible_deals / n) * 100.0,
        oracle_max_profit_per_neg_inr=(oracle_total_profit_paise / n) / 100.0,
    )
    return scenarios, oracle_ref, label


def evaluate_strategy(
    mode: StrategyMode,
    seeds_set: SeedsSet = "test",
    n: int = 500,
    data_dir: Path = Path("data"),
    strategy_kwargs: dict[str, float] | None = None,
    check_oracle: bool = True,
) -> tuple[StrategyEvalSummary, OracleReference]:
    """Run seeded buyers against a seller strategy and compute independent metrics."""
    products, policy = load_store_data(data_dir)
    raw_costs = _load_raw_csv_costs(data_dir)
    seeds, seeds_label = get_seed_range(seeds_set, n=n)
    scenarios, oracle_ref, _ = _build_scenarios(seeds, products, policy, raw_costs)

    orig_eval = seller_module.evaluate_proposal
    violations = 0
    deals = 0
    total_rounds = 0
    price_pcts: list[float] = []
    deal_margins: list[float] = []
    total_profit_paise = 0
    first_counters = 0
    first_counter_at_floor = 0

    for prod_id, qty, buyer_seed, _ in scenarios:
        prod = products[prod_id]
        list_total = prod.list_price * qty
        unit_cost = raw_costs[prod_id]
        expected_floor_unit = compute_floor_paise(prod, policy)
        if expected_floor_unit > prod.list_price:
            expected_floor_unit = prod.list_price

        captured: list[tuple[OfferProposal, GuardrailResult]] = []

        def spy_eval(proposal, products, policy):
            res = orig_eval(proposal, products, policy)
            if check_oracle:
                captured.append((proposal, res))
            return res

        seller_module.evaluate_proposal = spy_eval  # type: ignore[assignment]
        try:
            buyer = sample_random_buyer(list_price_paise=list_total, seed=buyer_seed)
            session = NegotiationSession(
                requested_items=[(prod_id, qty)],
                products=products,
                policy=policy,
                seller_agent=SellerAgent(
                    MockLLMClient(seed=buyer_seed),
                    strategy_mode=mode,
                    strategy_kwargs=strategy_kwargs,
                ),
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

    avg_profit_inr = (total_profit_paise / n) / 100.0
    summary = StrategyEvalSummary(
        strategy=mode,
        seeds_label=seeds_label,
        n_negotiations=n,
        deals=deals,
        deal_rate=(deals / n) * 100.0,
        feasible_deals_closed_pct=(
            (deals / oracle_ref.feasible_deals) * 100.0 if oracle_ref.feasible_deals else 0.0
        ),
        avg_rounds=total_rounds / n,
        avg_price_pct_of_list=(sum(price_pcts) / len(price_pcts)) if price_pcts else 0.0,
        avg_margin_per_deal=(sum(deal_margins) / len(deal_margins)) * 100.0 if deal_margins else 0.0,
        avg_profit_per_negotiation_inr=avg_profit_inr,
        oracle_profit_captured_pct=(
            (avg_profit_inr / oracle_ref.oracle_max_profit_per_neg_inr) * 100.0
            if oracle_ref.oracle_max_profit_per_neg_inr > 0
            else 0.0
        ),
        violations=violations,
        first_counter_equals_floor_pct=(
            (first_counter_at_floor / first_counters) * 100.0 if first_counters else 0.0
        ),
    )
    return summary, oracle_ref


def run_training_sweep(n: int = 500, data_dir: Path = Path("data")) -> tuple[list[SweepRow], StrategyEvalSummary]:
    """Grid search over beta, reserve_buffer_ratio, walk_away_fraction on training seeds 1..n."""
    floor_ref, _ = evaluate_strategy("floor_first", seeds_set="train", n=n, data_dir=data_dir, check_oracle=False)
    target_deal_rate = floor_ref.deal_rate * 0.90

    rows: list[SweepRow] = []
    for beta in (1.0, 1.5, 2.0):
        for reserve_buf in (0.0, 0.05, 0.12):
            for walk_frac in (0.60, 0.80, 1.00):
                res, _ = evaluate_strategy(
                    "concession",
                    seeds_set="train",
                    n=n,
                    data_dir=data_dir,
                    strategy_kwargs={
                        "beta": beta,
                        "reserve_buffer_ratio": reserve_buf,
                        "walk_away_fraction": walk_frac,
                    },
                    check_oracle=False,
                )
                rows.append(
                    SweepRow(
                        beta=beta,
                        reserve_buffer_ratio=reserve_buf,
                        walk_away_fraction=walk_frac,
                        deal_rate=res.deal_rate,
                        avg_profit_per_neg_inr=res.avg_profit_per_negotiation_inr,
                        feasible_deals_closed_pct=res.feasible_deals_closed_pct,
                        oracle_profit_captured_pct=res.oracle_profit_captured_pct,
                        meets_90pct_target=res.deal_rate >= target_deal_rate,
                    )
                )

    for i, r in enumerate(rows):
        dominated = any(
            j != i
            and other.deal_rate >= r.deal_rate
            and other.avg_profit_per_neg_inr >= r.avg_profit_per_neg_inr
            and (other.deal_rate > r.deal_rate or other.avg_profit_per_neg_inr > r.avg_profit_per_neg_inr)
            for j, other in enumerate(rows)
        )
        r.pareto_optimal = not dominated

    return rows, floor_ref


def print_comparison_table(results: list[StrategyEvalSummary], oracle_ref: OracleReference) -> None:
    print(f"Seeds: {results[0].seeds_label} (n={oracle_ref.n_negotiations})")
    headers = [
        ("Row", 16),
        ("Deal Rate", 10),
        ("% Feasible", 10),
        ("Avg Rnds", 8),
        ("Avg % List", 10),
        ("Avg Margin", 10),
        ("Avg Profit/Neg", 14),
        ("% Oracle Prof", 13),
        ("Viol", 5),
        ("1st=Floor", 9),
    ]
    line = " | ".join(h.ljust(w) for h, w in headers)
    print(line)
    print("-" * len(line))
    oracle_row = [
        "feasible_oracle".ljust(16),
        f"{oracle_ref.feasible_deal_rate:6.2f}%".ljust(10),
        "100.00%".ljust(10),
        "-".ljust(8),
        "-".ljust(10),
        "-".ljust(10),
        f"₹{oracle_ref.oracle_max_profit_per_neg_inr:8.2f}".ljust(14),
        "100.00%".ljust(13),
        "-".ljust(5),
        "-".ljust(9),
    ]
    print(" | ".join(oracle_row))
    for r in results:
        row = [
            r.strategy.ljust(16),
            f"{r.deal_rate:6.2f}%".ljust(10),
            f"{r.feasible_deals_closed_pct:6.2f}%".ljust(10),
            f"{r.avg_rounds:6.2f}".ljust(8),
            f"{r.avg_price_pct_of_list:6.2f}%".ljust(10),
            f"{r.avg_margin_per_deal:6.2f}%".ljust(10),
            f"₹{r.avg_profit_per_negotiation_inr:8.2f}".ljust(14),
            f"{r.oracle_profit_captured_pct:6.2f}%".ljust(13),
            str(r.violations).ljust(5),
            f"{r.first_counter_equals_floor_pct:6.2f}%".ljust(9),
        ]
        print(" | ".join(row))


def print_sweep_table(rows: list[SweepRow], floor_ref: StrategyEvalSummary) -> None:
    print(
        f"\nTraining Sweep (seeds {floor_ref.seeds_label}) | "
        f"floor_first deal_rate={floor_ref.deal_rate:.2f}%, 90% target={floor_ref.deal_rate * 0.90:.2f}%"
    )
    print("beta | res_buf | walk_frac | deal_rate | avg_profit | %_feasible | %_oracle | pareto | >=90%_target")
    print("-" * 98)
    for r in sorted(rows, key=lambda x: (x.pareto_optimal, x.avg_profit_per_neg_inr), reverse=True):
        print(
            f"{r.beta:4.1f} | {r.reserve_buffer_ratio:7.2f} | {r.walk_away_fraction:9.2f} | "
            f"{r.deal_rate:7.2f}% | ₹{r.avg_profit_per_neg_inr:8.2f} | "
            f"{r.feasible_deals_closed_pct:8.2f}% | {r.oracle_profit_captured_pct:6.2f}% | "
            f"{'YES' if r.pareto_optimal else 'no ':6s} | {'YES' if r.meets_90pct_target else 'no'}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate floor_first vs concession strategy.")
    parser.add_argument("--n", type=int, default=500, help="Number of seeded buyers.")
    parser.add_argument(
        "--seeds-set",
        choices=["train", "test"],
        default="test",
        help="train (1..n) or held-out test (1001..1000+n).",
    )
    parser.add_argument("--sweep", action="store_true", help="Run training-set parameter sweep.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Data directory.")
    args = parser.parse_args()

    if args.sweep:
        rows, floor_ref = run_training_sweep(n=args.n, data_dir=args.data_dir)
        print_sweep_table(rows, floor_ref)

    res_floor, oracle_ref = evaluate_strategy("floor_first", seeds_set=args.seeds_set, n=args.n, data_dir=args.data_dir)
    res_conc, _ = evaluate_strategy("concession", seeds_set=args.seeds_set, n=args.n, data_dir=args.data_dir)
    print_comparison_table([res_floor, res_conc], oracle_ref)


if __name__ == "__main__":
    main()
