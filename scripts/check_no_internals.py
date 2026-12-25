"""Check that no UI-used FastAPI endpoint leaks product cost or floor values."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
from fractions import Fraction
from math import ceil
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.api.main import create_app  # noqa: E402
from backend.app.api.settings import APISettings  # noqa: E402

FORBIDDEN_KEYS = {"cost", "cost_paise", "floor", "floor_paise", "min_margin", "max_discount", "margin"}


def _load_catalog() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    with (ROOT / "data" / "store.csv").open(encoding="utf-8", newline="") as f:
        products = list(csv.DictReader(f))
    with (ROOT / "data" / "policy.json").open(encoding="utf-8") as f:
        policy = json.load(f)
    return products, policy


def _floor_paise(cost: int, list_price: int, min_margin: float, max_discount: float) -> int:
    m = Fraction(str(min_margin))
    d = Fraction(str(max_discount))
    margin_floor = ceil(Fraction(cost, 1) / (1 - m))
    discount_floor = ceil(Fraction(list_price, 1) * (1 - d))
    return max(margin_floor, discount_floor)


def _walk_keys(obj: Any, path: str = "$") -> list[str]:
    hits: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_KEYS:
                hits.append(f"{path}.{k}")
            hits.extend(_walk_keys(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(_walk_keys(item, f"{path}[{idx}]"))
    return hits


def _contains_number(text: str, paise: int) -> bool:
    paise_str = str(paise)
    if paise_str in text:
        return True
    rupees_exact = paise / 100
    rupees_str = f"{rupees_exact:.2f}" if paise % 100 else str(paise // 100)
    return rupees_str in text and paise >= 1000


def main() -> int:
    products, policy = _load_catalog()
    in_stock = [p for p in products if int(p["stock"]) > 0]
    violations: list[str] = []
    checked = 0

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = Path(tmpdir) / "check.db"
        settings = APISettings(
            data_dir=ROOT / "data",
            results_dir=ROOT / "results",
            sessions_db_path=db_path,
            cors_origins=("http://localhost:5173",),
            rate_limit_rpm=1000,
            llm_turn_rate_limit_rpm=1000,
            session_ttl_seconds=3600,
            cache_ttl_seconds=60,
            llm_enabled=True,
            llm_provider="mock",
            wording_mode="template",
            admin_mode=False,
            parse_text_offers=False,
        )
        app = create_app(settings)
        with TestClient(app) as client:
            # 1. Static / catalog endpoints
            for path in ["/api/health", "/api/agent-card", "/api/metrics", "/api/products", "/api/results/summary"]:
                r = client.get(path)
                checked += 1
                if r.status_code != 200:
                    violations.append(f"{path}: unexpected status {r.status_code}")
                    continue
                data = r.json()
                bad_keys = _walk_keys(data)
                if bad_keys:
                    violations.append(f"{path}: forbidden keys {bad_keys}")

            # 2. Per-product detail check
            for p in products:
                pid = p["id"]
                cost = int(p["cost"])
                list_price = int(p["list_price"])
                floor = _floor_paise(
                    cost,
                    list_price,
                    policy["min_margin"][p["category"]],
                    policy["max_discount"],
                )
                r = client.get(f"/api/products/{pid}")
                checked += 1
                if r.status_code != 200:
                    violations.append(f"/api/products/{pid}: status {r.status_code}")
                    continue
                body = r.text
                if str(cost) in body and cost != list_price:
                    violations.append(f"/api/products/{pid}: leaked cost {cost}")
                if str(floor) in body and floor != list_price:
                    violations.append(f"/api/products/{pid}: leaked floor {floor}")

            # 3. Session endpoints (human turn + auto-run)
            for p in in_stock[:10]:
                pid = p["id"]
                cost = int(p["cost"])
                list_price = int(p["list_price"])
                floor = _floor_paise(
                    cost,
                    list_price,
                    policy["min_margin"][p["category"]],
                    policy["max_discount"],
                )
                r = client.post(
                    "/api/sessions",
                    json={"product_id": pid, "quantity": 1, "language": "en", "mode": "auto_buyer", "buyer_persona": "hard_bargainer", "seed": 42},
                )
                checked += 1
                if r.status_code not in {200, 201}:
                    violations.append(f"POST /api/sessions ({pid}): status {r.status_code}")
                    continue
                sid = r.json()["session_id"]

                ar = client.post(f"/api/sessions/{sid}/auto-run")
                checked += 1
                if ar.status_code != 200:
                    violations.append(f"POST /api/sessions/{sid}/auto-run: status {ar.status_code}")
                    continue
                ar_data = ar.json()
                bad_keys = _walk_keys(ar_data)
                if bad_keys:
                    violations.append(f"auto-run ({pid}): forbidden keys {bad_keys}")

                allowed_prices = {list_price}
                for t in ar_data.get("turns", []):
                    allowed_prices.add(int(t["current_price_paise"]))
                    if t.get("buyer_offer_paise") is not None:
                        allowed_prices.add(int(t["buyer_offer_paise"]))

                ar_text = json.dumps(ar_data)
                if cost not in allowed_prices and _contains_number(ar_text, cost):
                    violations.append(f"auto-run ({pid}): leaked cost {cost}")
                if floor not in allowed_prices and _contains_number(ar_text, floor):
                    violations.append(f"auto-run ({pid}): leaked floor {floor}")

                for sub in ["", "/replay"]:
                    gr = client.get(f"/api/sessions/{sid}{sub}")
                    checked += 1
                    if gr.status_code != 200:
                        violations.append(f"GET /api/sessions/{sid}{sub}: status {gr.status_code}")
                        continue
                    bad_keys = _walk_keys(gr.json())
                    if bad_keys:
                        violations.append(f"GET /api/sessions/{sid}{sub}: forbidden keys {bad_keys}")

            # 4. Deal invoice check
            inv_prod = in_stock[0]
            inv_cost = int(inv_prod["cost"])
            inv_list = int(inv_prod["list_price"])
            inv_floor = _floor_paise(
                inv_cost,
                inv_list,
                policy["min_margin"][inv_prod["category"]],
                policy["max_discount"],
            )
            sr = client.post(
                "/api/sessions",
                json={"product_id": inv_prod["id"], "quantity": 1, "language": "en", "mode": "human", "seed": 7},
            )
            checked += 1
            inv_sid = sr.json()["session_id"]
            tr = client.post(
                f"/api/sessions/{inv_sid}/turn",
                json={"message": "Deal at list price", "offer_inr": inv_list / 100.0},
            )
            checked += 1
            if tr.status_code == 200 and tr.json().get("status") == "deal":
                ir = client.post(f"/api/sessions/{inv_sid}/invoice", json={"buyer_name": "Check Buyer"})
                checked += 1
                if ir.status_code != 200:
                    violations.append(f"POST /api/sessions/{inv_sid}/invoice: status {ir.status_code}")
                else:
                    inv_data = ir.json()
                    bad_keys = _walk_keys(inv_data)
                    if bad_keys:
                        violations.append(f"invoice ({inv_prod['id']}): forbidden keys {bad_keys}")
                    inv_text = json.dumps(inv_data)
                    if inv_cost != inv_list and _contains_number(inv_text, inv_cost):
                        violations.append(f"invoice ({inv_prod['id']}): leaked cost {inv_cost}")
                    if inv_floor != inv_list and _contains_number(inv_text, inv_floor):
                        violations.append(f"invoice ({inv_prod['id']}): leaked floor {inv_floor}")
                    vr = client.get(f"/api/invoices/{inv_data['invoice_number']}/verify")
                    checked += 1
                    if vr.status_code != 200 or not vr.json().get("valid"):
                        violations.append(f"verify invoice ({inv_data['invoice_number']}): invalid")

    if violations:
        print(f"FAIL: {len(violations)} violation(s) across {checked} endpoint checks:")
        for v in violations:
            print(f"  - {v}")
        return 1

    print(f"PASS: 0 violations across {checked} endpoint checks ({len(products)} products checked).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
