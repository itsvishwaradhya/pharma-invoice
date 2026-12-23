"""PDF & text invoice amount extractor powered by pypdf."""

import io
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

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


def extract_invoice_amount(ext: str, file_bytes: bytes) -> tuple[float, str | None, str]:
    """Extract amount strictly from file content (never from filename).

    Returns (amount, matched_text, source) where source is 'pdf_content',
    'text_content', or 'none'.
    """
    if ext == "pdf":
        text = extract_text_from_pdf(file_bytes)
        amount, matched = extract_amount_from_text(text)
        return amount, matched, "pdf_content" if matched else "none"

    if ext in ("txt", "csv"):
        text = file_bytes.decode("utf-8", errors="ignore")
        amount, matched = extract_amount_from_text(text)
        return amount, matched, "text_content" if matched else "none"

    return 0.0, None, "none"
