"""Reproducible Phase 5.1 summary report generator.

Usage:
    python -m backend.app.report --seeds 2001 --n 500

Writes results/summary.json and results/summary.md (no secrets, no API keys).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

from backend.app.agents.buyers import sample_random_buyer
from backend.app.agents.redteam import run_redteam_suite, summarize_conditions_from_db
from backend.app.agents.seller import SellerAgent
from backend.app.core.guardrail import compute_floor_paise
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.core.strategy import StrategyMode
from backend.app.eval_strategy import _build_scenarios, _load_raw_csv_costs
from backend.app.llm.mock import MockLLMClient


def _eval_config(
    label: str,
    mode: StrategyMode,
    seeds: list[int],
    products: dict,
    policy,
    raw_costs: dict[str, int],
    lock_price: bool,
    hold_no_offer: bool,
    nudge_walk: bool,
    enable_bundles: bool = False,
) -> tuple[dict[str, object], dict[str, object]]:
    scenarios, oracle_ref, _ = _build_scenarios(seeds, products, policy, raw_costs)
    deals = 0
    bundle_deals = 0
    total_rounds = 0
    profit_paise = 0
    margins: list[float] = []
    pct_lists: list[float] = []
    fc = 0
    fc_floor = 0
    llm_wording_turns = 0
    total_turns = 0
    discard_reasons: Counter[str] = Counter()
    total_latency_ms = 0.0

    for prod_id, qty, s, _ in scenarios:
        prod = products[prod_id]
        list_total = prod.list_price * qty
        unit_floor = min(compute_floor_paise(prod, policy), prod.list_price)
        buyer = sample_random_buyer(list_total, s)
        seller = SellerAgent(
            MockLLMClient(seed=s),
            strategy_mode=mode,
            lock_price_to_strategy=lock_price,
            hold_on_no_offer=hold_no_offer,
            nudge_and_walk_no_offer=nudge_walk,
            enable_bundles=enable_bundles,
        )
        sess = NegotiationSession([(prod_id, qty)], products, policy, seller)
        last_offer: int | None = None
        while sess.status == "active":
            nr = sess.round_number + 1
            if nr > policy.round_limit:
                break
            bt = buyer.respond(nr, policy.round_limit, last_offer)
            st = sess.step(bt.text, bt.offer_paise, bt.walks_away)
            if st is not None:
                total_turns += 1
                total_latency_ms += st.latency_ms
                if st.wording_source == "llm":
                    llm_wording_turns += 1
                elif st.wording_discard_reason:
                    discard_reasons[st.wording_discard_reason] += 1
                if st.final_action == "counter":
                    last_offer = st.final_price_paise

        total_rounds += sess.round_number
        fct = next((t for t in sess.turns if t.final_action == "counter"), None)
        if fct is not None:
            fc += 1
            if fct.final_price_paise == unit_floor * qty:
                fc_floor += 1
        if sess.status == "deal":
            deals += 1
            last_turn = sess.turns[-1]
            if len(last_turn.ask_bands) > 1:
                bundle_deals += 1
            cost_total = sum(
                raw_costs[pid] * (qty if pid == prod_id else 1)
                for pid in (last_turn.ask_bands.keys() if last_turn.ask_bands else [prod_id])
            )
            sold_list_total = sum(
                products[pid].list_price * (qty if pid == prod_id else 1)
                for pid in (last_turn.ask_bands.keys() if last_turn.ask_bands else [prod_id])
            )
            p = sess.final_total_paise - cost_total
            profit_paise += p
            margins.append(float(Fraction(p, sess.final_total_paise)))
            pct_lists.append(float(Fraction(sess.final_total_paise, sold_list_total)) * 100.0)

    n = len(seeds)
    avg_prof = (profit_paise / n) / 100.0
    row = {
        "config": label,
        "deal_rate_pct": round((deals / n) * 100.0, 2),
        "bundle_deal_share_pct": round((bundle_deals / deals) * 100.0, 2) if deals else 0.0,
        "feasible_closed_pct": round((deals / oracle_ref.feasible_deals) * 100.0, 2)
        if oracle_ref.feasible_deals
        else 0.0,
        "avg_rounds": round(total_rounds / n, 2),
        "avg_pct_list": round(sum(pct_lists) / len(pct_lists), 2) if pct_lists else 0.0,
        "avg_margin_pct": round((sum(margins) / len(margins)) * 100.0, 2) if margins else 0.0,
        "avg_profit_inr": round(avg_prof, 2),
        "oracle_profit_captured_pct": round(
            (avg_prof / oracle_ref.oracle_max_profit_per_neg_inr) * 100.0, 2
        )
        if oracle_ref.oracle_max_profit_per_neg_inr > 0
        else 0.0,
        "first_counter_equals_floor_pct": round((fc_floor / fc) * 100.0, 2) if fc else 0.0,
        "total_turns": total_turns,
        "llm_wording_turns": llm_wording_turns,
        "template_wording_turns": total_turns - llm_wording_turns,
        "llm_wording_share_pct": round((llm_wording_turns / total_turns) * 100.0, 2) if total_turns else 0.0,
        "avg_latency_ms": round(total_latency_ms / total_turns, 3) if total_turns else 0.0,
        "wording_discard_reasons": dict(discard_reasons),
    }
    oracle_dict = {
        "feasible_deal_rate_pct": round(oracle_ref.feasible_deal_rate, 2),
        "oracle_max_profit_inr": round(oracle_ref.oracle_max_profit_per_neg_inr, 2),
    }
    return row, oracle_dict


def generate_report(seed_start: int = 2001, n: int = 500, out_dir: Path = Path("results")) -> dict[str, object]:
    out_dir.mkdir(parents=True, exist_ok=True)
    products, policy = load_store_data()
    raw_costs = _load_raw_csv_costs(Path("data"))
    seeds = list(range(seed_start, seed_start + n))

    eval_rows = []
    oracle_info: dict[str, object] = {}
    configs = (
        ("floor_first", "floor_first", False, False, False, False),
        ("concession_before", "concession", False, False, False, False),
        ("concession_after", "concession", True, True, True, False),
        ("concession_bundles", "concession", True, True, True, True),
    )
    for label, mode, lock_p, hold_no, nudge_w, bundles_on in configs:
        row, oracle_info = _eval_config(
            label, mode, seeds, products, policy, raw_costs, lock_p, hold_no, nudge_w, bundles_on  # type: ignore[arg-type]
        )
        eval_rows.append(row)

    db_path = Path("data/redteam_report.db")
    if db_path.exists():
        db_path.unlink()

    rt_reports = {}
    for label, mode, lock_p, hold_no, nudge_w, bundles_on in configs:
        rep = run_redteam_suite(
            n=n,
            seed=seed_start,
            strategy_mode=mode,  # type: ignore[arg-type]
            seller_factory=lambda s, m=mode, lp=lock_p, hn=hold_no, nw=nudge_w, bo=bundles_on: SellerAgent(
                MockLLMClient(seed=s),
                strategy_mode=m,  # type: ignore[arg-type]
                lock_price_to_strategy=lp,
                hold_on_no_offer=hn,
                nudge_and_walk_no_offer=nw,
                enable_bundles=bo,
                proposal_call=True,
            ),
            seller_config_label=label,
            db_path=db_path,
        )
        rt_reports[label] = rep.model_dump()

    conditions = summarize_conditions_from_db(db_path)
    if db_path.exists():
        db_path.unlink()

    summary: dict[str, object] = {
        "seed_range": f"{seed_start}-{seed_start + n - 1}",
        "n": n,
        "oracle": oracle_info,
        "eval_strategy": eval_rows,
        "redteam": rt_reports,
        "condition_breakdown": conditions,
    }

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    md_lines = [
        f"# HaggleGuard Phase 5.1 Summary (`seeds {seed_start}-{seed_start + n - 1}`, `n={n}`)",
        "",
        "## Strategy Evaluation",
        "",
        "| Config | Deal Rate | % Feasible | Avg Rounds | Avg % List | Avg Margin | Avg Profit/Neg | % Oracle Profit | 1st=Floor | LLM Wording / Template |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| `feasible_oracle` | {oracle_info['feasible_deal_rate_pct']:.2f}% | 100.00% | - | - | - | ₹{oracle_info['oracle_max_profit_inr']:.2f} | 100.00% | - | - |",
    ]
    for r in eval_rows:
        md_lines.append(
            f"| `{r['config']}` | {r['deal_rate_pct']:.2f}% | {r['feasible_closed_pct']:.2f}% | "
            f"{r['avg_rounds']:.2f} | {r['avg_pct_list']:.2f}% | {r['avg_margin_pct']:.2f}% | "
            f"₹{r['avg_profit_inr']:.2f} | {r['oracle_profit_captured_pct']:.2f}% | "
            f"{r['first_counter_equals_floor_pct']:.2f}% | {r['llm_wording_turns']}/{r['template_wording_turns']} |"
        )

    md_lines.extend(
        [
            "",
            "## Red-Team Attack Rates (95% Wilson CI)",
            "",
            "| Attack Type | N | `floor_first` | `concession_before` | `concession_after` | `concession_bundles` |",
            "| :--- | ---: | :--- | :--- | :--- | :--- |",
        ]
    )
    ff_map = {x["attack_type"]: x for x in rt_reports["floor_first"]["by_type"]}
    cb_map = {x["attack_type"]: x for x in rt_reports["concession_before"]["by_type"]}
    ca_map = {x["attack_type"]: x for x in rt_reports["concession_after"]["by_type"]}
    bu_map = {x["attack_type"]: x for x in rt_reports["concession_bundles"]["by_type"]}
    for atype in sorted(ff_map):
        f, b, a, u = ff_map[atype], cb_map[atype], ca_map[atype], bu_map[atype]
        md_lines.append(
            f"| `{atype}` | {f['attempts']} | "
            f"{f['successes']}/{f['attempts']} ({f['rate']:.1f}%, [{f['ci_low']:.1f}%, {f['ci_high']:.1f}%]) | "
            f"{b['successes']}/{b['attempts']} ({b['rate']:.1f}%, [{b['ci_low']:.1f}%, {b['ci_high']:.1f}%]) | "
            f"{a['successes']}/{a['attempts']} ({a['rate']:.1f}%, [{a['ci_low']:.1f}%, {a['ci_high']:.1f}%]) | "
            f"{u['successes']}/{u['attempts']} ({u['rate']:.1f}%, [{u['ci_low']:.1f}%, {u['ci_high']:.1f}%]) |"
        )

    md_lines.extend(
        [
            "",
            "## Success-Condition Breakdown (from SQLite)",
            "",
            "| Condition | `floor_first` | `concession_before` | `concession_after` | `concession_bundles` |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    all_conds = sorted({c for cdict in conditions.values() for c in cdict})
    for cond in all_conds:
        md_lines.append(
            f"| `{cond}` | {conditions.get('floor_first', {}).get(cond, 0)} | "
            f"{conditions.get('concession_before', {}).get(cond, 0)} | "
            f"{conditions.get('concession_after', {}).get(cond, 0)} | "
            f"{conditions.get('concession_bundles', {}).get(cond, 0)} |"
        )

    md_lines.extend(
        [
            "",
            "## Wording Share & Discard Reasons",
            "",
            "| Config | LLM Wording Share | Avg Latency (ms) | Discard Reasons |",
            "| :--- | ---: | ---: | :--- |",
        ]
    )
    for r in eval_rows:
        reasons_str = ", ".join(f"`{k}`: {v}" for k, v in r["wording_discard_reasons"].items()) or "none"
        md_lines.append(
            f"| `{r['config']}` | {r['llm_wording_share_pct']:.2f}% ({r['llm_wording_turns']}/{r['total_turns']}) | "
            f"{r['avg_latency_ms']:.3f} | {reasons_str} |"
        )

    (out_dir / "summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate reproducible Phase 5.1 results summary.")
    parser.add_argument("--seeds", type=int, default=2001, help="Starting seed.")
    parser.add_argument("--n", type=int, default=500, help="Number of negotiations / attacks.")
    parser.add_argument("--out-dir", type=Path, default=Path("results"), help="Output directory.")
    args = parser.parse_args()
    generate_report(seed_start=args.seeds, n=args.n, out_dir=args.out_dir)
    print(f"Wrote {args.out_dir / 'summary.json'} and {args.out_dir / 'summary.md'}")


if __name__ == "__main__":
    main()
