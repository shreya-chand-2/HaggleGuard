"""Invoice routes for closed deals (strictly public data, no-store, integrity-verified)."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from backend.app.api.invoices import (
    build_invoice_content,
    compute_content_hash,
    sanitize_invoice_text,
)

router = APIRouter(prefix="/api", tags=["invoices"])


class CreateInvoiceRequest(BaseModel):
    buyer_name: str | None = None
    buyer_note: str | None = None


def _no_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.post("/sessions/{session_id}/invoice")
def create_session_invoice(
    session_id: str,
    payload: CreateInvoiceRequest,
    request: Request,
    response: Response,
) -> dict:
    _no_cache(response)
    store = request.app.state.store
    record = store.get_session(session_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if record["status"] != "deal" or not record.get("deal"):
        raise HTTPException(status_code=409, detail="Invoices are only available for closed deals.")

    buyer_name = sanitize_invoice_text(payload.buyer_name, max_len=60, default="Demo Buyer")
    buyer_note = sanitize_invoice_text(payload.buyer_note, max_len=120, default="")
    tax_percent = request.app.state.settings.invoice_tax_percent
    deal = record["deal"]
    rounds = int(record["round_number"])

    row = store.create_or_get_invoice(
        session_id=session_id,
        buyer_name=buyer_name,
        buyer_note=buyer_note,
        content_builder=lambda invoice_number, created_at: build_invoice_content(
            invoice_number=invoice_number,
            created_at=created_at,
            deal=deal,
            session_id=session_id,
            rounds=rounds,
            buyer_name=buyer_name,
            buyer_note=buyer_note,
            tax_percent=tax_percent,
        ),
    )
    return json.loads(row["content_json"])


@router.get("/invoices/{invoice_number}")
def get_invoice(invoice_number: str, request: Request, response: Response) -> dict:
    _no_cache(response)
    row = request.app.state.store.get_invoice(invoice_number)
    if row is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    return json.loads(row["content_json"])


@router.get("/invoices/{invoice_number}/verify")
def verify_invoice(invoice_number: str, request: Request, response: Response) -> dict:
    _no_cache(response)
    row = request.app.state.store.get_invoice(invoice_number)
    if row is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    content = json.loads(row["content_json"])
    stored_hash = row["content_hash"]
    recomputed = compute_content_hash(content)
    return {
        "valid": stored_hash == recomputed,
        "content_hash": stored_hash,
        "recomputed_hash": recomputed,
    }
