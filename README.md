# AGU-FoodWise AI — Sümer Campus Canteen Waste Prevention & Menu Assistant
SGN210 AI Literacy term project · Abdullah Gül University

> **DEMO ONLY.** Attendance counts are transparent *synthetic* data (Zero-PII). Forecasts demonstrate an ML pipeline; they are never a real campus forecast or an automatic food order.

## Architecture
| Layer | Implementation |
|---|---|
| Server | FastAPI + Uvicorn (`main.py`): validation, rate limiting, HITL state, guardrails all server-side |
| DB | SQLite `agu_foodwise.db`, created by `seed_db.py` on first start (23 official Dec-2026 SKS business days). Menu queries are parameterized `SELECT`s on a **read-only** connection; no write/delete routes exist for `canteen_records` |
| RAG assistant | `rag.py`: deterministic guardrails first, then SQL-grounded answers. Optional `OPENAI_API_KEY` / `GEMINI_API_KEY` only *rephrases* already-grounded facts (output with unseen numbers is discarded). No key → deterministic responder, always works |
| Forecasting | `forecasting.py`: chronological split (train Dec 1–24 = 18 days / 78.3 %, test Dec 25–31 = 5 days / 21.7 %), `est_plate_waste_pct` excluded (leakage), seeded Orange benchmark outputs, live Orange CSV bridge (1-row and 3-row headers) |
| HITL | Dual approval (Head Chef **and** Canteen Manager), Kill-Switch with safety-check confirmation, Zero-PII decision log + CSV export |
| UI | `static/index.html` (vanilla JS + Chart.js), talks only to `/api/*` |

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate   # Python 3.11+
pip install -r requirements.txt
cp .env.example .env                                # keys optional
uvicorn main:app --reload                           # http://127.0.0.1:8000
pytest -q                                           # 41 tests
```
Deploy: push to GitHub → Render → *New Blueprint* (uses `render.yaml`).

## API
`GET /api/records` · `GET /api/forecast?date=&model=` · `POST /api/upload-orange-csv` · `POST /api/hitl/decision` · `POST /api/hitl/kill-switch` · `GET /api/hitl/log.csv` · `POST /api/chat` · `GET /api/tests` · `GET /api/security-demo` · `GET /api/guardrail-log`

## Data ground truth
Official SKS publishes dish names and kcal only. **Allergen and ingredient lists are not published**; the assistant never infers them and refers students to canteen staff.

## Security boundaries
- Pydantic strict models (`extra=forbid`): portions 1–100000, valid ISO dates → HTTP 422
- 20 requests/min per IP per endpoint on `/api/chat` and `/api/forecast` → HTTP 429
- Parameterized SQL only; read-only DB connection; CSV export neutralizes formula injection
- Prompt-injection and PII detection run before any LLM call; guardrail log stores event names, never message text
- Security headers (CSP, nosniff, frame deny); no secrets in code (`.env` is git-ignored)

## KVKK Zero-PII
No accounts, emails, student IDs, phone numbers or health records are collected or stored. The chat rejects them with a KVKK notice and the decision log rejects reasons containing an email or 10-digit ID. No real turnstile data is used.

## QA tests T-01…T-15
Defined in `main.py` (`QA_TESTS`), run live from the **QA & Security Audit** tab or `GET /api/tests`, and covered by pytest.
