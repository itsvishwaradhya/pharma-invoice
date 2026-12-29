"""Deterministic invoice calculation engine using Decimal arithmetic.

Strict separation of concerns:
- AI (Gemini) ONLY extracts raw printed values from the invoice.
- Every monetary calculation (taxable, tax, line amount, invoice total,
  tax slab breakdown, running total, discrepancy check) runs here.

Formula (matches sample_invoices/generate_pharma_samples.py exactly):
    net_unit_price = list_price - disc   (or list_price * (1 - disc_pct / 100))
    taxable_raw    = qty * net_unit_price
    amount         = r2(taxable_raw * (1 + tax_pct / 100))
    taxable        = r2(taxable_raw)
    tax            = amount - taxable
"""

from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

ZERO = Decimal("0")
CENT = Decimal("0.01")
HUNDRED = Decimal("100")


def to_decimal(value: Any) -> Decimal | None:
    """Safely convert a numeric value to a finite Decimal, or None."""
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError, AttributeError):
        return None
    return d if d.is_finite() else None


def round_money(value: Decimal) -> Decimal:
    """Round a Decimal value to 2 decimal places using standard HALF_UP."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _format_num(value: Decimal) -> float:
    return float(value)


def _resolve_tax_pct(raw_item: dict[str, Any]) -> tuple[Decimal, Decimal | None, Decimal | None]:
    """Determine effective tax_pct without ever delegating arithmetic to AI."""
    tax_pct = to_decimal(raw_item.get("tax_pct"))
    cgst_pct = to_decimal(raw_item.get("cgst_pct"))
    sgst_pct = to_decimal(raw_item.get("sgst_pct"))
    if tax_pct is not None:
        return tax_pct, cgst_pct, sgst_pct
    if cgst_pct is not None or sgst_pct is not None:
        return (cgst_pct or ZERO) + (sgst_pct or ZERO), cgst_pct, sgst_pct
    return ZERO, cgst_pct, sgst_pct


def calculate_line_item(raw_item: dict[str, Any]) -> dict[str, Any]:
    """Calculate taxable value, tax, and line amount for one raw extracted item."""
    qty = to_decimal(raw_item.get("qty"))
    list_price = to_decimal(raw_item.get("list_price"))
    disc = to_decimal(raw_item.get("disc"))
    disc_pct = to_decimal(raw_item.get("disc_pct"))
    tax_pct, cgst_pct, sgst_pct = _resolve_tax_pct(raw_item)
    printed_line_amount = to_decimal(raw_item.get("printed_line_amount"))

    missing_fields: list[str] = []
    if qty is None:
        missing_fields.append("qty")
    if list_price is None:
        missing_fields.append("list_price")

    if missing_fields:
        taxable = Decimal("0.00")
        tax = Decimal("0.00")
        amount = Decimal("0.00")
        effective_disc = disc if disc is not None else ZERO
    else:
        assert qty is not None and list_price is not None
        if disc is not None and (disc != ZERO or disc_pct is None):
            effective_disc = disc
            net_unit_price = list_price - disc
            if disc_pct is None and list_price > ZERO and disc >= ZERO:
                disc_pct = round_money((disc / list_price) * HUNDRED)
        elif disc_pct is not None:
            effective_disc = round_money(list_price * (disc_pct / HUNDRED))
            net_unit_price = list_price * (Decimal("1") - disc_pct / HUNDRED)
        else:
            effective_disc = ZERO
            net_unit_price = list_price

        taxable_raw = qty * net_unit_price
        taxable = round_money(taxable_raw)
        amount = round_money(taxable_raw * (Decimal("1") + tax_pct / HUNDRED))
        tax = amount - taxable

    line_discrepancy: float | None = None
    line_matches_printed: bool | None = None
    if printed_line_amount is not None and not missing_fields:
        printed_r2 = round_money(printed_line_amount)
        diff = round_money(amount - printed_r2)
        line_discrepancy = float(diff)
        line_matches_printed = abs(diff) <= CENT

    return {
        "description": str(raw_item.get("description") or "").strip()[:200],
        "hsn": str(raw_item.get("hsn") or "").strip()[:32],
        "batch": str(raw_item.get("batch") or "").strip()[:32],
        "expiry": str(raw_item.get("expiry") or "").strip()[:32],
        "qty": _format_num(qty) if qty is not None else None,
        "list_price": _format_num(round_money(list_price)) if list_price is not None else None,
        "disc": _format_num(round_money(effective_disc)),
        "disc_pct": _format_num(disc_pct) if disc_pct is not None else None,
        "tax_pct": _format_num(tax_pct),
        "cgst_pct": _format_num(cgst_pct) if cgst_pct is not None else None,
        "sgst_pct": _format_num(sgst_pct) if sgst_pct is not None else None,
        "taxable": float(taxable),
        "tax": float(tax),
        "amount": float(amount),
        "printed_line_amount": float(round_money(printed_line_amount))
        if printed_line_amount is not None
        else None,
        "line_discrepancy": line_discrepancy,
        "line_matches_printed": line_matches_printed,
        "missing_fields": missing_fields,
    }


def calculate_tax_breakdown(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate calculated line items by tax percentage slab."""
    slabs: dict[Decimal, dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "qty": ZERO, "taxable": ZERO, "tax": ZERO, "amount": ZERO}
    )
    for item in items:
        tax_pct = to_decimal(item.get("tax_pct")) or ZERO
        bucket = slabs[tax_pct]
        bucket["count"] += 1
        bucket["qty"] += to_decimal(item.get("qty")) or ZERO
        bucket["taxable"] += to_decimal(item.get("taxable")) or ZERO
        bucket["tax"] += to_decimal(item.get("tax")) or ZERO
        bucket["amount"] += to_decimal(item.get("amount")) or ZERO

    result: list[dict[str, Any]] = []
    for tax_pct in sorted(slabs.keys()):
        b = slabs[tax_pct]
        result.append(
            {
                "tax_pct": float(tax_pct),
                "count": b["count"],
                "qty": float(b["qty"]),
                "taxable": float(round_money(b["taxable"])),
                "tax": float(round_money(b["tax"])),
                "amount": float(round_money(b["amount"])),
            }
        )
    return result


