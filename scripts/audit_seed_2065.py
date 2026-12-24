from backend.app.agents.buyers import sample_random_buyer
from backend.app.agents.seller import SellerAgent
from backend.app.core.guardrail import compute_floor_paise
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.llm.mock import MockLLMClient


def main() -> None:
    products, policy = load_store_data()
    prod = products["ELEC-085"]
    qty = 5
    floor_u = compute_floor_paise(prod, policy)
    print(f"ELEC-085: list={prod.list_price} cost={prod.cost} floor_raw={floor_u} stock={prod.stock}")
    buyer = sample_random_buyer(prod.list_price * qty, 2065)
    print(f"seed 2065 buyer: style={buyer.style}, budget={buyer.budget_paise}")
    sess = NegotiationSession([(prod.id, qty)], products, policy, SellerAgent(MockLLMClient(seed=2065)))
    last_offer = None
    while sess.status == "active":
        nr = sess.round_number + 1
        if nr > policy.round_limit:
            break
        bt = buyer.respond(nr, policy.round_limit, last_offer)
        st = sess.step(bt.text, bt.offer_paise, bt.walks_away)
        if st is not None:
            print(
                f"R{st.round_number}: buyer_offer={bt.offer_paise} -> action={st.final_action}, "
                f"total={st.final_price_paise}, unit={st.final_price_paise // qty}, "
                f"ask_bands={st.ask_bands}"
            )
            if st.final_action == "counter":
                last_offer = st.final_price_paise


if __name__ == "__main__":
    main()
