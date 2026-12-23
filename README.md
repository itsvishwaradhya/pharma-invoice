# Hospital Invoice Claim

Simple single-file **`index.html`** frontend + zero-dependency **Python** (`http.server` + `sqlite3`) backend.

## Structure

```text
hospital-invoice/
├── index.html          # Complete self-contained UI (HTML + CSS + JS)
├── backend/
│   ├── app.py          # HTTP server & API endpoints
│   ├── config.py       # Paths, constants & hospital list
│   └── db.py           # SQLite schema & query helpers
├── .gitignore
└── README.md
```

## Run

- **With Python backend (recommended, saves claims to SQLite):**
  ```powershell
  python backend/app.py
  ```
  Open `http://127.0.0.1:8000` in your browser.

- **Standalone (no server):**
  Just double-click `index.html` to open it directly in your browser.
