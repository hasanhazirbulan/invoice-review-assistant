"""Persist validation results and manual decisions in a local SQLite database."""
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from .extraction import Invoice

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY,
    digest TEXT NOT NULL UNIQUE,
    filename TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('validated', 'pending', 'approved', 'rejected')),
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    invoice_id INTEGER PRIMARY KEY REFERENCES invoices(id),
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')),
    reviewer TEXT NOT NULL,
    reason TEXT NOT NULL,
    decided_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


@contextmanager
def database(path: Path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA)
        yield connection
    finally:
        connection.close()


def invoice_record(row: sqlite3.Row) -> dict:
    return {**dict(row), "payload": json.loads(row["payload"])}


def submit(connection, filename: str, data: bytes, invoice: Invoice) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    status = "pending" if invoice.needs_review else "validated"
    payload = json.dumps(asdict(invoice), default=str)
    with connection:
        connection.execute(
            """INSERT INTO invoices (digest, filename, status, payload) VALUES (?, ?, ?, ?)
               ON CONFLICT(digest) DO NOTHING""",
            (digest, filename, status, payload),
        )
        row = connection.execute(
            "SELECT * FROM invoices WHERE digest = ?", (digest,)
        ).fetchone()
    return invoice_record(row)


def pending(connection) -> list[dict]:
    rows = connection.execute("SELECT * FROM invoices WHERE status = 'pending' ORDER BY id")
    return [invoice_record(row) for row in rows]


def validated(connection) -> list[dict]:
    rows = connection.execute("SELECT * FROM invoices WHERE status = 'validated' ORDER BY id DESC")
    return [invoice_record(row) for row in rows]


def decide(connection, invoice_id: int, decision: str, reviewer: str, reason: str) -> dict:
    reviewer, reason = reviewer.strip(), reason.strip()
    if decision not in {"approved", "rejected"} or not reviewer or not reason:
        raise ValueError("A valid decision, reviewer, and reason are required.")
    with connection:
        updated = connection.execute(
            "UPDATE invoices SET status = ? WHERE id = ? AND status = 'pending'",
            (decision, invoice_id),
        )
        if updated.rowcount != 1:
            raise ValueError("No pending invoice with that ID.")
        connection.execute(
            "INSERT INTO decisions (invoice_id, decision, reviewer, reason) VALUES (?, ?, ?, ?)",
            (invoice_id, decision, reviewer, reason),
        )
        return history(connection, invoice_id)[0]


def history(connection, invoice_id: int) -> list[dict]:
    rows = connection.execute(
        "SELECT * FROM decisions WHERE invoice_id = ?", (invoice_id,)
    )
    return [dict(row) for row in rows]


def completed_reviews(connection) -> list[dict]:
    rows = connection.execute(
        """SELECT decisions.*, invoices.filename, invoices.payload
           FROM decisions JOIN invoices ON invoices.id = decisions.invoice_id
           ORDER BY decided_at DESC, invoice_id DESC"""
    )
    return [invoice_record(row) for row in rows]
