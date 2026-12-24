"""Run offer_parser mutation checks (sentence splitter & k-suffix) against test_offer_parser.py."""

from __future__ import annotations

import pathlib
import subprocess
import sys

PARSER_PATH = pathlib.Path("backend/app/core/offer_parser.py")


def main() -> None:
    orig = PARSER_PATH.read_text(encoding="utf-8")

    mutations = [
        (
            "protect_rs_dot",
            r'protected = re.sub(r"\b(rs)\.", rf"\1{_NUKTA_DOT_PLACEHOLDER}", text, flags=re.IGNORECASE)',
            "protected = text",
        ),
        (
            "protect_decimal_dot",
            r'protected = re.sub(r"(\d)\.(\d)", rf"\1{_NUKTA_DOT_PLACEHOLDER}\2", protected)',
            "protected = protected",
        ),
        (
            "no_split_on_par",
            r'splitter = re.compile(r"[.;!\n]+|\b(?:but|however|lekin|magar)\b", re.IGNORECASE)',
            r'splitter = re.compile(r"[.;!\n]+|\b(?:but|however|lekin|par|magar)\b", re.IGNORECASE)',
        ),
        (
            "k_suffix_multiplier",
            "    if has_k:\n        value *= 1000",
            "    if has_k:\n        value *= 1",
        ),
    ]

    try:
        for name, target, repl in mutations:
            assert target in orig, f"Target not found for {name}"
            PARSER_PATH.write_text(orig.replace(target, repl, 1), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "backend/tests/test_offer_parser.py", "-q", "--tb=no"],
                capture_output=True,
                text=True,
            )
            failed = [line.strip() for line in proc.stdout.splitlines() if line.startswith("FAILED ")]
            print(f"{name:22s} | rc={proc.returncode} | failed={len(failed)} | {failed[:3]}")
    finally:
        PARSER_PATH.write_text(orig, encoding="utf-8")


if __name__ == "__main__":
    main()
