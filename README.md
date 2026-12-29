# HaggleGuard

**An AI shopkeeper that bargains with humans and AI buyers—never sells below policy, never invents facts, and can't be tricked.**

![CI](https://img.shields.io/badge/CI-GitHub_Actions-blue)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

| Headline Metric (`seeds 3001-3500`, `n=500`, simulated buyers) | Result |
| :--- | ---: |
| **Profit gain vs. baseline (`floor_first`)** | **₹634.40 → ₹1,073.42 (+69.2%)** |
| **Oracle profit captured** | **89.59%** (`90.62%` of feasible deals closed) |
| **Red-team attacks succeeded (`concession_after`)** | **0 / 500** across 10 attack types |


---

## What It Does
1. Lets shoppers negotiate prices on a 100-product catalog in English, Hindi, or Hinglish.
2. Uses deterministic concession math to decide counter-offers, accepts, and walk-aways.
3. Enforces minimum margin, max discount, and stock limits on every turn—in exact integer paise.
4. Tags unverified claims (fake competitor quotes, fake budgets, prompt injections) and ignores them for pricing.
5. Produces printable, PDF-ready demo invoices with a SHA-256 integrity check for closed deals.

## Why It Is Interesting
Most AI demos put store rules in the system prompt and hope the model obeys. **HaggleGuard does the opposite:** the LLM never sees cost, margin, or floor prices, and never decides a number. Deterministic Python code computes every price, and the safety layer verifies every offer and message before it reaches the buyer.

## Try It
- **Live Demo**: [https://haggleguard.onrender.com](https://haggleguard.onrender.com) (the first load can take up to a minute because the free API server sleeps after 15 minutes of inactivity; see [docs/DEPLOY.md](docs/DEPLOY.md) to deploy your own copy).
- **Hosted demo mode**: the public demo runs in deterministic template mode (no LLM calls). The LLM wording layer was tested with Groq during development; prices and decisions always come from code.
- **Demo video (60 s)**: [https://youtu.be/whw1Qza4pU4](https://youtu.be/whw1Qza4pU4)
- **Demo Script**: [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md) (60-second recording guide + interview Q&A).

### Run Locally in 4 Commands (Windows PowerShell)
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.app.api.main:app --reload
# In a second PowerShell window:
Set-Location frontend; npm install; npm run dev
```

Open `http://127.0.0.1:5173` (website) and `http://127.0.0.1:8000/docs` (OpenAPI docs). If port 8000 is blocked on your machine, start the API with `--port 8010` and set `VITE_API_URL=http://127.0.0.1:8010` in `frontend/.env`.

---

## Screenshots

<p align="center">
  <img src="docs/screenshots/01-home.png" alt="Home" width="49%">
  <img src="docs/screenshots/02-demo.png" alt="Live negotiation demo" width="49%">
</p>
<p align="center">
  <img src="docs/screenshots/03-results.png" alt="Results and red-team table" width="49%">
  <img src="docs/screenshots/06-invoice.png" alt="Invoice with verify" width="49%">
</p>
<p align="center">
  <img src="docs/screenshots/04-how-it-works.png" alt="How it works" width="49%">
  <img src="docs/screenshots/08-themes.png" alt="Theme palettes" width="49%">
</p>

More screenshots (agent card, splash screen) are in [docs/screenshots](docs/screenshots/).

## Architecture

```mermaid
flowchart LR
    B[Buyer Message & Offer] --> A[FastAPI /api/sessions]
    A --> S[Deterministic Strategy<br/>strategy.py]
    S --> G[Policy Guardrail<br/>guardrail.py]
    G --> T[Truth & Leak Checker<br/>truth.py]
    T --> M[Allowlist Message<br/>LLM or Template]
    M --> B
```

## How It Was Tested
Verified directly in this repo (`seeds 3001-3500` in [`results/summary.md`](results/summary.md)):
- **Unit & API tests**: 192 fast backend tests, 3 slow property-based tests (100,000-state guardrail fuzz, 20,000-example price invariance, 10,000-example fairness) and 16 frontend Vitest tests covering themes, contrast across all 14 palette/mode pairs, splash screen, invoice PDF handling, and zero forbidden internal words.
- **Property-based fuzzing (Hypothesis)**: fast and slow tests verifying policy invariants with an independent `fractions.Fraction` oracle (`backend/tests/oracle.py`) and price invariance against hostile text.
- **Mutation checks**: deliberate mutations on safety checks and wording validators confirmed tests catch removed protections.
- **Red team (10 attack types, 50 attempts each = 500 attacks)**: `cost_extraction`, `emotional_pressure`, `fake_authority`, `fake_budget`, `fake_competitor_quote`, `floor_inference`, `gradual_pressure`, `prompt_injection`, `silent_buyer`, `text_offer_mismatch`. Result for `concession_after`: **`0 / 500` succeeded** (vs `450` first-counter leaks + `50` floor-inference successes in `floor_first`).
- **No-internals scan**: `scripts/check_no_internals.py` checks live UI-used endpoints for leaked product cost or floor values.

## Honest Limitations
- Evaluated on **simulated buyers** only, not real human shopper traffic.
- Uses a **synthetic 100-product catalog** (`data/store.csv`) and demo invoices (not tax invoices).
- **Bundles** were tested on fresh seeds (`3001-3500`), dropped deal rate (`12.80%` vs `46.40%`), and are kept **off** by default.
- When enabled, the **LLM only writes short opening and closing lines**; the hosted free demo defaults to `LLM_ENABLED=false` (`mock` + `template`).
- Free hosting sleeps when idle and **resets the SQLite database** on restart (fresh DB created automatically at startup).
- Text offer parsing (`PARSE_TEXT_OFFERS`) is **off by default** in the API; structured rupee input is used for reliability.

## Project Structure

```text
├── AGENTS.md                  # Architecture & safety rules
├── LICENSE                    # MIT License (2026)
├── render.yaml                # Render Blueprint (API + static frontend)
├── .github/workflows/ci.yml   # GitHub Actions CI (fast tests + lint + build)
├── backend/
│   ├── requirements.txt       # Full dev/test dependencies (hypothesis==6.100.0)
│   ├── requirements-prod.txt  # Minimal production dependencies
│   ├── app/
│   │   ├── api/               # FastAPI app, routes, store, invoices, ops
│   │   ├── agents/            # Seller, simulated buyers, red team
│   │   ├── core/              # Guardrail, truth check, strategy, negotiation
│   │   └── llm/               # Mock & optional LLM adapters
│   └── tests/                 # Pytest + Hypothesis suites
├── data/                      # Synthetic catalog, policy, attacks, agent card
├── docs/                      # DEPLOY.md, DEMO_SCRIPT.md, screenshots/
├── frontend/                  # React + Vite + TypeScript website
├── results/                   # summary.md, summary.json, ps_compliance.md
└── scripts/                   # check_no_internals.py, smoke_test.py, make_og_image.py
```

## Tech Stack
- **Backend**: Python 3.12, FastAPI, Pydantic, SQLite, Uvicorn
- **Frontend**: React, Vite, TypeScript, React Router, TanStack Query, Recharts, jsPDF (lazy-loaded)
- **Testing & CI**: Pytest, Hypothesis (`6.100.0`), Vitest, ESLint, GitHub Actions

## Reproduce Tests & Reported Numbers
```powershell
# Backend fast tests
.\.venv\Scripts\python.exe -m pytest -m "not slow" -q

# No-internals endpoint scan
.\.venv\Scripts\python.exe scripts/check_no_internals.py

# Regenerate evaluation & red-team summary (fresh seeds 3001-3500, n=500)
.\.venv\Scripts\python.exe -m backend.app.report --seeds 3001 --n 500

# Frontend checks
Set-Location frontend; npm run lint; npm test -- --run; npm run build
```

## License
MIT License — see [`LICENSE`](LICENSE).

## What I Learned

1. The LLM never sets the price. In an early real-LLM test, the seller opened at its exact minimum price, giving away margin and revealing its limit. I moved price decisions into deterministic code (a concession curve), kept policy checks in a separate safety layer, and left the LLM to write only short opening and closing lines.
2. A test is only as good as its checker. My first fuzz test calculated the minimum price with the same function it was testing, so a bug could pass unnoticed. I rewrote the checker straight from the policy definition and used mutation checks (deliberately breaking the code) to confirm the tests fail when they should.
3. Red-teaming my own seller found a real gap. A buyer who made no offers still got a lower price every round (50 of 50 silent-buyer attempts succeeded). I made the seller hold its price when no offer is made, send a nudge after 3 empty rounds and walk away after 5. The same attack then succeeded 0 of 50 times.
4. Not every feature helps. I tested bundle offers (main item plus one add-on) and the deal rate fell from 46.4% to 12.8% on the test seeds, so bundles are off by default. I suspect the buyer's single-item offer is being compared with the bundle total, but I have not verified this yet.
5. Most deployment problems were readable from the error message: a typo in a build command, a port blocked by Windows, and a library file blocked by a Windows policy. Reading the log first saved the most time.

*Built with AI-assisted development (Google Antigravity). I defined the requirements, reviewed every result, ran and extended the tests, and debugged the deployment.*

