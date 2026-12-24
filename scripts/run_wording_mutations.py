"""Run wording validator mutation checks against backend/tests/test_wording.py."""

from __future__ import annotations

import pathlib
import subprocess

WORDING_PATH = pathlib.Path("backend/app/agents/wording.py")


def main() -> None:
    orig = WORDING_PATH.read_text(encoding="utf-8")

    mutations = [
        (
            "length_limit",
            'if len(snippet) > MAX_SNIPPET_CHARS:\n        return "snippet_too_long"',
            'if False:\n        return "snippet_too_long"',
        ),
        (
            "digit_ban",
            'if _DIGIT_RE.search(snippet):\n        return "contains_digit"',
            'if False:\n        return "contains_digit"',
        ),
        (
            "currency_ban",
            'if _CURRENCY_RE.search(snippet):\n        return "contains_currency"',
            'if False:\n        return "contains_currency"',
        ),
        (
            "action_consistency",
            'if final_action == "counter":',
            'if False and final_action == "counter":',
        ),
        (
            "implied_concession",
            "for phrase in FORBIDDEN_CONCESSION_WORDS:",
            "for phrase in ():",
        ),
        (
            "promise_check",
            "for phrase in FORBIDDEN_PROMISE_WORDS:",
            "for phrase in ():",
        ),
    ]

    try:
        for name, target, repl in mutations:
            assert target in orig, f"Target not found for {name}"
            WORDING_PATH.write_text(orig.replace(target, repl, 1), encoding="utf-8")
            proc = subprocess.run(
                ["python", "-m", "pytest", "backend/tests/test_wording.py", "-q", "--tb=no"],
                capture_output=True,
                text=True,
            )
            failed = [line.strip() for line in proc.stdout.splitlines() if line.startswith("FAILED ")]
            print(f"{name:20s} | rc={proc.returncode} | failed={len(failed)} | {failed[:3]}")
    finally:
        WORDING_PATH.write_text(orig, encoding="utf-8")


if __name__ == "__main__":
    main()
