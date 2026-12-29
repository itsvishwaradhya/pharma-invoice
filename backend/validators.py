"""Validation helpers for claims and uploaded invoice files."""

import base64
import math
import re
from datetime import date, datetime
from pathlib import Path

from decimal import Decimal

from calculator import calculate_invoice, calculate_item_claim_value, round_money, to_decimal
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


def _sanitize_raw_items(raw) -> list[dict]:
    """Keep only raw item fields (no client-computed totals are trusted)."""
    if not isinstance(raw, list):
        return []
    items: list[dict] = []
    for entry in raw[:200]:
        if not isinstance(entry, dict):
            continue
        desc = str(entry.get("description", "")).strip()[:200]
        if not desc:
            continue
        items.append(
            {
                "description": desc,
                "hsn": str(entry.get("hsn", "")).strip()[:32],
                "batch": str(entry.get("batch", "")).strip()[:32],
                "expiry": str(entry.get("expiry", "")).strip()[:32],
                "qty": entry.get("qty"),
                "list_price": entry.get("list_price"),
                "disc": entry.get("disc"),
                "disc_pct": entry.get("disc_pct"),
                "tax_pct": entry.get("tax_pct"),
                "cgst_pct": entry.get("cgst_pct"),
                "sgst_pct": entry.get("sgst_pct"),
                "printed_line_amount": entry.get("printed_line_amount"),
            }
        )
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
    running_total = Decimal("0.00")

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

        # Recompute line items and invoice total deterministically server-side.
        raw_items = _sanitize_raw_items(item.get("items"))
        printed_total_dec = to_decimal(item.get("printed_grand_total"))
        printed_total = float(round_money(printed_total_dec)) if printed_total_dec is not None else None
        invoice_number = str(item.get("invoice_number") or "").strip()[:100] or None
        invoice_date = str(item.get("invoice_date") or "").strip()[:64] or None
        vendor_name = str(item.get("vendor_name") or "").strip()[:200] or None

        if raw_items:
            calc = calculate_invoice(
                {
                    "invoice_number": invoice_number,
                    "invoice_date": invoice_date,
                    "vendor_name": vendor_name,
                    "printed_grand_total": printed_total,
                    "items": raw_items,
                }
            )
            calc_items = calc["items"]
            if calc["calculation_source"] == "line_items" and calc["amount"] > 0:
                amount_dec = round_money(Decimal(str(calc["amount"])))
                calculation_source = "line_items"
                discrepancy = calc["discrepancy"]
            elif calc.get("incomplete_item_count", 0) > 0:
                add_error(
                    f"{prefix}.items",
                    f"'{file_name}' has {calc['incomplete_item_count']} item(s) missing qty or list price. Please retry extraction.",
                )
                continue
            else:
                # Items existed without calculable values; fall back to validated amount.
                try:
                    raw_amt = float(item.get("amount", 0))
                except (ValueError, TypeError):
                    add_error(f"{prefix}.amount", f"Amount for '{file_name}' must be a valid number.")
                    continue
                if not math.isfinite(raw_amt):
                    add_error(f"{prefix}.amount", f"Amount for '{file_name}' must be finite.")
                    continue
                amount_dec = round_money(Decimal(str(raw_amt)))
                calculation_source = str(item.get("calculation_source") or "printed_total")[:32]
                discrepancy = (
                    float(round_money(amount_dec - Decimal(str(printed_total))))
                    if printed_total is not None
                    else None
                )
        else:
            calc_items = []
            try:
                raw_amt = float(item.get("amount", 0))
            except (ValueError, TypeError):
                add_error(f"{prefix}.amount", f"Amount for '{file_name}' must be a valid number.")
                continue
            if not math.isfinite(raw_amt):
                add_error(f"{prefix}.amount", f"Amount for '{file_name}' must be finite.")
                continue
            amount_dec = round_money(Decimal(str(raw_amt)))
            req_calc_source = str(item.get("calculation_source") or "").strip()
            calculation_source = req_calc_source if req_calc_source in ("printed_total", "manual") else "manual"
            discrepancy = (
                float(round_money(amount_dec - Decimal(str(printed_total))))
                if printed_total is not None
                else None
            )

        amount = float(amount_dec)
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

        running_total = round_money(running_total + amount_dec)
        validated_invoices.append(
            {
                "sort_order": idx,
                "file_name": file_name,
                "file_ext": ext,
                "file_size": file_size,
                "file_bytes": file_bytes,
                "amount": amount,
                "cumulative_sum": float(running_total),
                "items": calc_items,
                "calculation_source": calculation_source,
                "printed_grand_total": printed_total,
                "discrepancy": discrepancy,
                "invoice_number": invoice_number,
                "invoice_date": invoice_date,
                "vendor_name": vendor_name,
            }
        )

    if not errors and running_total <= Decimal("0.00"):
        add_error("total_amount", "Total cumulative sum must be greater than 0.")

    # When item_claim_adjustments is sent, compute Total Claim Amount from Claim Value.
    total_amount_dec = running_total
    raw_adjustments = body.get("item_claim_adjustments")
    if not errors and isinstance(raw_adjustments, list) and raw_adjustments:
        qty_by_desc: dict[str, Decimal] = {}
        default_mrp_by_desc: dict[str, Decimal] = {}
        default_disc_by_desc: dict[str, Decimal] = {}
        for inv in validated_invoices:
            for it in inv.get("items") or []:
                desc = str(it.get("description") or "").strip()
                if not desc:
                    continue
                qty_by_desc[desc] = qty_by_desc.get(desc, Decimal("0")) + (
                    to_decimal(it.get("qty")) or Decimal("0")
                )
                lp = to_decimal(it.get("list_price")) or Decimal("0")
                if desc not in default_mrp_by_desc and lp > Decimal("0"):
                    default_mrp_by_desc[desc] = lp
                dp = to_decimal(it.get("disc_pct"))
                if desc not in default_disc_by_desc and dp is not None and dp > Decimal("0"):
                    default_disc_by_desc[desc] = dp

        if qty_by_desc:
            adj_map: dict[str, tuple[Decimal, Decimal]] = {}
            for a_idx, adj in enumerate(raw_adjustments):
                if not isinstance(adj, dict):
                    continue
                desc = str(adj.get("description") or "").strip()
                if not desc or desc not in qty_by_desc:
                    continue
                mrp_dec = to_decimal(adj.get("mrp"))
                disc_dec = to_decimal(adj.get("discount"))
                if mrp_dec is None or mrp_dec < Decimal("0"):
                    add_error(f"item_claim_adjustments[{a_idx}].mrp", f"Invalid MRP for '{desc}'.")
                    continue
                if disc_dec is None or disc_dec < Decimal("0") or disc_dec > Decimal("100"):
                    add_error(
                        f"item_claim_adjustments[{a_idx}].discount",
                        f"Discount % for '{desc}' must be between 0 and 100.",
                    )
                    continue
                adj_map[desc] = (mrp_dec, disc_dec)

            if not errors:
                claim_sum = Decimal("0.00")
                for desc, qty_dec in qty_by_desc.items():
                    mrp_val, disc_val = adj_map.get(
                        desc,
                        (
                            default_mrp_by_desc.get(desc, Decimal("0")),
                            default_disc_by_desc.get(desc, Decimal("0")),
                        ),
                    )
                    calc_cv = calculate_item_claim_value(mrp_val, disc_val, qty_dec)
                    claim_sum = round_money(claim_sum + Decimal(str(calc_cv["claim_value"])))
                total_amount_dec = claim_sum

    if errors:
        return None, errors

    return (
        {
            "hospital_id": hospital_id,
            "hospital_name": HOSPITAL_MAP[hospital_id],
            "period_from": period_from_raw,
            "period_to": period_to_raw,
            "invoice_count": len(validated_invoices),
            "total_amount": float(total_amount_dec),
            "invoices": validated_invoices,
        },
        [],
    )
