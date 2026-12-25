"""Live smoke test for a deployed HaggleGuard API.

Usage:
    python scripts/smoke_test.py https://your-api.onrender.com
"""

from __future__ import annotations

import csv
import json
import sys
import urllib.error
import urllib.request
from fractions import Fraction
from math import ceil
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def _req(base: str, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, str]:
    url = base.rstrip("/") + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json", "User-Agent": "HaggleGuard-SmokeTest/1.0"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def _floor_paise(cost: int, list_price: int, min_margin: float, max_discount: float) -> int:
    m = Fraction(str(min_margin))
    d = Fraction(str(max_discount))
    return max(ceil(Fraction(cost, 1) / (1 - m)), ceil(Fraction(list_price, 1) * (1 - d)))


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python scripts/smoke_test.py BASE_URL")
        return 2
    base = sys.argv[1].rstrip("/")

    with (ROOT / "data" / "store.csv").open(encoding="utf-8", newline="") as f:
        catalog = list(csv.DictReader(f))
    with (ROOT / "data" / "policy.json").open(encoding="utf-8") as f:
        policy = json.load(f)

    # Build set of sensitive values to ensure zero leakage (excluding list prices)
    forbidden_paise: set[str] = set()
    list_prices = {str(int(p["list_price"])) for p in catalog}
    for p in catalog:
        cost = int(p["cost"])
        lp = int(p["list_price"])
        fl = _floor_paise(cost, lp, policy["min_margin"][p["category"]], policy["max_discount"])
        for val in (cost, fl):
            if str(val) not in list_prices:
                forbidden_paise.add(str(val))

    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, ok, detail))
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}" + (f" ({detail})" if detail else ""))

    # 1. Health
    code, body = _req(base, "GET", "/api/health")
    check("GET /api/health", code == 200 and '"ok"' in body, f"status={code}")

    # 2. Products
    code, body = _req(base, "GET", "/api/products")
    products = json.loads(body) if code == 200 else []
    leaked_prod = [v for v in forbidden_paise if v in body]
    check("GET /api/products", code == 200 and len(products) > 0 and not leaked_prod, f"count={len(products)}, leaks={len(leaked_prod)}")

    # 3. Admin disabled (must be 404)
    code, _ = _req(base, "GET", "/api/admin/products")
    check("GET /api/admin/products returns 404", code == 404, f"status={code}")

    # 4. Create session & close deal
    in_stock = next((p for p in products if p.get("stock", 0) > 0), None)
    if not in_stock:
        check("In-stock product available", False, "no in-stock products")
        return 1

    code, body = _req(
        base,
        "POST",
        "/api/sessions",
        {"product_id": in_stock["id"], "quantity": 1, "language": "en", "mode": "human", "seed": 42},
    )
    sess = json.loads(body) if code in (200, 201) else {}
    sid = sess.get("session_id", "")
    check("POST /api/sessions", code in (200, 201) and bool(sid), f"status={code}")

    offer_inr = in_stock["list_price"] / 100.0
    code, body = _req(
        base,
        "POST",
        f"/api/sessions/{sid}/turn",
        {"message": "Deal at list price", "offer_inr": offer_inr},
    )
    turn = json.loads(body) if code == 200 else {}
    check("POST /api/sessions/{id}/turn (deal)", code == 200 and turn.get("status") == "deal", f"status={code}, state={turn.get('status')}")

    # 5. Create & verify invoice
    code, body = _req(base, "POST", f"/api/sessions/{sid}/invoice", {"buyer_name": "Smoke Test Buyer"})
    inv = json.loads(body) if code == 200 else {}
    inv_num = inv.get("invoice_number", "")
    leaked_inv = [v for v in forbidden_paise if v in body]
    check("POST /api/sessions/{id}/invoice", code == 200 and bool(inv_num) and not leaked_inv, f"status={code}, leaks={len(leaked_inv)}")

    code, body = _req(base, "GET", f"/api/invoices/{inv_num}/verify")
    ver = json.loads(body) if code == 200 else {}
    check("GET /api/invoices/{num}/verify", code == 200 and ver.get("valid") is True, f"status={code}")

    failed = [c for c in checks if not c[1]]
    print(f"\nSummary: {len(checks) - len(failed)}/{len(checks)} passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
