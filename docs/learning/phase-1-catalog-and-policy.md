# Phase 1: Catalog & Policy Foundation

## 1. What This Phase Builds (in 5 Lines)

1. Sets up the project rules, folder layout, and Windows Python environment.
2. Creates a **seeded generator** that builds 100 realistic store products across Electronics, Fashion, and Grocery.
3. Stores all money in **integer paise** (1 Rupee = 100 paise) so math never has decimal rounding bugs.
4. Creates `policy.json` with the store's hard rules (`min_margin`, `max_discount`, `round_limit`).
5. Verifies everything with 12 automated `pytest` tests so we have safe, clean data before building any AI or negotiation code.

**Why it exists:** An AI seller agent cannot negotiate safely without a reliable catalog and strict store rules. If product prices, costs, or specs are messy or contradictory, the AI will quote wrong facts or lose money.

---

## 2. File-by-File Walkthrough

### `AGENTS.md` and `README.md`
- `AGENTS.md` lists the non-negotiable engineering rules for the whole project (like "LLM only proposes, deterministic code decides" and "money in integer paise").
- `README.md` explains those choices in plain English and gives the Windows PowerShell commands to run the generator and tests.

### `.gitignore` and `.env.example`
- `.gitignore` tells Git which files to ignore (like `.venv/`, `__pycache__/`, and `.env` secrets).
- `.env.example` is a safe template showing which environment variables the app will use later, without any real passwords or API keys.

### `backend/requirements.txt`
Lists the free Python packages we need: `fastapi`, `pydantic`, `uvicorn`, and `pytest`.

### `backend/app/data_gen.py`
This file defines our data shapes and builds `data/store.csv` and `data/policy.json`.

**Key parts, line by line:**
- `PRODUCT_TYPES`: A nested dictionary holding the 29 product types (9 Electronics, 10 Fashion, 10 Grocery), their allowed brands, variant names, valid spec phrases, and rupee price ranges.
- `Product(BaseModel)` and `StorePolicy(BaseModel)`: Pydantic classes that act like strict checklists.
  - `list_price: int = Field(gt=0)` requires a positive integer in paise.
  - `validate_cost_below_list_price` checks `if self.cost >= self.list_price: raise ValueError(...)`. That stops a product from costing more than its selling price.
  - `validate_min_margin` checks that all 3 categories are present and each margin is between `0` and `1`.
- `_filter_compatible_specs(variant, specs)`:
  - Checks if the variant name has a cocoa percentage (like `85%-Cocoa`) and keeps only specs with `85%`.
  - Checks if the variant name has a fit word (like `Oversized` or `Slim`) and removes `"regular fit"` or conflicting fit words from the allowed specs.
- `_price_band_for_rank(min_inr, max_inr, rank, total_ranks)`:
  - Splits a product type's price range into non-overlapping slices.
  - For example, if rice comes in `1kg`, `2kg`, and `5kg`, `1kg` gets the bottom third, `2kg` gets the middle third, and `5kg` gets the top third.
- `_select_list_price_inr(rng, category, variant, spec, config)`:
  - For **Electronics**, looks up the variant's tier (`Lite` < `Core`/`Compact` < `Pro`/`Sport` < `Max`/`Ultra`) and picks a price from that tier's band.
  - For **Grocery**, reads the pack size from the spec (`parse_pack_size_base`) and picks a price from that pack's band.
  - For **Fashion**, picks a random rupee price inside the type's range, then multiplies by `100` to convert to paise.
- `_build_stock_schedule(rng, count)`:
  - Creates 4 out-of-stock items (`0`), 6 low-stock items (`1` to `5`), and 90 normal-stock items (`6` to `80`), then shuffles them.
- `generate_products(seed, count)`:
  - Creates a local `rng = random.Random(seed)` so the output depends *only* on `seed`.
  - Picks a unique product name, a compatible spec, a tiered/pack-aware `list_price`, and a `cost` between 55% and 85% of `list_price` (capped so there is always at least 5% room to negotiate above the floor price).
- `write_store_data(output_dir, seed, count)`:
  - Writes `store.csv` with `lineterminator="\n"` (so Windows and Linux produce identical bytes) and writes `policy.json` using `policy.model_dump()`.

### `data/store.csv` and `data/policy.json`
- `data/store.csv`: The 100 generated products ready to be read by our backend later.
- `data/policy.json`: The store rules (`min_margin` per category, `max_discount = 0.3`, `round_limit = 10`).

### `backend/tests/test_data.py`
Contains 12 automated tests that guard the catalog and policy:
- `test_same_seed_gives_identical_files`: Runs `write_store_data` twice with `seed=42` and checks the files are byte-for-byte identical.
- `test_store_csv_has_100_unique_valid_products`: Validates all 100 rows through `Product(...)` and checks unique IDs.
- `test_policy_json_passes_pydantic_schema`: Validates `policy.json` through `StorePolicy.model_validate_json(...)`.
- `test_list_price_margin_respects_policy`: Confirms `(list_price - cost) / list_price >= min_margin`.
- `test_all_product_names_unique`: Ensures no two products share a name.
- `test_specs_match_product_type`, `test_name_vs_spec_consistency`: Ensures specs fit the product type and never contradict cocoa % or clothing fit in the name.
- `test_list_price_within_product_type_range`, `test_pack_size_price_ordering_within_type`, `test_electronics_variant_tier_price_ordering_within_type`: Checks price ranges and ordering rules.
- `test_floor_leaves_at_least_five_percent_negotiation_room`: Uses `_compute_floor_paise` to verify `floor <= list_price * 0.95`.
- `test_stock_distribution_rules`: Checks at least 3 items have stock `0` and at least 8 have stock `<= 5`.

