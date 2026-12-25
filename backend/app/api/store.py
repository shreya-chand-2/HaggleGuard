"""SQLite persistence for API sessions, turns, and closed deals with TTL cleanup."""

from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class SessionStore:
    """Thread-safe SQLite store for negotiation sessions and deals."""

    def __init__(self, db_path: Path, ttl_seconds: int = 3600, invoice_ttl_seconds: int = 86400) -> None:
        self.db_path = db_path
        self.ttl_seconds = ttl_seconds
        self.invoice_ttl_seconds = invoice_ttl_seconds
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    product_id TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    language TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    buyer_persona TEXT,
                    seed INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    round_number INTEGER NOT NULL,
                    opening_ask_paise INTEGER NOT NULL,
                    buyer_offer_history_json TEXT NOT NULL,
                    previous_asks_json TEXT NOT NULL,
                    turns_json TEXT NOT NULL,
                    public_turns_json TEXT NOT NULL,
                    final_total_paise INTEGER NOT NULL,
                    deal_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at_epoch REAL NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS deals (
                    session_id TEXT PRIMARY KEY,
                    product_id TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    original_unit_price_paise INTEGER NOT NULL,
                    negotiated_unit_price_paise INTEGER NOT NULL,
                    discount_percent REAL NOT NULL,
                    total_paise INTEGER NOT NULL,
                    timestamp TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS invoice_seq (
                    id INTEGER PRIMARY KEY AUTOINCREMENT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS invoices (
                    invoice_number TEXT PRIMARY KEY,
                    session_id TEXT UNIQUE NOT NULL,
                    created_at TEXT NOT NULL,
                    created_at_epoch REAL NOT NULL,
                    buyer_name TEXT NOT NULL,
                    buyer_note TEXT,
                    content_json TEXT NOT NULL,
                    content_hash TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def cleanup_expired(self) -> int:
        now = time.time()
        session_cutoff = now - self.ttl_seconds
        invoice_cutoff = now - self.invoice_ttl_seconds
        with self._connect() as conn:
            cur_s = conn.execute("DELETE FROM sessions WHERE updated_at_epoch < ?", (session_cutoff,))
            cur_i = conn.execute("DELETE FROM invoices WHERE created_at_epoch < ?", (invoice_cutoff,))
            conn.commit()
            return cur_s.rowcount + cur_i.rowcount

    def create_session(self, record: dict[str, Any]) -> None:
        self.cleanup_expired()
        now_iso = datetime.now(timezone.utc).isoformat()
        now_epoch = time.time()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, product_id, quantity, language, mode, buyer_persona, seed,
                    status, round_number, opening_ask_paise, buyer_offer_history_json,
                    previous_asks_json, turns_json, public_turns_json, final_total_paise,
                    deal_json, created_at, updated_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["session_id"],
                    record["product_id"],
                    record["quantity"],
                    record["language"],
                    record["mode"],
                    record.get("buyer_persona"),
                    record["seed"],
                    record["status"],
                    record["round_number"],
                    record["opening_ask_paise"],
                    json.dumps(record.get("buyer_offer_history", [])),
                    json.dumps(record.get("previous_asks", {})),
                    json.dumps(record.get("turns", [])),
                    json.dumps(record.get("public_turns", [])),
                    record.get("final_total_paise", 0),
                    json.dumps(record["deal"]) if record.get("deal") else None,
                    now_iso,
                    now_epoch,
                ),
            )
            conn.commit()

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        self.cleanup_expired()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "session_id": row["session_id"],
            "product_id": row["product_id"],
            "quantity": row["quantity"],
            "language": row["language"],
            "mode": row["mode"],
            "buyer_persona": row["buyer_persona"],
            "seed": row["seed"],
            "status": row["status"],
            "round_number": row["round_number"],
            "opening_ask_paise": row["opening_ask_paise"],
            "buyer_offer_history": json.loads(row["buyer_offer_history_json"]),
            "previous_asks": json.loads(row["previous_asks_json"]),
            "turns": json.loads(row["turns_json"]),
            "public_turns": json.loads(row["public_turns_json"]),
            "final_total_paise": row["final_total_paise"],
            "deal": json.loads(row["deal_json"]) if row["deal_json"] else None,
            "created_at": row["created_at"],
        }

    def update_session(self, record: dict[str, Any]) -> None:
        now_epoch = time.time()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE sessions
                SET status = ?, round_number = ?, buyer_offer_history_json = ?,
                    previous_asks_json = ?, turns_json = ?, public_turns_json = ?,
                    final_total_paise = ?, deal_json = ?, updated_at_epoch = ?
                WHERE session_id = ?
                """,
                (
                    record["status"],
                    record["round_number"],
                    json.dumps(record["buyer_offer_history"]),
                    json.dumps(record["previous_asks"]),
                    json.dumps(record["turns"]),
                    json.dumps(record["public_turns"]),
                    record["final_total_paise"],
                    json.dumps(record["deal"]) if record.get("deal") else None,
                    now_epoch,
                    record["session_id"],
                ),
            )
            if record.get("deal"):
                deal = record["deal"]
                conn.execute(
                    """
                    INSERT OR REPLACE INTO deals (
                        session_id, product_id, product_name, quantity,
                        original_unit_price_paise, negotiated_unit_price_paise,
                        discount_percent, total_paise, timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        deal["session_id"],
                        deal["product_id"],
                        deal["product_name"],
                        deal["quantity"],
                        deal["original_unit_price_paise"],
                        deal["negotiated_unit_price_paise"],
                        deal["discount_percent"],
                        deal["total_paise"],
                        deal["timestamp"],
                    ),
                )
            conn.commit()

    def list_sessions_summary(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT session_id, product_id, quantity, status, round_number, final_total_paise, created_at FROM sessions"
            ).fetchall()
        return [dict(r) for r in rows]

    def list_deals(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM deals").fetchall()
        return [dict(r) for r in rows]

    def create_or_get_invoice(
        self,
        session_id: str,
        buyer_name: str,
        buyer_note: str,
        content_builder,
    ) -> dict[str, Any]:
        """Idempotently create or return the invoice for a closed deal session."""
        self.cleanup_expired()
        now_iso = datetime.now(timezone.utc).isoformat()
        now_epoch = time.time()
        year = now_iso[:4]
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM invoices WHERE session_id = ?", (session_id,)
            ).fetchone()
            if existing is not None:
                return dict(existing)

            cur = conn.execute("INSERT INTO invoice_seq DEFAULT VALUES")
            seq = int(cur.lastrowid)
            invoice_number = f"HG-{year}-{seq:06d}"
            content = content_builder(invoice_number, now_iso)
            content_json = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            content_hash = content["content_hash"]

            conn.execute(
                """
                INSERT INTO invoices (
                    invoice_number, session_id, created_at, created_at_epoch,
                    buyer_name, buyer_note, content_json, content_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    invoice_number,
                    session_id,
                    now_iso,
                    now_epoch,
                    buyer_name,
                    buyer_note,
                    content_json,
                    content_hash,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM invoices WHERE invoice_number = ?", (invoice_number,)
            ).fetchone()
            return dict(row)

    def get_invoice(self, invoice_number: str) -> dict[str, Any] | None:
        self.cleanup_expired()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM invoices WHERE invoice_number = ?", (invoice_number,)
            ).fetchone()
        return dict(row) if row is not None else None
