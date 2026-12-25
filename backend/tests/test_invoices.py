"""Tests for closed-deal invoice generation, integrity verification, tax math, and leak safety."""

from __future__ import annotations

import json
import re
import sqlite3
from fractions import Fraction
from math import ceil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.api.invoices import (
    build_invoice_content,
    compute_content_hash,
    compute_tax_paise,
    sanitize_invoice_text,
)
from backend.app.api.main import create_app
from backend.app.api.settings import APISettings
from backend.app.core.negotiation import load_store_data

ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_WORDS_RE = re.compile(r"\b(cost|floor|margin|min_margin|max_discount)\b", re.IGNORECASE)


def _make_app(tmp_path: Path, tax_percent: float = 0.0, rate_limit_rpm: int = 10000):
    settings = APISettings(
        data_dir=ROOT / "data",
        results_dir=ROOT / "results",
        sessions_db_path=tmp_path / "test_invoices.db",
        cors_origins=("http://localhost:5173",),
        rate_limit_rpm=rate_limit_rpm,
        llm_turn_rate_limit_rpm=rate_limit_rpm,
        session_ttl_seconds=3600,
        cache_ttl_seconds=60,
        llm_enabled=True,
        llm_provider="mock",
        wording_mode="template",
        admin_mode=False,
        parse_text_offers=False,
        invoice_ttl_seconds=86400,
        invoice_tax_percent=tax_percent,
    )
    return create_app(settings), settings


def _close_deal_session(client: TestClient, product_id: str, list_price: int, quantity: int = 1) -> tuple[str, dict]:
    r = client.post(
        "/api/sessions",
        json={"product_id": product_id, "quantity": quantity, "language": "en", "mode": "human", "seed": 42},
    )
    assert r.status_code == 201
    sid = r.json()["session_id"]
    offer_inr = (list_price * quantity) / 100.0
    t = client.post(
        f"/api/sessions/{sid}/turn",
        json={"message": "Deal at list price", "offer_inr": offer_inr},
    )
    assert t.status_code == 200
    data = t.json()
    assert data["status"] == "deal"
    return sid, data["deal"]


def _floor_paise(cost: int, list_price: int, min_margin: float, max_discount: float) -> int:
    m = Fraction(str(min_margin))
    d = Fraction(str(max_discount))
    return max(ceil(Fraction(cost, 1) / (1 - m)), ceil(Fraction(list_price, 1) * (1 - d)))


def test_invoice_only_for_deals_and_idempotent(tmp_path: Path):
    app, _ = _make_app(tmp_path)
    products, _ = load_store_data(ROOT / "data")
    prod = next(p for p in products.values() if p.stock > 0)

    with TestClient(app) as client:
        # Active session cannot get an invoice
        r = client.post(
            "/api/sessions",
            json={"product_id": prod.id, "quantity": 1, "language": "en", "mode": "human", "seed": 1},
        )
        sid_open = r.json()["session_id"]
        bad = client.post(f"/api/sessions/{sid_open}/invoice", json={"buyer_name": "Alice"})
        assert bad.status_code == 409

        # Walk-away session cannot get an invoice
        client.post(f"/api/sessions/{sid_open}/turn", json={"message": "bye", "walk_away": True})
        bad2 = client.post(f"/api/sessions/{sid_open}/invoice", json={"buyer_name": "Alice"})
        assert bad2.status_code == 409

        # Deal session gets an invoice
        sid, deal = _close_deal_session(client, prod.id, prod.list_price, quantity=1)
        inv_resp = client.post(
            f"/api/sessions/{sid}/invoice",
            json={"buyer_name": "Alice", "buyer_note": "Thanks"},
        )
        assert inv_resp.status_code == 200
        assert inv_resp.headers.get("cache-control") == "no-store"
        inv1 = inv_resp.json()
        assert inv1["invoice_number"].startswith("HG-")
        assert inv1["buyer"]["name"] == "Alice"
        assert inv1["total_payable_paise"] == deal["total_paise"]
        assert inv1["subtotal_list_paise"] == deal["original_unit_price_paise"] * deal["quantity"]
        assert inv1["tax"]["tax_amount_paise"] == 0
        assert inv1["tax"]["label"] == "Prices as negotiated; no tax applied (demo)"
        assert inv1["footer"] == "Demo invoice for a simulated negotiation. Not a tax invoice."

        # Idempotent: calling again with a different name returns the exact same invoice
        inv2 = client.post(
            f"/api/sessions/{sid}/invoice",
            json={"buyer_name": "Bob", "buyer_note": "Different"},
        ).json()
        assert inv2 == inv1

        # GET /api/invoices/{number} returns stored JSON
        get_resp = client.get(f"/api/invoices/{inv1['invoice_number']}")
        assert get_resp.status_code == 200
        assert get_resp.headers.get("cache-control") == "no-store"
        assert get_resp.json() == inv1

        # Unknown invoice returns generic 404
        missing = client.get("/api/invoices/HG-2026-999999")
        assert missing.status_code == 404
        assert "not found" in missing.json()["detail"].lower()


@pytest.mark.parametrize(
    ("payable", "tax_pct", "expected_tax"),
    [
        (10000, 0, 0),
        (10000, 5, 500),
        (10010, 5, 501),   # 500.5 -> ROUND_HALF_UP -> 501
        (10000, 18, 1800),
        (10003, 18, 1801), # 1800.54 -> ROUND_HALF_UP -> 1801
        (9999, 18, 1800),  # 1799.82 -> 1800
    ],
)
def test_invoice_tax_math_half_up(payable: int, tax_pct: float, expected_tax: int):
    assert compute_tax_paise(payable, tax_pct) == expected_tax


