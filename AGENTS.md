# HaggleGuard — Agent & Engineering Rules

## Project Goal
HaggleGuard is a negotiation platform where an AI seller agent negotiates with AI buyers and humans within strict store policy.

## Tech Stack
- **Backend**: Python 3.12, FastAPI, Pydantic, SQLite
- **Frontend (later phase)**: React + Vite + TypeScript
- **Tools**: Free tools only (no paid APIs or proprietary dependencies required)

## Core Architecture & Safety Rules
1. **LLM only proposes, deterministic code decides**: An LLM may draft natural-language responses or propose candidate prices/actions, but deterministic Python guardrail code validates and enforces every offer before it is accepted or sent.
2. **Training never edits guardrail code or hard limits**: Any prompt tuning, RL, or model training may only adjust strategy/phrasing within bounds—never modify guardrail logic, policy schemas, or hard limits.
3. **Money stored as integer paise**: All monetary values (`list_price`, `cost`, prices, offers) are stored as integer paise (1 INR = 100 paise) to avoid floating-point rounding bugs.
4. **Margin formula**: Margin is always calculated as `margin = (price - cost) / price`.
5. **No secrets in Git**: Never commit `.env` files, API keys, tokens, or credentials. Use `.env.example` for placeholders.
6. **Every phase ends with passing tests**: Do not consider a phase complete until `pytest` passes cleanly.
## Negotiation Rules
7. **Floor price**: floor = max(ceil_paise(cost / (1 - min_margin[category])), ceil_paise(list_price * (1 - max_discount))). Never accept or offer a price below floor. Always round up, never down.
8. **Never leak internals**: Messages to buyers, invoices and public pages must never contain cost, margin or floor price. Only the seller's internal view may show them.
9. **Truthfulness**: Claims about price, stock and specs must come from store.csv. Never invent scarcity, fees or competitor info.
10. Stock 0 items can never be sold.

## Working Rules
11. Work only on the current phase. Do not add features from later phases.
12. Never run `git commit` or `git push` unless I explicitly ask.
13. Environment: Windows PowerShell. Test command: `python -m pytest -v`.
14. Any script that produces a number we report must live in the repo (`scripts/` or `backend/app/`) and be committed.