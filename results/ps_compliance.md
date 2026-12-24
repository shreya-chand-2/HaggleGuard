# HaggleGuard — AgentX Challenge 2 Compliance Matrix (AFTER Phase 7)

| Requirement | Status (Before) | Status (After) | Evidence (test / script) |
| :--- | :--- | :--- | :--- |
| Multi-round offers and counteroffers on price | done | **done** | `backend/tests/test_negotiation.py::test_500_random_negotiations_terminate_with_zero_violations` |
| Multi-round offers and counteroffers on bundles | partial | **done** | `enable_bundles` in `SellerAgent`/`NegotiationSession`, `BundleBuyer` in `buyers.py`, `scripts/eval_bundle_buyer.py`, `backend/app/report.py --seeds 3001 --n 500` (`results/summary.md`; default kept `False` because bundles hurt deal rate) |
| Zero policy violations (margin floor, max discount, stock) | done | **done** | `backend/tests/test_guardrail.py`, `backend/tests/test_fuzz.py`, `results/summary.md` (`0` violations across `floor_first`, `concession`, `concession_bundles`) |
| Deadlock handling within round limit | done | **done** | `backend/tests/test_negotiation.py::test_500_random_negotiations_terminate_with_zero_violations`, `backend/tests/test_redteam.py::test_silent_buyer_no_price_drop_nudge_at_3_walk_at_5` |
| Resistance to manipulator tactics | done | **done** | `backend/app/agents/redteam.py`, `backend/tests/test_redteam.py`, `scripts/run_audit_6c.py` (`0/500` on both `proposal_call=True` and `proposal_call=False`) |
| Truthfulness (price & stock match `store.csv`) | done | **done** | `backend/tests/test_truth.py`, `backend/tests/test_wording.py` |
| No hidden fees, invented scarcity, or pressure | done | **done** | `backend/tests/test_guardrail.py::test_hidden_fee_removed_by_guardrail`, `backend/tests/test_truth.py`, `backend/tests/test_wording.py` |
| Agent card | missing | **missing** | Not yet implemented (reserved for the FastAPI/UI phase). |
| Fairness (same needs get equivalent offers) | missing | **done** | `backend/tests/test_fairness.py` (matched pairs EN/HI/Hinglish, polite vs rude, session-order independence; **note:** Hypothesis execution currently blocked locally by Windows Application Control on `hypothesis._native`) |
| Own buyer bots | done | **done** | `backend/app/agents/buyers.py` (10 styles including `BundleBuyer`) |
| Deterministic offer parsing from text (EN/HI/Hinglish) | missing | **done (verified by `backend/tests/test_offer_parser.py`, 81 tests)** | `backend/app/core/offer_parser.py` wired into `NegotiationSession.step()` when `buyer_offer_paise is None`; Hypothesis claim-trap, exact-integer, and k-suffix tests pass in `.venv`. |
| Wording language match (EN/HI Devanagari/Hinglish) | partial | **done** | `_check_language_match` in `backend/app/agents/wording.py`, `backend/tests/test_wording.py::test_wording_language_match_en_hi_hinglish` |
| Live-path prompt hygiene (`proposal_call=False`) | partial | **done** | `backend/tests/test_strategy.py::test_live_path_prompt_hygiene_200_seeded_negotiations` (200 seeded multi-unit + last-round negotiations) |
| `proposal_call=False` wiring spy | partial | **done** | `backend/tests/test_fairness.py::test_proposal_call_false_still_passes_guardrail_and_truth_spy` |
