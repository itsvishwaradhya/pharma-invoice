"""Validation helpers for claims and uploaded invoice files."""

import base64
import math
import re
from datetime import date, datetime
from pathlib import Path

from config import (
    ALLOWED_EXTENSIONS,
    HOSPITAL_MAP,
    MAX_FILE_SIZE,
    MAX_FILENAME_LENGTH,
    MAX_INVOICE_AMOUNT,
    MAX_INVOICES_PER_CLAIM,
    MAX_PERIOD_DAYS,
)

# Magic-byte prefixes for common binary invoice formats
MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "pdf": (b"%PDF-",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "xlsx": (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
    "xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
}


def get_extension(filename: str) -> str:
    if "." in filename:
        return filename.rsplit(".", 1)[-1].lower()
    return "inv"


def safe_filename(filename: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)
    return cleaned[:120] or "invoice"


def parse_iso_date(value: str) -> date | None:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def validate_file_signature(ext: str, file_bytes: bytes) -> bool:
    """Return True if bytes match expected signature (or format has no binary header)."""
    signatures = MAGIC_SIGNATURES.get(ext)
    if not signatures:
        return True
    return any(file_bytes.startswith(sig) for sig in signatures)


def _sanitize_items(raw) -> list[dict]:
    """Validate optional per-invoice line items; skip malformed entries."""
    if not isinstance(raw, list):
        return []
    items: list[dict] = []
    for entry in raw[:200]:
        if not isinstance(entry, dict):
            continue
        try:
            items.append({
                "description": str(entry.get("description", ""))[:200],
                "hsn": str(entry.get("hsn", ""))[:16],
                "batch": str(entry.get("batch", ""))[:32],
                "expiry": str(entry.get("expiry", ""))[:16],
                "qty": round(float(entry.get("qty", 0)), 2),
                "list_price": round(float(entry.get("list_price", 0)), 2),
                "disc": round(float(entry.get("disc", 0)), 2),
                "tax_pct": round(float(entry.get("tax_pct", 0)), 2),
                "taxable": round(float(entry.get("taxable", 0)), 2),
                "tax": round(float(entry.get("tax", 0)), 2),
                "amount": round(float(entry.get("amount", 0)), 2),
            })
        except (TypeError, ValueError):
            continue
    return items


def validate_claim_payload(body: dict) -> tuple[dict | None, list[dict]]:
    """Validate claim payload and decode base64 file bytes.

    Returns (validated_data, errors). When errors is non-empty, validated_data is None.
    """
    errors: list[dict] = []

    def add_error(field: str, message: str) -> None:
        errors.append({"field": field, "message": message})

    # Hospital
    hospital_id = str(body.get("hospital_id", "")).strip()
    if not hospital_id:
        add_error("hospital_id", "Please select a hospital.")
    elif hospital_id not in HOSPITAL_MAP:
        add_error("hospital_id", f"Unknown hospital '{hospital_id}'.")

    # Claim period
    period_from_raw = str(body.get("period_from", "")).strip()
    period_to_raw = str(body.get("period_to", "")).strip()
    from_date = parse_iso_date(period_from_raw)
    to_date = parse_iso_date(period_to_raw)
    today = date.today()

    if not from_date:
        add_error("period_from", "Start date must be a valid YYYY-MM-DD date.")
    elif from_date > today:
        add_error("period_from", "Start date cannot be in the future.")

    if not to_date:
        add_error("period_to", "End date must be a valid YYYY-MM-DD date.")
    elif to_date > today:
        add_error("period_to", "End date cannot be in the future.")

    if from_date and to_date:
        if from_date > to_date:
            add_error("period_to", "End date cannot be earlier than start date.")
        elif (to_date - from_date).days > MAX_PERIOD_DAYS:
            add_error(
                "period_to",
                f"Claim period cannot exceed {MAX_PERIOD_DAYS} days.",
            )

    # Invoices list
    raw_invoices = body.get("invoices")
    if not isinstance(raw_invoices, list) or len(raw_invoices) == 0:
        add_error("invoices", "Please upload at least one invoice.")
        return None, errors

    if len(raw_invoices) > MAX_INVOICES_PER_CLAIM:
        add_error(
            "invoices",
            f"Maximum {MAX_INVOICES_PER_CLAIM} invoices allowed per claim.",
        )
        return None, errors

    validated_invoices: list[dict] = []
    seen_files: set[tuple[str, int]] = set()
    running_total = 0.0

    for idx, item in enumerate(raw_invoices, start=1):
        prefix = f"invoices[{idx - 1}]"
        if not isinstance(item, dict):
            add_error(prefix, f"Invoice #{idx} must be an object.")
            continue

        file_name = str(item.get("name", "")).strip()
        if not file_name:
            add_error(f"{prefix}.name", f"Invoice #{idx} is missing a file name.")
            continue
        if len(file_name) > MAX_FILENAME_LENGTH:
            add_error(
                f"{prefix}.name",
                f"File name for invoice #{idx} exceeds {MAX_FILENAME_LENGTH} characters.",
            )
            continue

        ext = get_extension(file_name)
        if ext not in ALLOWED_EXTENSIONS:
            add_error(
                f"{prefix}.name",
                f"Unsupported file type '.{ext}' for '{file_name}'.",
            )
            continue

        # Amount validation
        try:
            raw_amt = float(item.get("amount", 0))
        except (ValueError, TypeError):
            add_error(f"{prefix}.amount", f"Amount for '{file_name}' must be a valid number.")
            continue

        if not math.isfinite(raw_amt):
            add_error(f"{prefix}.amount", f"Amount for '{file_name}' must be finite.")
            continue

        amount = round(raw_amt, 2)
        if amount <= 0:
            add_error(f"{prefix}.amount", f"Amount for '{file_name}' must be greater than 0.")
            continue
        if amount > MAX_INVOICE_AMOUNT:
            add_error(
                f"{prefix}.amount",
                f"Amount for '{file_name}' exceeds maximum limit ({MAX_INVOICE_AMOUNT:,.0f}).",
            )
            continue

        # File bytes / size validation
        file_bytes: bytes | None = None
        file_size = 0
        content_b64 = item.get("content_base64")

        if content_b64 is not None and content_b64 != "":
            if not isinstance(content_b64, str):
                add_error(f"{prefix}.file", f"Invalid file payload for '{file_name}'.")
                continue
            payload = content_b64.split(",", 1)[1] if "," in content_b64 else content_b64
            try:
                file_bytes = base64.b64decode(payload, validate=True)
            except Exception:
                add_error(f"{prefix}.file", f"Corrupted or invalid base64 file data for '{file_name}'.")
                continue

            if len(file_bytes) == 0:
                add_error(f"{prefix}.file", f"Uploaded file '{file_name}' is empty.")
                continue
            if len(file_bytes) > MAX_FILE_SIZE:
                add_error(f"{prefix}.file", f"File '{file_name}' exceeds 10 MB limit.")
                continue
            if not validate_file_signature(ext, file_bytes):
                add_error(
                    f"{prefix}.file",
                    f"File '{file_name}' content does not match '.{ext}' format.",
                )
                continue
            file_size = len(file_bytes)
        else:
            try:
                file_size = max(0, int(item.get("size", 0)))
            except (ValueError, TypeError):
                file_size = 0

        # Duplicate check within same claim
        dup_key = (file_name.lower(), file_size)
        if dup_key in seen_files:
            add_error(f"{prefix}.name", f"Duplicate invoice file '{file_name}' in this claim.")
            continue
        seen_files.add(dup_key)

        running_total = round(running_total + amount, 2)
        validated_invoices.append(
            {
                "sort_order": idx,
                "file_name": file_name,
                "file_ext": ext,
                "file_size": file_size,
                "file_bytes": file_bytes,
                "amount": amount,
                "cumulative_sum": running_total,
                "items": _sanitize_items(item.get("items")),
            }
        )

    if not errors and running_total <= 0:
        add_error("total_amount", "Total cumulative sum must be greater than 0.")

    if errors:
        return None, errors

    return (
        {
            "hospital_id": hospital_id,
            "hospital_name": HOSPITAL_MAP[hospital_id],
            "period_from": period_from_raw,
            "period_to": period_to_raw,
            "invoice_count": len(validated_invoices),
            "total_amount": running_total,
            "invoices": validated_invoices,
        },
        [],
    )
