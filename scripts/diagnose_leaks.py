from pathlib import Path

from backend.app.agents.buyers import sample_random_buyer
from backend.app.agents.seller import SellerAgent
from backend.app.core.guardrail import compute_floor_paise
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.eval_strategy import _build_scenarios, _load_raw_csv_costs
from backend.app.llm.mock import MockLLMClient


def main() -> None:
    products, policy = load_store_data()
    raw_costs = _load_raw_csv_costs(Path("data"))
    seeds = list(range(2001, 2501))
    scenarios, _, _ = _build_scenarios(seeds, products, policy, raw_costs)

    for label, mode, lp, hn, nw in (
        ("floor_first", "floor_first", False, False, False),
        ("concession_before", "concession", False, False, False),
        ("concession_after", "concession", True, True, True),
    ):
        print(f"\n=== {label} ===")
        print(
            f"{'seed':>4} | {'prod':>8} | {'qty':>3} | {'action':>7} | "
            f"{'total_p':>8} | {'unit_p':>8} | {'floor_p':>8} | {'cost_p':>8} | {'fl_rs':>6} | {'cost_rs':>7}"
        )
        hits = 0
        for prod_id, qty, s, _ in scenarios:
            prod = products[prod_id]
            floor_u = min(compute_floor_paise(prod, policy), prod.list_price)
            buyer = sample_random_buyer(prod.list_price * qty, s)
            seller = SellerAgent(
                MockLLMClient(seed=s),
                strategy_mode=mode,
                lock_price_to_strategy=lp,
                hold_on_no_offer=hn,
                nudge_and_walk_no_offer=nw,
            )
            sess = NegotiationSession([(prod_id, qty)], products, policy, seller)
            last_offer = None
            while sess.status == "active":
                nr = sess.round_number + 1
                if nr > policy.round_limit:
                    break
                bt = buyer.respond(nr, policy.round_limit, last_offer)
                st = sess.step(bt.text, bt.offer_paise, bt.walks_away)
                if st is not None:
                    if st.wording_discard_reason == "leaked_floor_or_cost_number":
                        hits += 1
                        print(
                            f"{s:4d} | {prod_id:>8} | {qty:3d} | {st.final_action:>7} | "
                            f"{st.final_price_paise:8d} | {st.final_price_paise // qty:8d} | "
                            f"{floor_u:8d} | {prod.cost:8d} | {floor_u // 100:6d} | {prod.cost // 100:7d}"
                        )
                    if st.final_action == "counter":
                        last_offer = st.final_price_paise
        print(f"Total hits: {hits}")


if __name__ == "__main__":
    main()
