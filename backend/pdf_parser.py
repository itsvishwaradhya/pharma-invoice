"""PDF & text invoice amount extractor powered by pypdf, with a Tesseract
OCR fallback for scanned/image-only PDFs (requires the `tesseract` binary
on PATH; silently skipped when it is not installed)."""

import io
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

OCR_TIMEOUT_SECONDS = 60
OCR_MAX_IMAGES = 20
_OCR_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp"}

# Match labeled total amounts in priority order (most specific first)
AMOUNT_PATTERNS = [
    r"(?:grand\s*total|total\s*amount|net\s*amount|amount\s*payable|total\s*payable|amount\s*due|balance\s*due|invoice\s*total)\s*[:\-]?\s*(?:rs\.?|inr|usd|eur|gbp|[$₹€£])?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
    r"\btotal\s*[:\-]?\s*(?:rs\.?|inr|usd|eur|gbp|[$₹€£])?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
]


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """Extract text from all pages of a PDF using pypdf."""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except PdfReadError:
        return ""

    pages_text: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages_text.append(text)
    return "\n".join(pages_text)


def _ocr_image_text(image_bytes: bytes, suffix: str) -> str:
    """Run Tesseract OCR on one image; return '' on any failure."""
    try:
        with tempfile.TemporaryDirectory() as tmp:
            img_path = Path(tmp) / f"page{suffix}"
            img_path.write_bytes(image_bytes)
            proc = subprocess.run(
                ["tesseract", str(img_path), "stdout", "--psm", "6", "-l", "eng"],
                capture_output=True, timeout=OCR_TIMEOUT_SECONDS, check=False,
            )
        return proc.stdout.decode("utf-8", errors="ignore") if proc.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _ocr_pdf_text(pdf_bytes: bytes) -> str:
    """OCR the embedded images of a PDF (e.g. scanned pages); '' if unavailable."""
    if shutil.which("tesseract") is None:
        return ""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except PdfReadError:
        return ""
    texts: list[str] = []
    done = 0
    for page in reader.pages:
        for img in page.images:
            if done >= OCR_MAX_IMAGES:
                return "\n".join(texts)
            suffix = Path(img.name).suffix.lower()
            if suffix not in _OCR_IMAGE_SUFFIXES:
                continue
            done += 1
            text = _ocr_image_text(img.data, suffix)
            if text.strip():
                texts.append(text)
    return "\n".join(texts)


_NUM_RE = re.compile(r"[\d,]+\.?\d*")


def _num(value: str) -> float:
    """Parse a number string, removing commas and rounding to 2 decimal places."""
    return round(float(value.replace(",", "")), 2)


def _parse_item_line(line: str) -> dict | None:
    """Parse a single invoice line item using known field positions.

    Expected format (after splitting on whitespace):
    parts[0] = line number
    parts[1:-5] = description + identifiers (HSN, batch, expiry)
    parts[-5] = quantity (qty)
    parts[-4] = list price (lst)
    parts[-3] = discount (disc)
    parts[-2] = tax percentage (tax_pct)
    parts[-1] = amount
    """
    parts = line.split()
    if len(parts) < 7:
        return None
    # description is everything between line number and the last 5 numeric fields
    desc_ident = " ".join(parts[1:-5])
    # validate the last 5 fields are numeric
    try:
        qty = _num(parts[-5])
        lst = _num(parts[-4])
        disc = _num(parts[-3])
        tax_pct = _num(parts[-2])
        amount = _num(parts[-1])
    except (ValueError, IndexError):
        return None
    # HSN is the first token after description (it's a 4-8 digit number)
    # Find HSN: it's a standalone 4-8 digit number in the description/identifiers part
    hsn = None
    batch = None
    expiry = None
    # The identifiers part (parts[1:-5]) ends with qty/lst/disc/tax_pct/amount
    # The identifiers are: HSN (digits), batch (alphanumeric), expiry (MM/DD or dash)
    # We locate HSN as the last standalone digit-group before the numeric fields
    ident_part = " ".join(parts[1:-5])
    # HSN is a 4-8 digit number; find it before the expiry
    import re as re_mod
    m = re_mod.search(r'\b(\d{4,8})\b', ident_part)
    if m:
        hsn = m.group(1)
    # Batch is alphanumeric before HSN
    if hsn:
        before_hsn = ident_part[:m.start()].strip() if m.start() > 0 else ''
        b_parts = before_hsn.split()
        if b_parts:
            batch = b_parts[-1]
        # Expiry is before batch; look for MM/DD or dash pattern
        exp_m = re_mod.search(r'(\d{2}/[^\s]+|—)', before_hsn)
        if exp_m:
            expiry = exp_m.group(1)
    # Calculate taxable and tax
    taxable = round(qty * (lst - disc), 2)
    tax = round(amount - taxable, 2)
    return {
        "description": desc_ident.strip(),
        "hsn": hsn or parts[-6] if len(parts) > 6 else "",
        "batch": batch or "",
        "expiry": expiry or "",
        "qty": qty,
        "list_price": lst,
        "disc": disc,
        "tax_pct": tax_pct,
        "taxable": taxable,
        "tax": tax,
        "amount": amount,
    }


def extract_items_from_text(text: str) -> list[dict]:
    """Extract structured line items from invoice text (best-effort)."""
    items: list[dict] = []
    for line in text.splitlines():
        parsed = _parse_item_line(line)
        if parsed:
            items.append(parsed)
    return items


def extract_amount_from_text(text: str) -> tuple[float, str | None]:
    """Find the most likely invoice total amount inside extracted text."""
    for pattern in AMOUNT_PATTERNS:
        matches = list(re.finditer(pattern, text, re.IGNORECASE))
        if matches:
            last = matches[-1]
            num_str = last.group(1).replace(",", "")
            try:
                value = round(float(num_str), 2)
                if value > 0:
                    return value, last.group(0).strip()
            except ValueError:
                continue
    return 0.0, None


def extract_invoice_data(ext: str, file_bytes: bytes) -> tuple[float, str | None, str, list[dict]]:
    """Extract (amount, matched_text, source, line_items) from file content.

    Source is 'pdf_content', 'ocr_content', 'text_content', or 'none'.
    Line items are best-effort and may be empty when lines don't match the
    structured invoice layout.
    """
    if ext == "pdf":
        text = extract_text_from_pdf(file_bytes)
        amount, matched = extract_amount_from_text(text)
        items = extract_items_from_text(text)
        source = "pdf_content" if matched else "none"
        if not matched or not items:
            # No usable text layer (e.g. scanned PDF): fall back to OCR.
            ocr_text = _ocr_pdf_text(file_bytes)
            if not matched:
                amount, matched = extract_amount_from_text(ocr_text)
                if matched:
                    source = "ocr_content"
            if not items:
                items = extract_items_from_text(ocr_text)
        return amount, matched, source, items

    if ext in ("txt", "csv"):
        text = file_bytes.decode("utf-8", errors="ignore")
        amount, matched = extract_amount_from_text(text)
        return amount, matched, "text_content" if matched else "none", extract_items_from_text(text)

    return 0.0, None, "none", []


def extract_invoice_amount(ext: str, file_bytes: bytes) -> tuple[float, str | None, str]:
    """Extract amount strictly from file content (never from filename)."""
    amount, matched, source, _items = extract_invoice_data(ext, file_bytes)
    return amount, matched, source
