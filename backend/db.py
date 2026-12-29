"""Microsoft SQL Server (MSSQL) storage and query helpers via pyodbc."""

import json
import sys
from contextlib import contextmanager
from typing import Any, Iterator
from urllib.parse import parse_qs, unquote, urlparse

import pyodbc

from config import MSSQL_TIMEOUT_SECONDS, UPLOADS_DIR, get_mssql_connection
from errors import ConfigurationError

_PREFERRED_DRIVERS = (
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "SQL Server Native Client 11.0",
    "SQL Server",
)

_ADO_TO_ODBC_KEYS = {
    "driver": "DRIVER",
    "server": "SERVER",
    "data source": "SERVER",
    "addr": "SERVER",
    "address": "SERVER",
    "database": "DATABASE",
    "initial catalog": "DATABASE",
    "uid": "UID",
    "user id": "UID",
    "user": "UID",
    "pwd": "PWD",
    "password": "PWD",
    "trusted_connection": "Trusted_Connection",
    "integrated security": "Trusted_Connection",
    "encrypt": "Encrypt",
    "trustservercertificate": "TrustServerCertificate",
    "connection timeout": "Connection Timeout",
    "connect timeout": "Connection Timeout",
    "timeout": "Connection Timeout",
    "application name": "APP",
    "multipleactiveresultsets": "MARS_Connection",
}


def pick_sql_server_driver() -> str:
    """Return the newest installed SQL Server ODBC driver on this machine."""
    installed = set(pyodbc.drivers())
    for candidate in _PREFERRED_DRIVERS:
        if candidate in installed:
            return candidate
    for name in sorted(installed):
        if "sql server" in name.lower():
            return name
    raise ConfigurationError(
        "No SQL Server ODBC driver is installed. Install 'ODBC Driver 18 for SQL Server'.",
        code="MSSQL_DRIVER_MISSING",
    )


def _normalize_bool(val: str) -> str:
    low = val.strip().lower()
    if low in ("true", "yes", "sspi", "1"):
        return "yes"
    if low in ("false", "no", "0"):
        return "no"
    return val.strip()


def _parse_kv_pairs(raw: str) -> dict[str, str]:
    pairs: dict[str, str] = {}
    for part in raw.split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        odbc_key = _ADO_TO_ODBC_KEYS.get(k.strip().lower())
        if not odbc_key:
            continue
        val = v.strip()
        if odbc_key in ("Trusted_Connection", "Encrypt", "TrustServerCertificate", "MARS_Connection"):
            val = _normalize_bool(val)
        pairs[odbc_key] = val
    return pairs


def _parse_uri(raw: str) -> dict[str, str]:
    parsed = urlparse(raw)
    qs = parse_qs(parsed.query)
    pairs: dict[str, str] = {}

    if parsed.hostname:
        server = parsed.hostname
        if parsed.port:
            server = f"{server},{parsed.port}"
        pairs["SERVER"] = server
    db = parsed.path.lstrip("/")
    if db:
        pairs["DATABASE"] = unquote(db)
    if parsed.username:
        pairs["UID"] = unquote(parsed.username)
    if parsed.password:
        pairs["PWD"] = unquote(parsed.password)

    for k, vals in qs.items():
        if not vals:
            continue
        odbc_key = _ADO_TO_ODBC_KEYS.get(k.strip().lower())
        if odbc_key:
            val = unquote(vals[0])
            if odbc_key in ("Trusted_Connection", "Encrypt", "TrustServerCertificate", "MARS_Connection"):
                val = _normalize_bool(val)
            pairs[odbc_key] = val
    return pairs


def build_odbc_connection_string(raw: str, driver_override: str | None = None) -> str:
    """Normalize ODBC, ADO.NET, or SQL URI connection strings into a pyodbc string."""
    cleaned = (raw or "").strip()
    if not cleaned:
        raise ConfigurationError(
            "MSSQL_CONNECTION is not configured. Set it in your environment or .env file.",
            code="MSSQL_NOT_CONFIGURED",
        )

    pairs = _parse_uri(cleaned) if "://" in cleaned else _parse_kv_pairs(cleaned)
    if not pairs.get("SERVER"):
        raise ConfigurationError(
            "MSSQL_CONNECTION is missing a Server / Data Source value.",
            code="MSSQL_INVALID_CONFIG",
        )

    if "DRIVER" not in pairs:
        driver = driver_override or pick_sql_server_driver()
        pairs["DRIVER"] = driver if driver.startswith("{") else f"{{{driver}}}"

    # Default TrustServerCertificate=yes for ODBC Driver 18 local/dev servers unless explicitly set.
    if "18" in pairs["DRIVER"] and "TrustServerCertificate" not in pairs and "Encrypt" not in pairs:
        pairs["TrustServerCertificate"] = "yes"

    return ";".join(f"{k}={v}" for k, v in pairs.items()) + ";"


