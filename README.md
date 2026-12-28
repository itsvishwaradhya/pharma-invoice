# Hospital Invoice Claim

Single-file **`index.html`** frontend + zero-dependency **Python** (`http.server` + `sqlite3` + `urllib.request`) backend.

## Extraction & Calculation Architecture

- **AI Extraction Only (`backend/gemini_extractor.py`)** — Sends uploaded invoice files (PDF, PNG, JPG, JPEG, CSV, TXT) to the Gemini REST API with structured JSON output (`responseSchema`, `temperature: 0`). Gemini is strictly instructed to copy raw printed values only and **never calculate**.
- **Deterministic Calculation (`backend/calculator.py`)** — Pure Python `Decimal` (`ROUND_HALF_UP`) functions calculate every line item's `taxable`, `tax`, and `amount`, tax-slab breakdown, invoice total, discrepancy against printed totals, and claim running totals.

## Structure

```text
pharma-invoice/
├── index.html                  # Self-contained UI (unchanged)
├── backend/
│   ├── app.py                  # HTTP server & API endpoints
│   ├── calculator.py           # Deterministic Decimal calculation engine
│   ├── config.py               # Paths, constants, .env loader & Gemini config
│   ├── db.py                   # SQLite schema, migrations & query helpers
│   ├── errors.py               # Structured HTTP error classes
│   ├── gemini_extractor.py     # Gemini REST API raw field extractor
│   ├── validators.py           # Payload validation + server-side recalculation
│   └── tests/
│       └── test_pipeline.py    # Unit tests (matches sample CSV to the exact paisa)
├── .env.example
├── .gitignore
└── README.md
```

## Setup & Run

1. Set your Gemini API key (either export it or copy `.env.example` to `.env`):
   ```bash
   cp .env.example .env
   # edit .env and set GEMINI_API_KEY=...
   ```
   Or via environment variable:
   ```bash
   export GEMINI_API_KEY="your_gemini_api_key_here"
   ```

2. Run the backend (no `pip install` needed — zero external dependencies):
   ```bash
   python3 backend/app.py
   ```
   Open `http://127.0.0.1:8000` in your browser.

3. Run unit tests:
   ```bash
   python3 -m unittest discover -s backend/tests -v
   ```

## API Endpoints

- `GET /api/health` — Server status and whether `GEMINI_API_KEY` is configured
- `GET /api/hospitals` — Supported hospital list
- `POST /api/parse-amount` — Extracts raw invoice fields via Gemini, then calculates totals via `calculator.py`
- `POST /api/calculate` — Pure deterministic calculation endpoint (no AI call)
- `GET /api/claims`, `POST /api/claims`, `GET /api/claims/{id}`, `DELETE /api/claims/{id}`, `GET /api/claims/{id}/export`
