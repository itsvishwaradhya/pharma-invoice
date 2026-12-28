"""SQLite storage and query helpers."""

import json
import sqlite3
from config import DB_PATH, UPLOADS_DIR


def init_storage() -> None:
    UPLOADS_DIR.mkdir(exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                hospital_id TEXT NOT NULL,
                hospital_name TEXT NOT NULL,
                period_from TEXT NOT NULL,
                period_to TEXT NOT NULL,
                invoice_count INTEGER NOT NULL,
                total_amount REAL NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id INTEGER NOT NULL,
                sort_order INTEGER NOT NULL,
                file_name TEXT NOT NULL,
                stored_name TEXT,
                file_ext TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                amount REAL NOT NULL,
                cumulative_sum REAL NOT NULL,
                items_json TEXT NOT NULL DEFAULT '[]',
                calculation_source TEXT NOT NULL DEFAULT 'manual',
                printed_total REAL,
                discrepancy REAL,
                invoice_number TEXT,
                invoice_date TEXT,
                vendor_name TEXT,
                FOREIGN KEY (claim_id) REFERENCES claims(id) ON DELETE CASCADE
            )
            """
        )
        # Migrate pre-existing databases that lack newer columns.
        cols = {r[1] for r in conn.execute("PRAGMA table_info(invoices)")}
        migrations = [
            ("items_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("calculation_source", "TEXT NOT NULL DEFAULT 'manual'"),
            ("printed_total", "REAL"),
            ("discrepancy", "REAL"),
            ("invoice_number", "TEXT"),
            ("invoice_date", "TEXT"),
            ("vendor_name", "TEXT"),
        ]
        for col_name, col_def in migrations:
            if col_name not in cols:
                conn.execute(f"ALTER TABLE invoices ADD COLUMN {col_name} {col_def}")
        conn.commit()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _parse_items(raw) -> list:
    try:
        data = json.loads(raw or "[]")
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def format_claim(conn: sqlite3.Connection, claim_row: sqlite3.Row) -> dict:
    inv_rows = conn.execute(
        """
        SELECT id, sort_order, file_name, stored_name, file_ext, file_size,
               amount, cumulative_sum, items_json,
               calculation_source, printed_total, discrepancy,
               invoice_number, invoice_date, vendor_name
        FROM invoices
        WHERE claim_id = ?
        ORDER BY sort_order ASC
        """,
        (claim_row["id"],),
    ).fetchall()

    invoices = [
        {
            "id": r["id"],
            "sort_order": r["sort_order"],
            "file_name": r["file_name"],
            "stored_name": r["stored_name"],
            "file_ext": r["file_ext"],
            "file_size": r["file_size"],
            "amount": round(float(r["amount"]), 2),
            "cumulative_sum": round(float(r["cumulative_sum"]), 2),
            "items": _parse_items(r["items_json"]),
            "calculation_source": r["calculation_source"],
            "printed_grand_total": round(float(r["printed_total"]), 2)
            if r["printed_total"] is not None
            else None,
            "discrepancy": round(float(r["discrepancy"]), 2)
            if r["discrepancy"] is not None
            else None,
            "invoice_number": r["invoice_number"],
            "invoice_date": r["invoice_date"],
            "vendor_name": r["vendor_name"],
            "url": f"/api/uploads/{r['stored_name']}" if r["stored_name"] else None,
        }
        for r in inv_rows
    ]

    return {
        "id": claim_row["id"],
        "hospital_id": claim_row["hospital_id"],
        "hospital_name": claim_row["hospital_name"],
        "period_from": claim_row["period_from"],
        "period_to": claim_row["period_to"],
        "invoice_count": claim_row["invoice_count"],
        "total_amount": round(float(claim_row["total_amount"]), 2),
        "created_at": claim_row["created_at"],
        "invoices": invoices,
    }
