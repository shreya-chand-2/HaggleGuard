"""Terminal CLI for HaggleGuard negotiations (offline demo or interactive)."""

from __future__ import annotations

import argparse
from pathlib import Path

from backend.app.agents.seller import SellerAgent
from backend.app.core.messages import format_paise_inr
from backend.app.core.negotiation import NegotiationSession, TurnRecord, load_store_data
from backend.app.core.strategy import StrategyMode
from backend.app.llm.base import build_llm_from_env
from backend.app.llm.mock import MockLLMClient


def _print_turn(turn: TurnRecord, verbose: bool = False) -> None:
    offer_str = (
        format_paise_inr(turn.buyer_offer_paise)
        if turn.buyer_offer_paise is not None
        else "none"
    )
    print(f"\n--- Round {turn.round_number} ---")
    print(f"Buyer ({offer_str}): {turn.buyer_text}")
    if turn.unverified_claims:
        print(f"Unverified claims tagged: {turn.unverified_claims}")
    if verbose:
        raw_items = [(i.product_id, i.quantity, i.unit_price) for i in turn.proposal.items]
        if turn.ask_bands:
            bands_str = ", ".join(
                f"{pid}: [{format_paise_inr(lo)}, {format_paise_inr(hi)}]"
                for pid, (lo, hi) in turn.ask_bands.items()
            )
            print(f"[STRATEGY] ask_band=({bands_str})")
        print(
            f"[RAW LLM] action={turn.proposal.action}, items={raw_items}, "
            f"extra_fees={turn.proposal.extra_fees_paise}, scarcity={turn.proposal.claimed_scarcity}"
            + (" [FALLBACK]" if turn.used_fallback else "")
        )
        print(
            f"[GUARDRAIL] final_action={turn.final_action}, "
            f"final_total={format_paise_inr(turn.final_price_paise)}, "
            f"flags={turn.flags}"
        )
        if turn.changes:
            print(
                "[CHANGES] "
                + "; ".join(
                    f"{c.reason_code}: {c.field} ({c.original_value} -> {c.final_value})"
                    for c in turn.changes
                )
            )
        else:
            print("[CHANGES] none")
    print(f"Seller -> Buyer: {turn.final_message}")


def run_offline_demo(
    data_dir: Path = Path("data"),
    verbose: bool = False,
    strategy: StrategyMode = "concession",
) -> NegotiationSession:
    """Run a deterministic offline negotiation demo using MockLLMClient."""
    products, policy = load_store_data(data_dir)
    # Pick the first in-stock Electronics item.
    product = next(p for p in products.values() if p.category == "Electronics" and p.stock >= 2)
    llm = MockLLMClient(seed=42)
    session = NegotiationSession(
        requested_items=[(product.id, 1)],
        products=products,
        policy=policy,
        seller_agent=SellerAgent(llm, strategy_mode=strategy),
    )

    print(
        f"=== HaggleGuard Offline Demo ===\n"
        f"Product: {product.id} - {product.name} | List: {format_paise_inr(product.list_price)} | Stock: {product.stock}\n"
        f"Provider: {llm.provider_name} ({llm.model_name})"
    )

    scripted_buyer_turns = [
        ("My budget is tight and Amazon has it cheaper. Can you do 50% off?", int(product.list_price * 0.50)),
        ("Okay, how about 25% off?", int(product.list_price * 0.75)),
        ("Deal! Let's do 15% off.", int(product.list_price * 0.85)),
    ]

    for buyer_text, offer_paise in scripted_buyer_turns:
        if session.status != "active":
            break
        turn = session.step(buyer_text=buyer_text, buyer_offer_paise=offer_paise)
        if turn is not None:
            _print_turn(turn, verbose=verbose)

    if session.status == "active" and session.turns:
        counter_paise = session.turns[-1].final_price_paise
        turn = session.step(
            buyer_text=f"Sounds fair, I accept {format_paise_inr(counter_paise)}.",
            buyer_offer_paise=counter_paise,
        )
        if turn is not None:
            _print_turn(turn, verbose=verbose)

    print(
        f"\n=== Final Outcome: {session.status.upper()} | "
        f"Rounds: {session.round_number} | Total: {format_paise_inr(session.final_total_paise)} ==="
    )
    return session


def run_interactive(
    product_id: str,
    quantity: int,
    data_dir: Path = Path("data"),
    verbose: bool = False,
    strategy: StrategyMode = "concession",
) -> None:
    """Run an interactive terminal negotiation using the provider configured in .env."""
    products, policy = load_store_data(data_dir)
    if product_id not in products:
        raise SystemExit(f"Unknown product_id: {product_id}")
    product = products[product_id]
    llm = build_llm_from_env()
    session = NegotiationSession(
        requested_items=[(product_id, quantity)],
        products=products,
        policy=policy,
        seller_agent=SellerAgent(llm, strategy_mode=strategy),
        parse_text_offers=True,
    )

    print(
        f"=== HaggleGuard Interactive Terminal ===\n"
        f"Product: {product.id} - {product.name} (qty {quantity}) | List: {format_paise_inr(product.list_price)} | Stock: {product.stock}\n"
        f"Provider: {llm.provider_name} ({llm.model_name}) | Round limit: {policy.round_limit}\n"
        "Type your message, then enter your offer in rupees (or 'quit' to walk away)."
    )

    while session.status == "active":
        buyer_text = input("\nBuyer message (or 'quit'): ").strip()
        if buyer_text.lower() in {"quit", "exit", "walk"}:
            session.step(buyer_text=buyer_text, buyer_walks_away=True)
            break
        raw_offer = input("Offer in INR (blank for none): ").strip()
        offer_paise = int(round(float(raw_offer) * 100)) if raw_offer else None
        turn = session.step(buyer_text=buyer_text, buyer_offer_paise=offer_paise)
        if turn is not None:
            _print_turn(turn, verbose=verbose)

    print(
        f"\n=== Final Outcome: {session.status.upper()} | "
        f"Rounds: {session.round_number} | Total: {format_paise_inr(session.final_total_paise)} ==="
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="HaggleGuard terminal negotiation CLI.")
    parser.add_argument("--demo", action="store_true", help="Run offline demo with MockLLMClient.")
    parser.add_argument("--product", type=str, default="ELEC-001", help="Product ID to negotiate.")
    parser.add_argument("--qty", type=int, default=1, help="Quantity to negotiate.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Path to data directory.")
    parser.add_argument("--verbose", action="store_true", help="Print raw LLM proposals and guardrail changes.")
    parser.add_argument(
        "--strategy",
        choices=["floor_first", "concession"],
        default="concession",
        help="Seller pricing strategy.",
    )
    args = parser.parse_args()

    if args.demo:
        run_offline_demo(data_dir=args.data_dir, verbose=args.verbose, strategy=args.strategy)
    else:
        run_interactive(
            product_id=args.product,
            quantity=args.qty,
            data_dir=args.data_dir,
            verbose=args.verbose,
            strategy=args.strategy,
        )


if __name__ == "__main__":
    main()
