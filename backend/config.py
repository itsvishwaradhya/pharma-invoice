"""Configuration constants for the Hospital Invoice Claim backend."""

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"
DB_PATH = BACKEND_DIR / "claims.db"
UPLOADS_DIR = BACKEND_DIR / "uploads"
ENV_PATH = PROJECT_ROOT / ".env"


def _load_dotenv(path: Path) -> None:
    """Minimal stdlib .env loader; existing environment variables take precedence."""
    if not path.is_file():
        return
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            if key:
                os.environ.setdefault(key, value)
    except OSError:
        return


_load_dotenv(ENV_PATH)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_INVOICES_PER_CLAIM = 50
MAX_INVOICE_AMOUNT = 10_000_000.0
MAX_PERIOD_DAYS = 366
MAX_FILENAME_LENGTH = 150
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "csv", "txt"}

GEMINI_API_BASE_URL = os.environ.get(
    "GEMINI_API_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
).rstrip("/")
GEMINI_DEFAULT_MODEL = "gemini-3.5-flash-lite"
GEMINI_TIMEOUT_SECONDS = int(os.environ.get("GEMINI_TIMEOUT_SECONDS", "60"))

GEMINI_BINARY_MIME_TYPES: dict[str, str] = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}
GEMINI_TEXT_EXTENSIONS = {"csv", "txt"}


def get_gemini_api_key() -> str:
    return os.environ.get("GEMINI_API_KEY", "").strip()


def get_gemini_model() -> str:
    return os.environ.get("GEMINI_MODEL", GEMINI_DEFAULT_MODEL).strip() or GEMINI_DEFAULT_MODEL


MSSQL_TIMEOUT_SECONDS = int(os.environ.get("MSSQL_TIMEOUT_SECONDS", "15"))


def get_mssql_connection() -> str:
    return os.environ.get("MSSQL_CONNECTION", "").strip()


HOSPITALS = [
    {"id": "apollo", "name": "Apollo Hospitals"},
    {"id": "fortis", "name": "Fortis Healthcare"},
    {"id": "manipal", "name": "Manipal Hospitals"},
    {"id": "max", "name": "Max Super Speciality Hospital"},
    {"id": "narayana", "name": "Narayana Health"},
    {"id": "aster", "name": "Aster CMI Hospital"},
]
HOSPITAL_MAP = {h["id"]: h["name"] for h in HOSPITALS}