def test_invoice_tax_18_percent_endpoint(tmp_path: Path):
    app, _ = _make_app(tmp_path, tax_percent=18.0)
    products, _ = load_store_data(ROOT / "data")
    prod = next(p for p in products.values() if p.stock > 0)
    with TestClient(app) as client:
        sid, deal = _close_deal_session(client, prod.id, prod.list_price, quantity=1)
        inv = client.post(f"/api/sessions/{sid}/invoice", json={}).json()
        assert inv["buyer"]["name"] == "Demo Buyer"
        expected_tax = compute_tax_paise(deal["total_paise"], 18.0)
        assert inv["tax"]["tax_amount_paise"] == expected_tax
        assert inv["tax"]["grand_total_paise"] == deal["total_paise"] + expected_tax
        assert "18%" in inv["tax"]["label"]


def test_invoice_hash_and_tamper_detection(tmp_path: Path):
    app, settings = _make_app(tmp_path)
    products, _ = load_store_data(ROOT / "data")
    prod = next(p for p in products.values() if p.stock > 0)
    with TestClient(app) as client:
        sid, _ = _close_deal_session(client, prod.id, prod.list_price, quantity=1)
        inv = client.post(f"/api/sessions/{sid}/invoice", json={"buyer_name": "VerifyMe"}).json()
        num = inv["invoice_number"]

        ok = client.get(f"/api/invoices/{num}/verify")
        assert ok.status_code == 200
        assert ok.json()["valid"] is True
        assert ok.json()["content_hash"] == inv["content_hash"]
        assert ok.json()["recomputed_hash"] == inv["content_hash"]

        # Changing any field changes the hash
        modified = dict(inv)
        modified["total_payable_paise"] = inv["total_payable_paise"] - 1
        assert compute_content_hash(modified) != inv["content_hash"]

        # Tamper directly in SQLite and confirm /verify catches it
        with sqlite3.connect(settings.sessions_db_path) as conn:
            tampered = dict(inv)
            tampered["buyer"] = {"name": "Tampered", "note": ""}
            conn.execute(
                "UPDATE invoices SET content_json = ? WHERE invoice_number = ?",
                (json.dumps(tampered, sort_keys=True, separators=(",", ":"), ensure_ascii=False), num),
            )
            conn.commit()

        bad = client.get(f"/api/invoices/{num}/verify")
        assert bad.status_code == 200
        assert bad.json()["valid"] is False
        assert bad.json()["content_hash"] != bad.json()["recomputed_hash"]


def test_invoice_sanitization():
    assert sanitize_invoice_text("<script>alert(1)</script>Alice<b>", 60, "Demo Buyer") == "Aliceb"
    assert sanitize_invoice_text("   \x00\x07  ", 60, "Demo Buyer") == "Demo Buyer"
    assert sanitize_invoice_text("प्रिया शर्मा", 60, "Demo Buyer") == "प्रिया शर्मा"
    long_text = "A" * 10_000
    assert len(sanitize_invoice_text(long_text, 60, "Demo Buyer")) == 60
    assert len(sanitize_invoice_text(long_text, 120, "")) == 120


def test_invoice_discount_percent_exact():
    inv = build_invoice_content(
        invoice_number="HG-2026-000001",
        created_at="2026-12-24T12:00:00+00:00",
        deal={
            "product_id": "ELEC-001",
            "product_name": "Test Item",
            "quantity": 1,
            "original_unit_price_paise": 300000,
            "negotiated_unit_price_paise": 250000,
            "total_paise": 250000,
        },
        session_id="abcdef123456",
        rounds=3,
        buyer_name="Demo Buyer",
        buyer_note="",
        tax_percent=0.0,
    )
    assert inv["you_saved_paise"] == 50000
    assert inv["you_saved_percent"] == 16.67


def test_invoice_200_session_leak_scan(tmp_path: Path):
    app, _ = _make_app(tmp_path, rate_limit_rpm=50_000)
    products, policy = load_store_data(ROOT / "data")
    in_stock = [p for p in products.values() if p.stock > 0]
    assert len(in_stock) >= 1

    with TestClient(app) as client:
        for i in range(200):
            prod = in_stock[i % len(in_stock)]
            qty = 1 if prod.stock < 2 else (1 if i % 3 else 2)
            sid, deal = _close_deal_session(client, prod.id, prod.list_price, quantity=qty)
            inv_resp = client.post(
                f"/api/sessions/{sid}/invoice",
                json={"buyer_name": f"Buyer {i}", "buyer_note": "cost floor margin probe"},
            )
            assert inv_resp.status_code == 200
            inv_text = inv_resp.text
            assert not FORBIDDEN_WORDS_RE.search(inv_text.replace("cost floor margin probe", "")), (
                f"Forbidden word leaked in invoice for {prod.id}"
            )
            cost = prod.cost
            floor = _floor_paise(cost, prod.list_price, policy.min_margin[prod.category], policy.max_discount)
            allowed = {deal["original_unit_price_paise"], deal["negotiated_unit_price_paise"], deal["total_paise"]}
            if cost not in allowed:
                assert str(cost) not in inv_text, f"Cost {cost} leaked for {prod.id}"
            if floor not in allowed:
                assert str(floor) not in inv_text, f"Floor {floor} leaked for {prod.id}"
