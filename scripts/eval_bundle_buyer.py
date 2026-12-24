"""Evaluate BundleBuyer with bundles disabled vs enabled on fresh seeds 3001-3500."""

from pathlib import Path
import random

from backend.app.agents.buyers import BundleBuyer
from backend.app.agents.seller import SellerAgent
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.eval_strategy import _load_raw_csv_costs
from backend.app.llm.mock import MockLLMClient


def main() -> None:
    products, policy = load_store_data()
    raw_costs = _load_raw_csv_costs(Path("data"))
    sellable = [p for p in products.values() if p.stock >= 1]
    seeds = list(range(3001, 3501))

    for bundles_on in (False, True):
        deals = 0
        bundle_deals = 0
        profit_paise = 0
        for s in seeds:
            rng = random.Random(s)
            prod = rng.choice(sellable)
            qty = rng.randint(1, min(3, prod.stock))
            budget = int(round(prod.list_price * qty * rng.uniform(0.75, 1.15)))
            buyer = BundleBuyer(prod.list_price * qty, budget, seed=s)
            sess = NegotiationSession(
                [(prod.id, qty)],
                products,
                policy,
                SellerAgent(MockLLMClient(seed=s), strategy_mode="concession", enable_bundles=bundles_on),
            )
            last_offer = None
            while sess.status == "active":
                nr = sess.round_number + 1
                if nr > policy.round_limit:
                    break
                bt = buyer.respond(nr, policy.round_limit, last_offer)
                st = sess.step(bt.text, bt.offer_paise, bt.walks_away)
                if st is not None and st.final_action == "counter":
                    last_offer = st.final_price_paise
            if sess.status == "deal":
                deals += 1
                last_turn = sess.turns[-1]
                if len(last_turn.ask_bands) > 1:
                    bundle_deals += 1
                cost_total = sum(
                    raw_costs[pid] * (qty if pid == prod.id else 1)
                    for pid in (last_turn.ask_bands.keys() if last_turn.ask_bands else [prod.id])
                )
                profit_paise += sess.final_total_paise - cost_total
        n = len(seeds)
        print(
            f"enable_bundles={str(bundles_on):5s} | deal_rate={deals/n*100:5.2f}% | "
            f"bundle_share_of_deals={(bundle_deals/deals*100 if deals else 0):5.2f}% | "
            f"avg_profit=Rs{(profit_paise/n)/100:7.2f}"
        )


if __name__ == "__main__":
    main()
