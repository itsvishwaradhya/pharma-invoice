"""Invoice field extraction via the Gemini REST API (zero external dependencies).

Strict separation of concerns:
- Gemini ONLY extracts raw values verbatim as printed on the invoice.
- Gemini MUST NOT calculate, sum, derive, or round any amounts, taxes, or totals.
- All arithmetic is performed deterministically in backend/calculator.py.
"""

import base64
import json
import time
import urllib.error
import urllib.request
from typing import Any

RETRYABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}
MAX_RETRIES = 3
RETRY_BASE_DELAY_SECONDS = 1.5
MAX_RETRY_AFTER_SECONDS = 15.0

from config import (
    GEMINI_API_BASE_URL,
    GEMINI_BINARY_MIME_TYPES,
    GEMINI_TEXT_EXTENSIONS,
    GEMINI_TIMEOUT_SECONDS,
    get_gemini_api_key,
    get_gemini_model,
)
from errors import BadRequestError, ConfigurationError, ExternalServiceError

SYSTEM_INSTRUCTION = (
    "You are a strict invoice data extraction engine. "
    "Copy only raw values explicitly printed on the invoice into the JSON schema. "
    "NEVER perform any calculations, arithmetic, addition, subtraction, multiplication, "
    "division, percentage conversion, or rounding. "
    "NEVER derive or estimate missing values (do not compute taxable value, tax amount, "
    "discounts, line totals, subtotals, or grand totals). "
    "If a field is absent, blank, illegible, or marked with a dash, return null."
)

EXTRACTION_PROMPT = (
    "Extract the invoice metadata and every line item row from this document exactly as printed. "
    "Rules:\n"
    "1. Copy numeric fields as plain numbers (without currency symbols or thousands separators).\n"
    "2. For each line item, ALWAYS include every key: description, hsn, batch, expiry, "
    "qty (from Qty / Quantity / Units / Nos / Pcs column), list_price "
    "(from List Price / Unit Price / Rate / Price / PTR column, before discount and tax), "
    "disc (flat discount amount per unit in currency, from Disc / Disc (Rs) / Discount Amt column), "
    "disc_pct (discount percentage if printed as a %, from Disc % / Discount % / Dis % / Trade Disc % column — number only without % sign), tax_pct (combined GST/tax % if printed as one column), "
    "cgst_pct and sgst_pct (only if printed as separate % columns — do NOT add them yourself), "
    "and printed_line_amount (only the printed row amount verbatim, for audit comparison). "
    "Never omit qty or list_price when printed on the row; return null ONLY if truly absent or illegible.\n"
    "3. Extract printed_grand_total verbatim ONLY if explicitly printed on the invoice; "
    "never sum line items to produce it.\n"
    "4. Do NOT include blank filler rows, subtotal rows, or total rows inside items.\n"
    "5. If the invoice has no itemized table, return items as an empty array."
)

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "invoice_number": {"type": "STRING", "nullable": True},
        "invoice_date": {"type": "STRING", "nullable": True},
        "vendor_name": {"type": "STRING", "nullable": True},
        "printed_grand_total": {"type": "NUMBER", "nullable": True},
        "items": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "description": {"type": "STRING"},
                    "hsn": {"type": "STRING", "nullable": True},
                    "batch": {"type": "STRING", "nullable": True},
                    "expiry": {"type": "STRING", "nullable": True},
                    "qty": {"type": "NUMBER", "nullable": True},
                    "list_price": {"type": "NUMBER", "nullable": True},
                    "disc": {"type": "NUMBER", "nullable": True},
                    "disc_pct": {"type": "NUMBER", "nullable": True},
                    "tax_pct": {"type": "NUMBER", "nullable": True},
                    "cgst_pct": {"type": "NUMBER", "nullable": True},
                    "sgst_pct": {"type": "NUMBER", "nullable": True},
                    "printed_line_amount": {"type": "NUMBER", "nullable": True},
                },
                "required": ["description", "qty", "list_price"],
            },
        },
    },
    "required": ["items"],
}


def _build_content_parts(ext: str, file_bytes: bytes) -> list[dict[str, Any]]:
    ext_lower = ext.lower()
    if ext_lower in GEMINI_BINARY_MIME_TYPES:
        mime_type = GEMINI_BINARY_MIME_TYPES[ext_lower]
        encoded = base64.b64encode(file_bytes).decode("ascii")
        return [
            {"inline_data": {"mime_type": mime_type, "data": encoded}},
            {"text": EXTRACTION_PROMPT},
        ]

    if ext_lower in GEMINI_TEXT_EXTENSIONS:
        text_content = file_bytes.decode("utf-8", errors="replace")
        return [
            {"text": f"{EXTRACTION_PROMPT}\n\n--- INVOICE FILE ({ext_lower}) ---\n{text_content}"},
        ]

    supported = ", ".join(sorted({*GEMINI_BINARY_MIME_TYPES.keys(), *GEMINI_TEXT_EXTENSIONS}))
    raise BadRequestError(
        f"Unsupported file type '.{ext_lower}' for Gemini extraction. Supported: {supported}."
    )