---

## 3. Comparing to LangGraph Ideas

If you already know LangGraph (`State`, `Nodes`, `Edges`), this phase maps cleanly:

- **Pydantic models (`Product`, `StorePolicy`) = `State` schema**: Just like a LangGraph `TypedDict` or `BaseModel` defines the exact fields flowing through your graph, `Product` and `StorePolicy` define the exact shape and rules of our store data before any node runs.
- **Generator helpers = deterministic `Nodes`**: Functions like `_filter_compatible_specs`, `_select_list_price_inr`, and `generate_products` are pure Python steps. Data enters, gets transformed deterministically, and exits validated.
- **`store.csv` + `policy.json` = Initial `State` for the future graph**: In later phases, when a buyer starts a negotiation graph, the graph's starting state will load one `Product` from `store.csv` and the `StorePolicy` from `policy.json`.

---

## 4. "Break It and See" Experiments

Try each change temporarily, run `python -m pytest -v` in PowerShell, watch the test fail, then undo your change (`Ctrl+Z`).

### Experiment 1: Break the floor-price formula
- **What to change:** In `backend/tests/test_data.py`, inside `_compute_floor_paise`, change `1.0 - min_margin` to `0.5 - min_margin` (making the floor much higher).
- **Run:** `python -m pytest -v`
- **Expected result:** `test_floor_leaves_at_least_five_percent_negotiation_room` fails because the inflated `floor` is now greater than `list_price * 0.95`.

### Experiment 2: Break Electronics tier pricing
- **What to change:** In `backend/app/data_gen.py`, inside `ELECTRONICS_VARIANT_TIERS`, change `"Max": 3` to `"Max": 0` (putting a flagship variant in the cheapest tier), then run `python -m backend.app.data_gen --seed 42`.
- **Run:** `python -m pytest -v`
- **Expected result:** `test_electronics_variant_tier_price_ordering_within_type` fails (or `test_same_seed_gives_identical_files` passes while tier ordering fails if any `Max` item costs less than a `Core`/`Pro` item).

### Experiment 3: Break name/spec fit consistency
- **What to change:** In `backend/app/data_gen.py`, inside `_filter_compatible_specs`, comment out the `if "regular fit" in spec_lower ...: continue` check, then run `python -m backend.app.data_gen --seed 42`.
- **Run:** `python -m pytest -v`
- **Expected result:** `test_name_vs_spec_consistency` fails on any `Oversized`, `Slim`, or `Relaxed` item that randomly picks a `"regular fit"` spec.

---

## 5. Interview Questions & Model Answers

1. **Why store money as integer paise instead of float rupees (e.g., `1999` instead of `19.99`)?**
   - Floats use binary fractions, so decimal math like `0.1 + 0.2` produces tiny rounding errors (`0.30000000000000004`). Integer paise make every price, discount, and margin check exact.

2. **Why use `random.Random(seed)` instead of `random.seed(seed)`?**
   - `random.seed(seed)` changes the global random state for the whole Python process, so another library calling `random` could break reproducibility. A local `random.Random(seed)` instance keeps our generator isolated and deterministic.

3. **What is the difference between `margin = (price - cost) / price` and markup?**
   - Margin is profit divided by the **selling price** (`(price - cost) / price`), which is always `< 1.0`. Markup is profit divided by **cost** (`(price - cost) / cost`). Store policy here uses margin.

4. **Why validate `store.csv` and `policy.json` with Pydantic when we generated them ourselves?**
   - Pydantic catches bugs immediately if anyone edits the CSV/JSON manually or changes the generator later. It enforces types and invariants (like `cost < list_price`) in one place.

5. **Why does the floor price use `max(ceil(cost / (1 - min_margin)), ceil(list_price * (1 - max_discount)))`?**
   - Two rules must both be obeyed: we cannot go below the category's minimum profit margin, and we cannot discount more than `max_discount` off `list_price`. Taking the `max` and rounding up (`ceil`) guarantees both rules hold to the exact paisa.

---

## 6. Glossary

- **Paise**: The smallest unit of Indian currency (`100 paise = 1 INR`), stored as an integer to avoid decimal bugs.
- **Pydantic**: A Python library that checks data types and rules automatically when loading or creating objects.
- **Validator**: A function inside a Pydantic model that enforces custom rules (like `cost < list_price`).
- **TypedDict**: A Python type hint that describes the exact keys and value types a dictionary must have.
- **Seed**: A starting number given to a random generator so it produces the exact same sequence every time.
- **CSV (Comma-Separated Values)**: A plain-text table format where each line is a row and commas separate columns.
- **JSON (JavaScript Object Notation)**: A structured text format of key-value pairs used for config files like `policy.json`.
- **pytest**: A Python testing tool that automatically discovers `test_*.py` files and runs every `test_*` function.
- **Floor price**: The lowest price in paise the store is allowed to accept or offer without breaking policy.
- **Margin**: Profit as a fraction of the selling price: `(price - cost) / price`.
