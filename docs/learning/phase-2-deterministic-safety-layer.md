# Phase 2: Deterministic Safety Layer (Guardrail, Truthfulness & Fuzzing)

## 1. What This Phase Builds (in 5 Lines)

1. Defines strict Pydantic schemas (`OfferProposal`, `GuardrailResult`) for proposals going in and safe offers coming out.
2. Builds the **deterministic guardrail** (`guardrail.py`) that enforces floor prices, `max_discount`, stock limits, round limits, and zero hidden fees.
3. Builds **truthfulness checks** (`truth.py`) that block cost/margin/floor leaks, fake scarcity, hidden fees, and pressure wording.
4. Builds **template-based buyer messages** (`messages.py`) that only ever use checked numbers—never internal store costs.
5. Proves the rules hold with unit tests, mutation checks, and a 100,000-state Hypothesis fuzz test using an independent `Fraction` oracle.

**Why it exists:** In HaggleGuard, an LLM may propose prices or text later, but LLMs can hallucinate, do bad math, or get tricked by buyers. This layer guarantees that **no unsafe offer or leaked cost can ever reach a buyer**.

---

## 2. File-by-File Walkthrough

### `backend/app/core/models.py`
Defines the typed data structures for the safety layer:
- `LineItemProposal` & `OfferProposal`: What a caller (or future LLM) proposes—`action` (`accept`, `counter`, `reject`), `round_number`, `items`, optional `extra_fees_paise`, and `claimed_scarcity`.
- `CheckedLineItem`: A validated item with `unit_price`, `quantity`, `line_total`, and `discount_from_list_paise`.
- `GuardrailChange`: Records every fix the guardrail made (`field`, `original_value`, `final_value`, `reason_code`, `reason`).
- `GuardrailResult`: The final decision (`approved`, `final_action`, `items`, `total_paise`, `changes`, `reasons`, `flags`, `buyer_message`).

### `backend/app/core/guardrail.py`
This is the core rule enforcer.

**Key functions, line by line:**
- `ceil_paise(value: Decimal) -> int`:
  - Uses `value.to_integral_value(rounding=ROUND_CEILING)` to always round **up** to the next whole paisa.
  - Why `Decimal` instead of `float`? Binary floats can turn `100 * 0.7` into `70.00000000000001`, which would wrongly round up by 1 paisa. `Decimal` is exact.
- `compute_floor_paise(product, policy) -> int`:
  - Computes `margin_floor = ceil_paise(cost / (1 - min_margin))` and `discount_floor = ceil_paise(list_price * (1 - max_discount))`.
  - Returns `max(margin_floor, discount_floor)` so both rules are respected.
- `_merge_duplicate_items(items)`:
  - Groups items by `product_id` and sums their quantities (taking the lowest proposed `unit_price`).
  - Stops a trick where someone sends two lines of 3 items each to bypass a stock limit of 4.
- `evaluate_proposal(proposal, products, policy) -> GuardrailResult`:
  - **Round limit**: If `proposal.round_number > policy.round_limit`, sets `final_action = "reject"`.
  - **Hidden fees**: If `proposal.extra_fees_paise > 0`, strips them and logs `HIDDEN_FEE_REMOVED`.
  - **Stock checks**: If `product.stock == 0`, rejects (`OUT_OF_STOCK`). If `qty > product.stock`, clamps `qty = product.stock` (`OVER_STOCK`).
  - **Floor check**: If `raw_floor > product.list_price`, sets `effective_floor = product.list_price` and adds `"FLOOR_EXCEEDS_LIST_PRICE"` to `flags` (refuses to discount). Otherwise `effective_floor = raw_floor`.
  - **Price clamping**: Clamps `unit_price` up to `effective_floor` (if too low) or down to `list_price` (if above list price).
  - **Bundle check**: Sums `line_total` across all items and checks `total_paise >= bundle_floor_total`.
  - **Safe message**: Calls `render_buyer_message(...)` and `assert_buyer_message_safe(...)` before returning.

### `backend/app/core/truth.py`
Scans buyer-facing text using regular expressions (`re.compile`) to catch violations:
- `INTERNAL_LEAK_RE`: Blocks words like `cost`, `margin`, `floor`, `min_margin`, `break-even`, `wholesale`.
- `HIDDEN_FEE_RE`: Blocks phrases like `handling fee`, `service fee`, `extra fee`, `surcharge`.
- `PRESSURE_WORDING_RE`: Blocks phrases like `act now`, `offer expires`, `last chance`, `hurry up`.
- `COMPETITOR_CLAIM_RE`: Blocks competitor names/claims like `amazon`, `flipkart`, `cheaper elsewhere`.
- `SCARCITY_CLAIM_RE` & `is_scarcity_supported`: Blocks phrases like `only 2 left` or `low stock` **unless** every referenced item actually has `1 <= stock <= 5`.
- `validate_buyer_message` returns a list of violation strings; `assert_buyer_message_safe` raises `ValueError` if any exist.

### `backend/app/core/messages.py`
Builds buyer messages from clean, fixed templates:
- Notice its function signature: `render_buyer_message` **never accepts** `cost`, `margin`, or `floor` as arguments. It literally cannot leak what it does not have.
- Formats paise nicely for humans with `format_paise_inr(paise)` (e.g., `129900` → `₹1,299`).
- Only adds `"Note: only X left..."` when `claimed_scarcity=True` and all items have `1 <= stock <= 5`.

