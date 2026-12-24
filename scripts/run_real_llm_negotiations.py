"""Run scripted real-LLM negotiations (Hinglish and Hindi) with 429 circuit breaker.

Never prints or logs API keys. Rate-limited to <= 10 requests per minute.
"""

from __future__ import annotations

import argparse
import time
from collections import Counter

from backend.app.agents.seller import SellerAgent
from backend.app.core.messages import format_paise_inr
from backend.app.core.negotiation import NegotiationSession, load_store_data
from backend.app.llm.base import build_llm_from_env

SLEEP_SECONDS = 6.2  # <= 10 RPM
MAX_CONSECUTIVE_429 = 3


def run_scripted_negotiation(
    label: str,
    turns: list[tuple[str, int | None]],
    llm,
    products: dict,
    policy,
    prod_id: str,
    proposal_call: bool = False,
) -> tuple[int, int, Counter[str], bool]:
    print(f"\n=== Real-LLM Negotiation: {label} ({prod_id}, proposal_call={proposal_call}) ===", flush=True)
    sess = NegotiationSession(
        [(prod_id, 1)],
        products,
        policy,
        SellerAgent(
            llm,
            strategy_mode="concession",
            enable_llm_wording=True,
            proposal_call=proposal_call,
        ),
    )
    completed = 0
    llm_wording = 0
    discards: Counter[str] = Counter()
    consec_429 = 0
    stopped_early = False

    for idx, (text, offer) in enumerate(turns, start=1):
        if sess.status != "active":
            break
        t = sess.step(buyer_text=text, buyer_offer_paise=offer)
        if t is None:
            break
        completed += 1
        if t.wording_source == "llm":
            llm_wording += 1
        elif t.wording_discard_reason:
            discards[t.wording_discard_reason] += 1

        print(
            f"R{t.round_number} | intent={t.buyer_intent} | action={t.final_action} "
            f"| price={format_paise_inr(t.final_price_paise)} | wording={t.wording_source} "
            f"| discard={t.wording_discard_reason} | latency={t.latency_ms:.0f}ms\n"
            f"   Buyer:  {text}\n"
            f"   Seller: {t.final_message}",
            flush=True,
        )

        is_429 = t.fallback_reason == "http_429" or t.wording_discard_reason == "http_429"
        if is_429:
            consec_429 += 1
            if consec_429 >= MAX_CONSECUTIVE_429:
                print(
                    f"CIRCUIT BREAKER TRIGGERED: {consec_429} consecutive HTTP 429s.",
                    flush=True,
                )
                stopped_early = True
                break
        else:
            consec_429 = 0

        if sess.status == "active" and idx < len(turns):
            time.sleep(SLEEP_SECONDS)

    print(
        f"Outcome: {sess.status.upper()} | rounds={sess.round_number} "
        f"| total={format_paise_inr(sess.final_total_paise)} "
        f"| llm_wording={llm_wording}/{completed} | discards={dict(discards)}",
        flush=True,
    )
    return completed, llm_wording, discards, stopped_early


def main() -> None:
    parser = argparse.ArgumentParser(description="Run scripted real-LLM negotiations.")
    parser.add_argument("--product", type=str, default="ELEC-001", help="Product ID.")
    parser.add_argument(
        "--langs",
        choices=["hinglish_hindi", "en_hinglish"],
        default="hinglish_hindi",
        help="Which scripted negotiations to run.",
    )
    parser.add_argument(
        "--proposal-call",
        action="store_true",
        help="Enable the extra LLM proposal call (default off for live runs).",
    )
    args = parser.parse_args()

    products, policy = load_store_data()
    prod = products[args.product]
    llm = build_llm_from_env()
    llm.max_retries = 0
    print(
        f"Probe: provider={llm.provider_name}, model={llm.model_name}, "
        f"product={prod.id}, proposal_call={args.proposal_call}",
        flush=True,
    )

    probe_sess = NegotiationSession(
        [(prod.id, 1)],
        products,
        policy,
        SellerAgent(
            llm,
            strategy_mode="concession",
            enable_llm_wording=True,
            proposal_call=args.proposal_call,
        ),
    )
    pt = probe_sess.step("Hello", buyer_offer_paise=int(prod.list_price * 0.70))
    assert pt is not None
    print(
        f"Probe result: wording={pt.wording_source} | discard={pt.wording_discard_reason} "
        f"| fallback={pt.fallback_reason} | latency={pt.latency_ms:.0f}ms",
        flush=True,
    )
    if pt.fallback_reason == "http_429" or pt.wording_discard_reason == "http_429":
        print("Quota probe hit HTTP 429; aborting full real-LLM run.", flush=True)
        return
    time.sleep(SLEEP_SECONDS)

    hg_turns = [
        ("Bhai iske specs kya hain?", None),
        ("Yaar ₹1,900 mein de do.", 190_000),
        ("Thik hai ₹2,200?", 220_000),
        ("₹2,400 mein maan jao please.", 240_000),
        ("Mera offer ₹2,550 hai.", 255_000),
        ("Chalo ₹2,650?", 265_000),
        ("₹2,720 de sakta hoon.", 272_000),
        ("₹2,800 chalega?", 280_000),
    ]

    hi_turns = [
        ("नमस्ते, इसके स्पेक्स क्या हैं?", None),
        ("क्या आप ₹1,900 में दे सकते हैं?", 190_000),
        ("ठीक है, ₹2,200?", 220_000),
        ("कृपया ₹2,400 में मान जाइए।", 240_000),
        ("मेरा प्रस्ताव ₹2,550 है।", 255_000),
        ("चलिए ₹2,650?", 265_000),
        ("मैं ₹2,720 दे सकता हूँ।", 272_000),
        ("क्या ₹2,800 चलेगा?", 280_000),
    ]

    en_turns = [
        ("Hi, what are the specs?", None),
        ("Can you do ₹1,800?", 180_000),
        ("How about ₹2,100?", 210_000),
        ("Okay, ₹2,350?", 235_000),
        ("I can go up to ₹2,500.", 250_000),
        ("Best I can do is ₹2,620.", 262_000),
        ("Alright, ₹2,700 works for me.", 270_000),
        ("Can we settle at ₹2,800?", 280_000),
    ]

    if args.langs == "hinglish_hindi":
        seq = [("Hinglish", hg_turns), ("Hindi", hi_turns)]
    else:
        seq = [("English", en_turns), ("Hinglish", hg_turns)]

    total_c = 0
    total_w = 0
    total_discards: Counter[str] = Counter()
    for idx, (label, turns) in enumerate(seq):
        if idx > 0:
            time.sleep(SLEEP_SECONDS)
        c, w, d, stopped = run_scripted_negotiation(
            label, turns, llm, products, policy, prod.id, proposal_call=args.proposal_call
        )
        total_c += c
        total_w += w
        total_discards += d
        if stopped:
            break

    pct = (total_w / total_c * 100.0) if total_c else 0.0
    print(
        f"\nGrand Totals: completed={total_c} | llm_wording={total_w}/{total_c} ({pct:.1f}%) "
        f"| discards={dict(total_discards)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