def _extract_response_text(api_response: dict[str, Any]) -> str:
    candidates = api_response.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        block_reason = (api_response.get("promptFeedback") or {}).get("blockReason")
        if block_reason:
            raise ExternalServiceError(f"Gemini blocked the invoice request ({block_reason}).")
        raise ExternalServiceError("Gemini API returned no candidates.")

    first = candidates[0] if isinstance(candidates[0], dict) else {}
    content = first.get("content") or {}
    parts = content.get("parts") or []
    texts = [p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)]
    combined = "".join(texts).strip()
    if not combined:
        finish_reason = first.get("finishReason", "UNKNOWN")
        raise ExternalServiceError(f"Gemini API returned empty content (reason: {finish_reason}).")
    return combined


def _clean_string(val: Any, max_len: int = 200) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s[:max_len] if s else None


def _clean_raw_number(val: Any) -> float | None:
    """Parse a raw extracted value without any arithmetic transformation."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.strip().replace(",", "")
        if not cleaned or cleaned in ("-", "—", "N/A", "n/a"):
            return None
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def normalize_extracted_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and keep strictly the raw extracted schema fields."""
    raw_items = raw.get("items")
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for entry in raw_items[:200]:
            if not isinstance(entry, dict):
                continue
            description = _clean_string(entry.get("description"), 200)
            if not description:
                continue
            items.append(
                {
                    "description": description,
                    "hsn": _clean_string(entry.get("hsn"), 32) or "",
                    "batch": _clean_string(entry.get("batch"), 32) or "",
                    "expiry": _clean_string(entry.get("expiry"), 32) or "",
                    "qty": _clean_raw_number(entry.get("qty")),
                    "list_price": _clean_raw_number(entry.get("list_price")),
                    "disc": _clean_raw_number(entry.get("disc")),
                    "disc_pct": _clean_raw_number(entry.get("disc_pct")),
                    "tax_pct": _clean_raw_number(entry.get("tax_pct")),
                    "cgst_pct": _clean_raw_number(entry.get("cgst_pct")),
                    "sgst_pct": _clean_raw_number(entry.get("sgst_pct")),
                    "printed_line_amount": _clean_raw_number(entry.get("printed_line_amount")),
                }
            )

    return {
        "invoice_number": _clean_string(raw.get("invoice_number"), 100),
        "invoice_date": _clean_string(raw.get("invoice_date"), 64),
        "vendor_name": _clean_string(raw.get("vendor_name"), 200),
        "printed_grand_total": _clean_raw_number(raw.get("printed_grand_total")),
        "items": items,
    }


def _parse_retry_after(headers: Any, default_delay: float) -> float:
    """Honor numeric Retry-After header within safe bounds."""
    if not headers:
        return default_delay
    raw = headers.get("Retry-After")
    if raw is None:
        return default_delay
    try:
        delay = float(str(raw).strip())
    except ValueError:
        return default_delay
    return max(0.0, min(delay, MAX_RETRY_AFTER_SECONDS))


def _post_gemini_with_retry(req: urllib.request.Request) -> str:
    """Execute Gemini request with exponential backoff on transient failures."""
    last_error: ExternalServiceError | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=GEMINI_TIMEOUT_SECONDS) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                err_json = json.loads(exc.read().decode("utf-8", errors="replace"))
                detail = (err_json.get("error") or {}).get("message", "")
            except Exception:
                detail = ""
            msg = f"Gemini API returned HTTP {exc.code}."
            if detail:
                msg = f"{msg} {detail[:240]}"
            last_error = ExternalServiceError(msg)

            if exc.code not in RETRYABLE_HTTP_STATUSES or attempt == MAX_RETRIES:
                raise last_error
            delay = _parse_retry_after(exc.headers, RETRY_BASE_DELAY_SECONDS * (2**attempt))
            time.sleep(delay)
        except urllib.error.URLError as exc:
            last_error = ExternalServiceError(f"Could not reach Gemini API: {exc.reason}")
            if attempt == MAX_RETRIES:
                raise last_error
            time.sleep(RETRY_BASE_DELAY_SECONDS * (2**attempt))
        except TimeoutError:
            last_error = ExternalServiceError(
                f"Gemini API request timed out after {GEMINI_TIMEOUT_SECONDS}s."
            )
            if attempt == MAX_RETRIES:
                raise last_error
            time.sleep(RETRY_BASE_DELAY_SECONDS * (2**attempt))

    raise last_error or ExternalServiceError("Gemini API request failed.")


def extract_invoice_with_gemini(ext: str, file_bytes: bytes) -> dict[str, Any]:
    """Send invoice bytes to Gemini API and return raw extracted fields (no calculations)."""
    api_key = get_gemini_api_key()
    if not api_key:
        raise ConfigurationError(
            "GEMINI_API_KEY is not configured. Set it in your environment or .env file."
        )

    model = get_gemini_model()
    parts = _build_content_parts(ext, file_bytes)

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
        },
    }

    url = f"{GEMINI_API_BASE_URL}/models/{model}:generateContent"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    raw_body = _post_gemini_with_retry(req)

    try:
        api_response = json.loads(raw_body)
    except json.JSONDecodeError:
        raise ExternalServiceError("Gemini API returned invalid JSON.")

    text = _extract_response_text(api_response)
    try:
        extracted_json = json.loads(text)
    except json.JSONDecodeError:
        raise ExternalServiceError("Gemini API returned malformed extraction JSON.")

    if not isinstance(extracted_json, dict):
        raise ExternalServiceError("Gemini API extraction payload must be a JSON object.")

    return normalize_extracted_payload(extracted_json)
