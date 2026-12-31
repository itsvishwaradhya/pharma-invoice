"""Zero-dependency Python backend for Hospital Invoice Claim."""

import base64
import csv
import io
import json
import mimetypes
import re
import sys
import traceback
import uuid
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import pyodbc

from calculator import calculate_invoice
from config import (
    FRONTEND_DIST_DIR,
    HOSPITALS,
    MAX_FILE_SIZE,
    UPLOADS_DIR,
    get_gemini_api_key,
    get_gemini_model,
    get_mssql_connection,
)
from db import fetch_all_dicts, fetch_one_dict, format_claim, get_db, init_storage
from errors import (
    AppError,
    BadRequestError,
    DatabaseError,
    NotFoundError,
    PayloadTooLargeError,
    ValidationError,
)
from gemini_extractor import extract_invoice_with_gemini
from validators import get_extension, safe_filename, validate_claim_payload, validate_file_signature


_MIME_OVERRIDES = {
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".ico": "image/x-icon",
}


class ClaimRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        print(f"[{self.log_date_time_string()}] {format % args}")

    def send_json(self, payload: dict | list, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def send_error_response(self, err: AppError) -> None:
        self.send_json(err.to_dict(), err.status)

    def handle_request(self, handler) -> None:
        """Centralized error boundary for all HTTP methods."""
        try:
            handler()
        except (BrokenPipeError, ConnectionResetError):
            # Client closed connection before response completed
            return
        except AppError as err:
            self.send_error_response(err)
        except pyodbc.Error:
            traceback.print_exc(file=sys.stderr)
            self.send_error_response(DatabaseError())
        except Exception:
            traceback.print_exc(file=sys.stderr)
            self.send_error_response(
                AppError(
                    "An unexpected server error occurred.",
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    "INTERNAL_ERROR",
                )
            )

    def read_json_body(self) -> dict:
        length_raw = self.headers.get("Content-Length", "0")
        try:
            length = int(length_raw)
        except ValueError:
            raise BadRequestError("Invalid Content-Length header.")

        if length < 0:
            raise BadRequestError("Invalid Content-Length header.")
        if length > 60 * 1024 * 1024:
            raise PayloadTooLargeError("Request payload exceeds 60 MB limit.")

        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise BadRequestError("Request body must be valid UTF-8 JSON.")

        if not isinstance(data, dict):
            raise BadRequestError("JSON payload must be an object.")
        return data

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        self.handle_request(self._dispatch_get)

    def send_file(self, target: Path, cache_control: str | None = None) -> None:
        ext = target.suffix.lower()
        mime_type = _MIME_OVERRIDES.get(ext) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Length", str(len(data)))
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(data)

    def _serve_frontend(self, path: str) -> bool:
        dist_root = FRONTEND_DIST_DIR.resolve()
        dist_index = dist_root / "index.html"

        if dist_index.is_file():
            if path in ("/", "/index.html"):
                self.send_file(dist_index, cache_control="no-cache")
                return True
            rel = path.lstrip("/")
            if rel and not rel.startswith("api/"):
                candidate = (dist_root / rel).resolve()
                if dist_root in candidate.parents and candidate.is_file():
                    self.send_file(candidate)
                    return True
                # SPA fallback for client routes (skip paths with file extensions)
                if "." not in Path(rel).name:
                    self.send_file(dist_index, cache_control="no-cache")
                    return True
        return False

    def _dispatch_get(self) -> None:
        path = urlparse(self.path).path

        if not path.startswith("/api/"):
            if self._serve_frontend(path):
                return
            raise NotFoundError(f"Resource '{path}' not found.")

        if path == "/api/health":
            self.send_json(
                {
                    "status": "ok",
                    "service": "hospital-invoice-backend",
                    "database": "mssql",
                    "db_configured": bool(get_mssql_connection()),
                    "extractor": "gemini",
                    "gemini_configured": bool(get_gemini_api_key()),
                    "gemini_model": get_gemini_model(),
                }
            )
            return

        if path == "/api/hospitals":
            self.send_json({"hospitals": HOSPITALS})
            return

        if path == "/api/claims":
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute("SELECT * FROM dbo.claims ORDER BY id DESC")
                rows = fetch_all_dicts(cur)
                claims = [format_claim(conn, r) for r in rows]
            self.send_json({"claims": claims})
            return

        m_claim = re.fullmatch(r"/api/claims/(\d+)", path)
        if m_claim:
            claim_id = int(m_claim.group(1))
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute("SELECT * FROM dbo.claims WHERE id = ?", (claim_id,))
                row = fetch_one_dict(cur)
                if not row:
                    raise NotFoundError(f"Claim #{claim_id} not found.")
                self.send_json({"claim": format_claim(conn, row)})
            return

        m_export = re.fullmatch(r"/api/claims/(\d+)/export", path)
        if m_export:
            claim_id = int(m_export.group(1))
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute("SELECT * FROM dbo.claims WHERE id = ?", (claim_id,))
                row = fetch_one_dict(cur)
                if not row:
                    raise NotFoundError(f"Claim #{claim_id} not found.")
                claim = format_claim(conn, row)

            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(
                [
                    "Claim ID",
                    "Hospital",
                    "Claim Period From",
                    "Claim Period To",
                    "#",
                    "Invoice File",
                    "Amount",
                    "Running Total",
                ]
            )
            for inv in claim["invoices"]:
                writer.writerow(
                    [
                        claim["id"],
                        claim["hospital_name"],
                        claim["period_from"],
                        claim["period_to"],
                        inv["sort_order"],
                        inv["file_name"],
                        f"{inv['amount']:.2f}",
                        f"{inv['cumulative_sum']:.2f}",
                    ]
                )
            data = buf.getvalue().encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="claim-{claim["id"]}.csv"',
            )
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        m_upload = re.fullmatch(r"/api/uploads/([A-Za-z0-9._-]+)", path)
        if m_upload:
            stored_name = m_upload.group(1)
            target = (UPLOADS_DIR / stored_name).resolve()
            if UPLOADS_DIR.resolve() not in target.parents or not target.exists():
                raise NotFoundError("Uploaded file not found.")
            mime_type, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime_type or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        raise NotFoundError(f"Endpoint '{path}' not found.")

    def do_POST(self) -> None:
        self.handle_request(self._dispatch_post)

    def _dispatch_post(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/claims":
            self.handle_create_claim()
            return
        if path == "/api/parse-amount":
            self.handle_parse_amount()
            return
        if path == "/api/calculate":
            self.handle_calculate()
            return
        raise NotFoundError(f"Endpoint '{path}' not found.")

    def do_DELETE(self) -> None:
        self.handle_request(self._dispatch_delete)

    def _dispatch_delete(self) -> None:
        path = urlparse(self.path).path
        m_claim = re.fullmatch(r"/api/claims/(\d+)", path)
        if not m_claim:
            raise NotFoundError(f"Endpoint '{path}' not found.")

        claim_id = int(m_claim.group(1))
        with get_db() as conn:
            cur = conn.cursor()
            cur.execute("SELECT id FROM dbo.claims WHERE id = ?", (claim_id,))
            if not cur.fetchone():
                raise NotFoundError(f"Claim #{claim_id} not found.")

            cur.execute(
                "SELECT stored_name FROM dbo.invoices WHERE claim_id = ? AND stored_name IS NOT NULL",
                (claim_id,),
            )
            stored_files = fetch_all_dicts(cur)

            cur.execute("DELETE FROM dbo.claims WHERE id = ?", (claim_id,))
            conn.commit()

        for sf in stored_files:
            target = (UPLOADS_DIR / sf["stored_name"]).resolve()
            if UPLOADS_DIR.resolve() in target.parents and target.exists():
                target.unlink(missing_ok=True)

        self.send_json({"deleted": True, "id": claim_id})

    def handle_parse_amount(self) -> None:
        body = self.read_json_body()
        filename = str(body.get("file_name", "")).strip()
        if not filename:
            raise BadRequestError("file_name is required.")

        content_b64 = body.get("content_base64")
        if not content_b64 or not isinstance(content_b64, str):
            raise BadRequestError("content_base64 is required to parse file content.")

        payload = content_b64.split(",", 1)[1] if "," in content_b64 else content_b64
        try:
            file_bytes = base64.b64decode(payload, validate=True)
        except Exception:
            raise BadRequestError(f"Invalid base64 file data for '{filename}'.")

        if len(file_bytes) == 0:
            raise BadRequestError(f"File '{filename}' is empty.")
        if len(file_bytes) > MAX_FILE_SIZE:
            raise PayloadTooLargeError(f"File '{filename}' exceeds 10 MB limit.")

        ext = get_extension(filename)
        if not validate_file_signature(ext, file_bytes):
            raise BadRequestError(f"File '{filename}' content does not match '.{ext}' format.")

        # Step 1: Gemini AI extracts ONLY raw printed invoice fields (no arithmetic).
        extracted = extract_invoice_with_gemini(ext, file_bytes)
        # Step 2: Deterministic Python function performs ALL calculations.
        calculated = calculate_invoice(extracted)
        # Retry once if itemized extraction dropped qty/list_price instead of guessing.
        if calculated.get("incomplete_item_count", 0) > 0:
            retry_extracted = extract_invoice_with_gemini(ext, file_bytes)
            retry_calculated = calculate_invoice(retry_extracted)
            if retry_calculated.get("incomplete_item_count", 0) < calculated.get(
                "incomplete_item_count", 0
            ):
                calculated = retry_calculated
        self.send_json({"file_name": filename, **calculated})

    def handle_calculate(self) -> None:
        """Pure deterministic calculation endpoint (no AI call)."""
        body = self.read_json_body()
        items = body.get("items")
        if not isinstance(items, list):
            raise BadRequestError("items must be a list.")
        calculated = calculate_invoice(
            {
                "invoice_number": body.get("invoice_number"),
                "invoice_date": body.get("invoice_date"),
                "vendor_name": body.get("vendor_name"),
                "printed_grand_total": body.get("printed_grand_total"),
                "items": items,
            }
        )
        self.send_json(calculated)

    def handle_create_claim(self) -> None:
        body = self.read_json_body()
        validated, errors = validate_claim_payload(body)
        if errors or validated is None:
            raise ValidationError(errors)

        saved_files: list[Path] = []
        prepared_invoices: list[dict] = []

        try:
            for inv in validated["invoices"]:
                stored_name = None
                if inv["file_bytes"] is not None:
                    stored_name = f"{uuid.uuid4().hex}_{safe_filename(inv['file_name'])}"
                    dest = UPLOADS_DIR / stored_name
                    dest.write_bytes(inv["file_bytes"])
                    saved_files.append(dest)

                prepared_invoices.append(
                    {
                        "sort_order": inv["sort_order"],
                        "file_name": inv["file_name"],
                        "stored_name": stored_name,
                        "file_ext": inv["file_ext"],
                        "file_size": inv["file_size"],
                        "amount": inv["amount"],
                        "cumulative_sum": inv["cumulative_sum"],
                        "items": inv.get("items", []),
                        "calculation_source": inv.get("calculation_source", "manual"),
                        "printed_grand_total": inv.get("printed_grand_total"),
                        "discrepancy": inv.get("discrepancy"),
                        "invoice_number": inv.get("invoice_number"),
                        "invoice_date": inv.get("invoice_date"),
                        "vendor_name": inv.get("vendor_name"),
                    }
                )
        except OSError:
            for p in saved_files:
                p.unlink(missing_ok=True)
            traceback.print_exc(file=sys.stderr)
            raise AppError(
                "Failed to store uploaded invoice files.",
                HTTPStatus.INTERNAL_SERVER_ERROR,
                "FILE_STORAGE_ERROR",
            )

        try:
            created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            with get_db() as conn:
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO dbo.claims (
                        hospital_id, hospital_name, period_from, period_to,
                        invoice_count, total_amount, created_at
                    )
                    OUTPUT INSERTED.id
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        validated["hospital_id"],
                        validated["hospital_name"],
                        validated["period_from"],
                        validated["period_to"],
                        validated["invoice_count"],
                        validated["total_amount"],
                        created_at,
                    ),
                )
                claim_id = int(cur.fetchone()[0])
                cur.executemany(
                    """
                    INSERT INTO dbo.invoices (
                        claim_id, sort_order, file_name, stored_name,
                        file_ext, file_size, amount, cumulative_sum, items_json,
                        calculation_source, printed_total, discrepancy,
                        invoice_number, invoice_date, vendor_name
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            claim_id,
                            inv["sort_order"],
                            inv["file_name"],
                            inv["stored_name"],
                            inv["file_ext"],
                            inv["file_size"],
                            inv["amount"],
                            inv["cumulative_sum"],
                            json.dumps(inv.get("items", [])),
                            inv["calculation_source"],
                            inv["printed_grand_total"],
                            inv["discrepancy"],
                            inv["invoice_number"],
                            inv["invoice_date"],
                            inv["vendor_name"],
                        )
                        for inv in prepared_invoices
                    ],
                )
                conn.commit()

                cur.execute("SELECT * FROM dbo.claims WHERE id = ?", (claim_id,))
                row = fetch_one_dict(cur)
                claim_data = format_claim(conn, row)
        except pyodbc.Error:
            for p in saved_files:
                p.unlink(missing_ok=True)
            raise

        self.send_json({"claim": claim_data}, HTTPStatus.CREATED)


def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    init_storage()
    server = ThreadingHTTPServer((host, port), ClaimRequestHandler)
    print(f"Hospital Invoice Claim server running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()


if __name__ == "__main__":
    run()