@contextmanager
def get_db() -> Iterator[pyodbc.Connection]:
    """Yield a pyodbc connection, rolling back on error and always closing."""
    conn_str = build_odbc_connection_string(get_mssql_connection())
    conn = pyodbc.connect(conn_str, timeout=MSSQL_TIMEOUT_SECONDS, autocommit=False)
    try:
        yield conn
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass


def fetch_one_dict(cursor: pyodbc.Cursor) -> dict[str, Any] | None:
    row = cursor.fetchone()
    if row is None:
        return None
    cols = [col[0] for col in cursor.description]
    return dict(zip(cols, row))


def fetch_all_dicts(cursor: pyodbc.Cursor) -> list[dict[str, Any]]:
    rows = cursor.fetchall()
    if not rows:
        return []
    cols = [col[0] for col in cursor.description]
    return [dict(zip(cols, r)) for r in rows]


def init_storage() -> None:
    """Create upload directory and ensure MSSQL claims/invoices tables exist."""
    UPLOADS_DIR.mkdir(exist_ok=True)
    if not get_mssql_connection():
        print(
            "[WARN] MSSQL_CONNECTION is empty in .env — database endpoints will return 503 until configured.",
            file=sys.stderr,
        )
        return

    with get_db() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            IF OBJECT_ID(N'dbo.claims', N'U') IS NULL
            CREATE TABLE dbo.claims (
                id INT IDENTITY(1,1) PRIMARY KEY,
                hospital_id NVARCHAR(100) NOT NULL,
                hospital_name NVARCHAR(200) NOT NULL,
                period_from NVARCHAR(10) NOT NULL,
                period_to NVARCHAR(10) NOT NULL,
                invoice_count INT NOT NULL,
                total_amount DECIMAL(14, 2) NOT NULL,
                created_at NVARCHAR(40) NOT NULL
            )
            """
        )
        cur.execute(
            """
            IF OBJECT_ID(N'dbo.invoices', N'U') IS NULL
            CREATE TABLE dbo.invoices (
                id INT IDENTITY(1,1) PRIMARY KEY,
                claim_id INT NOT NULL,
                sort_order INT NOT NULL,
                file_name NVARCHAR(255) NOT NULL,
                stored_name NVARCHAR(300) NULL,
                file_ext NVARCHAR(20) NOT NULL,
                file_size BIGINT NOT NULL,
                amount DECIMAL(14, 2) NOT NULL,
                cumulative_sum DECIMAL(14, 2) NOT NULL,
                items_json NVARCHAR(MAX) NOT NULL CONSTRAINT DF_invoices_items_json DEFAULT N'[]',
                calculation_source NVARCHAR(40) NOT NULL CONSTRAINT DF_invoices_calc_src DEFAULT N'manual',
                printed_total DECIMAL(14, 2) NULL,
                discrepancy DECIMAL(14, 2) NULL,
                invoice_number NVARCHAR(100) NULL,
                invoice_date NVARCHAR(64) NULL,
                vendor_name NVARCHAR(200) NULL,
                CONSTRAINT FK_invoices_claim_id FOREIGN KEY (claim_id)
                    REFERENCES dbo.claims(id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()
    print("[OK] Connected to MSSQL and verified dbo.claims / dbo.invoices tables.")


def _parse_items(raw: Any) -> list:
    try:
        data = json.loads(raw or "[]")
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def format_claim(conn: pyodbc.Connection, claim_row: dict[str, Any]) -> dict[str, Any]:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id, sort_order, file_name, stored_name, file_ext, file_size,
               amount, cumulative_sum, items_json,
               calculation_source, printed_total, discrepancy,
               invoice_number, invoice_date, vendor_name
        FROM dbo.invoices
        WHERE claim_id = ?
        ORDER BY sort_order ASC
        """,
        (claim_row["id"],),
    )
    inv_rows = fetch_all_dicts(cur)

    invoices = [
        {
            "id": int(r["id"]),
            "sort_order": int(r["sort_order"]),
            "file_name": r["file_name"],
            "stored_name": r["stored_name"],
            "file_ext": r["file_ext"],
            "file_size": int(r["file_size"]),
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
        "id": int(claim_row["id"]),
        "hospital_id": claim_row["hospital_id"],
        "hospital_name": claim_row["hospital_name"],
        "period_from": claim_row["period_from"],
        "period_to": claim_row["period_to"],
        "invoice_count": int(claim_row["invoice_count"]),
        "total_amount": round(float(claim_row["total_amount"]), 2),
        "created_at": claim_row["created_at"],
        "invoices": invoices,
    }