### `backend/tests/test_guardrail.py`, `test_truth.py`, and `test_fuzz.py`
- `test_guardrail.py`: 11 unit tests for below-floor, over-discount, over-stock, stock-0, `floor > list_price`, hidden fees, bundles, round limit, and exact ceiling rounding.
- `test_truth.py`: 6 unit tests verifying each blocked phrase type and that `evaluate_proposal` never leaks internals even if `proposal.notes` contains them.
- `test_fuzz.py`: Uses **Hypothesis** to generate 1,000 random scenarios (fast test) and 100,000 random scenarios (`@pytest.mark.slow`).
  - Its **independent oracle** (`_assert_guardrail_invariants`) checks the raw policy formulas using Python's `fractions.Fraction`—never calling `compute_floor_paise` in the assertions—so even a bug in `compute_floor_paise` gets caught.

### `pyproject.toml` and `backend/requirements.txt`
- `pyproject.toml` registers the `slow` marker so `pytest -m "not slow"` skips the 100k test cleanly without warnings.
- `backend/requirements.txt` adds `hypothesis>=6.100.0`.

---

## 3. Comparing to LangGraph Ideas

- **`OfferProposal` = Graph `State` (input)**: The structured dictionary/model entering a node.
- **`evaluate_proposal` = Guardrail `Node`**: A deterministic Python function that reads the proposed state, clamps unsafe values, and produces an updated `GuardrailResult` state.
- **`final_action` (`accept` / `counter` / `reject`) = Conditional `Edge`**: Later, when we wire the negotiation loop as a LangGraph graph, `final_action` will decide which edge to follow next (finish deal, send counter-offer, or end negotiation).
- **`render_buyer_message` + `assert_buyer_message_safe` = Output Gate `Node`**: Formats the checked state into safe text and verifies no policy rules were broken before anything leaves the graph.

---

## 4. "Break It and See" Experiments

Try each edit temporarily, run `python -m pytest -m "not slow" -q` in PowerShell, watch it fail, then restore with `git restore backend/app`.

### Experiment 1: Round floors down instead of up
- **What to change:** In `backend/app/core/guardrail.py`, change `ROUND_CEILING` to `ROUND_FLOOR` inside `ceil_paise`.
- **Run:** `python -m pytest -m "not slow" -q`
- **Expected result:** `test_floor_rounds_up_to_nearest_paisa`, `test_regression_discount_floor_ceils_half_paisa_on_merged_zero_offer`, `test_regression_margin_floor_ceils_on_merged_zero_offer`, and `test_guardrail_fuzz_fast_1000_states` fail.

### Experiment 2: Allow selling out-of-stock items
- **What to change:** In `backend/app/core/guardrail.py`, comment out the `if product.stock == 0:` block inside `evaluate_proposal`.
- **Run:** `python -m pytest -m "not slow" -q`
- **Expected result:** `test_stock_zero_item_cannot_be_sold` and `test_guardrail_fuzz_fast_1000_states` fail.

### Experiment 3: Allow `"cost"` in buyer messages
- **What to change:** In `backend/app/core/truth.py`, remove `cost|` from `INTERNAL_LEAK_RE`.
- **Run:** `python -m pytest -m "not slow" -q`
- **Expected result:** `test_cost_leak_blocked` fails.

---

## 5. Interview Questions & Model Answers

1. **Why use `Decimal` with `ROUND_CEILING` in `guardrail.py` and `Fraction` in the test oracle?**
   - `float` arithmetic has binary rounding errors (e.g., `100 * 0.7` can become `70.00000000000001`). Using `Decimal` in production and an independent `Fraction` check in tests ensures exact math and avoids testing a function with itself.

2. **What happens if a product's `cost` is so high that `floor > list_price`?**
   - The guardrail refuses to discount below `list_price` (clamping `unit_price` to `list_price`) and adds `"FLOOR_EXCEEDS_LIST_PRICE"` to `flags` so the store knows the item's pricing needs review.

3. **How do you prevent a buyer or LLM from bypassing `quantity <= stock` using duplicate lines?**
   - `_merge_duplicate_items` groups lines by `product_id` and sums their quantities before checking `qty <= product.stock`.

4. **How do you guarantee buyer messages never leak `cost`, `margin`, or `floor`?**
   - Two layers: `render_buyer_message` only uses templates and never receives `cost`, `margin`, or `floor` as parameters; then `assert_buyer_message_safe` scans the final text with regexes before returning.

5. **What is mutation testing and why did we run it?**
   - Mutation testing deliberately introduces small bugs (like `ROUND_CEILING` → `ROUND_FLOOR`) one at a time to verify our tests actually catch them. If a mutation survives, it reveals a missing test case.

---

## 6. Glossary

- **Decimal**: A Python standard-library number type that does exact base-10 math without float rounding bugs.
- **ROUND_CEILING**: A rounding mode that always rounds up toward positive infinity (e.g., `62.1` → `63`).
- **Fraction**: A Python standard-library type representing exact rational numbers (`numerator / denominator`).
- **Hypothesis**: A Python property-based testing library that generates thousands of random inputs to find edge-case bugs.
- **Fuzz testing**: Feeding a function large numbers of random, unusual, or adversarial inputs to verify invariants never break.
- **Oracle**: An independent check in a test that decides whether the code under test produced a valid answer.
- **Mutation testing**: Temporarily breaking production code on purpose to confirm the test suite fails as expected.
- **Regex (Regular Expression)**: A pattern-matching language (`re` module in Python) used to search text for forbidden words or phrases.
- **Guardrail**: Deterministic code that enforces hard business and safety limits regardless of what an AI proposes.
- **Pytest marker**: A tag like `@pytest.mark.slow` used to group tests so you can run or skip them with `-m`.