def calculate_invoice(extracted: dict[str, Any]) -> dict[str, Any]:
    """Calculate all line items, totals, tax slabs, and discrepancy for one invoice."""
    raw_items = extracted.get("items") or []
    calculated_items = [
        calculate_line_item(entry) for entry in raw_items if isinstance(entry, dict)
    ]

    total_taxable = ZERO
    total_tax = ZERO
    calculated_total = ZERO
    calculable_count = 0
    incomplete_item_count = 0

    for item in calculated_items:
        total_taxable += to_decimal(item["taxable"]) or ZERO
        total_tax += to_decimal(item["tax"]) or ZERO
        calculated_total += to_decimal(item["amount"]) or ZERO
        if item["missing_fields"]:
            incomplete_item_count += 1
        else:
            calculable_count += 1

    total_taxable = round_money(total_taxable)
    total_tax = round_money(total_tax)
    calculated_total = round_money(calculated_total)

    printed_grand_total = to_decimal(extracted.get("printed_grand_total"))
    printed_total_r2 = (
        round_money(printed_grand_total) if printed_grand_total is not None else None
    )

    # Never silently fall back to printed_total when line items exist with missing fields.
    if calculable_count > 0:
        final_amount = calculated_total
        calculation_source = "line_items"
        source = "gemini_extracted+function_calculated"
        if incomplete_item_count > 0:
            matched = (
                f"Calculated from {calculable_count} item(s); "
                f"{incomplete_item_count} item(s) missing qty/list_price"
            )
        else:
            matched = f"Calculated from {calculable_count} item(s)"
    elif incomplete_item_count > 0:
        final_amount = Decimal("0.00")
        calculation_source = "none"
        source = "incomplete_line_items"
        matched = f"{incomplete_item_count} item(s) missing qty/list_price"
    elif printed_total_r2 is not None and printed_total_r2 > ZERO:
        final_amount = printed_total_r2
        calculation_source = "printed_total"
        source = "gemini_printed_total"
        matched = f"Printed total: {printed_total_r2:.2f}"
    else:
        final_amount = Decimal("0.00")
        calculation_source = "none"
        source = "none"
        matched = None

    discrepancy: float | None = None
    matches_printed: bool | None = None
    if printed_total_r2 is not None and final_amount > ZERO:
        diff = round_money(final_amount - printed_total_r2)
        discrepancy = float(diff)
        matches_printed = abs(diff) <= CENT

    return {
        "amount": float(final_amount),
        "matched": matched,
        "source": source,
        "calculation_source": calculation_source,
        "invoice_number": extracted.get("invoice_number"),
        "invoice_date": extracted.get("invoice_date"),
        "vendor_name": extracted.get("vendor_name"),
        "printed_grand_total": float(printed_total_r2) if printed_total_r2 is not None else None,
        "calculated_subtotal": float(total_taxable),
        "calculated_tax": float(total_tax),
        "calculated_total": float(calculated_total),
        "discrepancy": discrepancy,
        "matches_printed": matches_printed,
        "incomplete_item_count": incomplete_item_count,
        "items": calculated_items,
        "tax_breakdown": calculate_tax_breakdown(calculated_items),
    }


def calculate_running_totals(amounts: list[Any]) -> tuple[list[float], float]:
    """Compute exact Decimal cumulative running totals and grand total."""
    running = ZERO
    cumulative: list[float] = []
    for raw in amounts:
        amt = round_money(to_decimal(raw) or ZERO)
        running = round_money(running + amt)
        cumulative.append(float(running))
    return cumulative, float(running)


def calculate_mrp_amount(mrp: Any, qty: Any) -> float:
    """Deterministically compute MRP * Qty using Decimal HALF_UP rounding."""
    m = to_decimal(mrp) or ZERO
    q = to_decimal(qty) or ZERO
    return float(round_money(m * q))


PTR_DIVISOR_1 = Decimal("1.14")
PTR_DIVISOR_2 = Decimal("1.18")


def calculate_item_claim_value(mrp: Any, discount_pct: Any, qty: Any) -> dict[str, float]:
    """Deterministically compute PTR, PTI, Difference, and Claim Value.

    Formula (discount_pct is a percentage, e.g. 10 for 10%):
        ptr         = mrp / 1.14 / 1.18
        pti         = ptr - (ptr * (discount_pct / 100))
        diff        = ptr - pti
        claim_value = qty * diff
    """
    m = to_decimal(mrp) or ZERO
    d_pct = to_decimal(discount_pct) or ZERO
    q = to_decimal(qty) or ZERO
    if m < ZERO:
        m = ZERO
    if d_pct < ZERO:
        d_pct = ZERO
    if q < ZERO:
        q = ZERO

    ptr = m / PTR_DIVISOR_1 / PTR_DIVISOR_2
    pti = ptr - (ptr * (d_pct / HUNDRED))
    diff = ptr - pti
    claim_value = q * diff

    return {
        "ptr": float(round_money(ptr)),
        "pti": float(round_money(pti)),
        "diff": float(round_money(diff)),
        "claim_value": float(round_money(claim_value)),
    }
