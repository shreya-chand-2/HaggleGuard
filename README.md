# HaggleGuard

HaggleGuard is a negotiation website where an **AI seller agent** negotiates prices with **AI buyers and human shoppers** while strictly obeying store policy.

## Why These Choices? (Simple Guide)

- **Python 3.12 + FastAPI + Pydantic**: FastAPI is a modern, fast Python web framework with automatic API docs. Pydantic checks that data (like prices and store rules) has the exact right types and constraints before anything runs.
- **SQLite**: A single-file database built into Python—free, zero setup, and easy to inspect locally on Windows.
- **React + Vite + TypeScript (later)**: A fast, modern frontend setup with type safety so UI bugs are caught early.
- **Money as integer paise**: Instead of `19.99` (which causes floating-point math errors like `0.1 + 0.2 = 0.30000000000000004`), we store `1999` paise (1 Rupee = 100 paise). Exact integer math keeps profit margins accurate.
- **Margin formula**: `margin = (price - cost) / price`. For example, if a product sells for 1000 paise and costs 700 paise, the margin is `(1000 - 700) / 1000 = 0.30` (30%).
- **LLM proposes, deterministic code decides**: AI is great at conversation, but can make math mistakes or be tricked by prompt injection. Deterministic Python code always has the final say on whether a price is allowed.

## Project Structure

```text
ResumeProject/
├── AGENTS.md                 # Engineering rules & architecture guardrails
├── README.md                 # Project overview and Windows setup guide
├── .gitignore                # Files excluded from Git
├── .env.example              # Template for environment variables
├── backend/
│   ├── requirements.txt      # Python dependencies
│   ├── app/
│   │   └── data_gen.py       # Seeded catalog & policy generator + Pydantic schemas
│   └── tests/
│       └── test_data.py      # Automated tests for data & policy
└── data/
    ├── store.csv             # Generated 100-product catalog
    └── policy.json           # Generated store negotiation policy
```

## Getting Started on Windows (PowerShell)

1. **Create and activate a virtual environment**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies**:
   ```powershell
   pip install -r backend/requirements.txt
   ```

3. **Generate the dataset and policy**:
   ```powershell
   python -m backend.app.data_gen --seed 42
   ```

4. **Run the tests**:
   ```powershell
   pytest
   ```

5. **Helper & reporting scripts**:
   - Generate the reproducible summary (`results/summary.md` & `results/summary.json`):
     `python -m backend.app.report --seeds 2001 --n 500`
   - Run wording validator mutation checks:
     `python scripts/run_wording_mutations.py`
   - Run scripted real-LLM negotiations (Hinglish & Hindi, rate-limited with 429 circuit breaker):
     `python -m scripts.run_real_llm_negotiations --langs hinglish_hindi`
