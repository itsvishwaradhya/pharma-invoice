"""Configuration constants for the Hospital Invoice Claim backend."""

from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
INDEX_HTML_PATH = PROJECT_ROOT / "index.html"
DB_PATH = BACKEND_DIR / "claims.db"
UPLOADS_DIR = BACKEND_DIR / "uploads"

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_INVOICES_PER_CLAIM = 50
MAX_INVOICE_AMOUNT = 10_000_000.0
MAX_PERIOD_DAYS = 366
MAX_FILENAME_LENGTH = 150
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "csv", "xlsx", "xls", "txt", "inv"}

HOSPITALS = [
    {"id": "apollo", "name": "Apollo Hospitals"},
    {"id": "fortis", "name": "Fortis Healthcare"},
    {"id": "manipal", "name": "Manipal Hospitals"},
    {"id": "max", "name": "Max Super Speciality Hospital"},
    {"id": "narayana", "name": "Narayana Health"},
    {"id": "aster", "name": "Aster CMI Hospital"},
]
HOSPITAL_MAP = {h["id"]: h["name"] for h in HOSPITALS}
