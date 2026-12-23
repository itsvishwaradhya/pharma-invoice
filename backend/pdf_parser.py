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


# One invoice line item per text line, e.g.:
# "1 Paracetamol 500mg 3004 B1234 12/26 2 20.00 0 5.00 42.00"
ITEM_LINE_RE = re.compile(
    r"^\s*\d{1,3}\s+(.+?)\s+(\d{4,8})\s+(\S+)\s+(\d{2}/\d{2}|[—–\-])\s+"
    r"(\d+(?:\.\d+)?)\s+([\d,]+\.\d{2})\s+([\d,]+(?:\.\d{2})?)\s+(\d+(?:\.\d+)?)\s+([\d,]+\.\d{2})\s*$"
)


def _num(value: str) -> float:
    return round(float(value.replace(",", "")), 2)


def extract_items_from_text(text: str) -> list[dict]:
    """Extract structured line items from invoice text (best-effort)."""
    items: list[dict] = []
    for line in text.splitlines():
        m = ITEM_LINE_RE.match(line)
        if not m:
            continue
        desc, hsn, batch, expiry, qty, lst, disc, tax_pct, amount = m.groups()
        taxable = round(_num(qty) * (_num(lst) - _num(disc)), 2)
        items.append({
            "description": desc.strip(),
            "hsn": hsn,
            "batch": batch,
            "expiry": expiry,
            "qty": _num(qty),
            "list_price": _num(lst),
            "disc": _num(disc),
            "tax_pct": _num(tax_pct),
            "taxable": taxable,
            "tax": round(_num(amount) - taxable, 2),
            "amount": _num(amount),
        })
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
