# Cortex InvoiceReader: Day 1 + Day 2

AI invoice extraction with review UI. FastAPI + MongoDB backend, React (Vite) frontend.

```
cortex-invoicereader/
├── docker-compose.yml        # MongoDB
├── backend/                  # FastAPI app, tests, sample invoice generator
│   ├── app/                  # routers, services (preprocess, extractor, validation, workflow, pipeline)
│   ├── samples/              # 3 demo invoices (clean / skewed / wrong total)
│   ├── scripts/make_sample_invoices.py
│   └── tests/                # pytest (in-memory Mongo, no setup needed)
└── frontend/                 # React + Vite
```

## Prerequisites
- Python 3.11+
- Node.js 18+
- MongoDB: Docker (easiest) **or** a free MongoDB Atlas cluster
- For real extraction: an Anthropic API key. **Optional**: you can run everything in mock mode without one.

---

## Step 1: Start MongoDB
```bash
docker compose up -d mongo
```
No Docker? Create a free Atlas cluster and use its connection string as `MONGO_URI` in Step 2.

## Step 2: Run the backend
```bash
cd backend
python -m venv .venv

# macOS / Linux
source .venv/bin/activate
# Windows (PowerShell)
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt

cp .env.example .env          # Windows: copy .env.example .env
```
Edit `.env`:
- `JWT_SECRET`: set a long random string
- Extraction mode, choose one:
  - **Mock** (no API key, returns fake invoice data, good for UI work): `EXTRACTOR_MODE=mock`
  - **Real** (Claude vision): `EXTRACTOR_MODE=vision` and `ANTHROPIC_API_KEY=sk-ant-...`
- `FIRST_ADMIN_EMAIL` / `FIRST_ADMIN_PASSWORD`: your login (created on first start)

Start it:
```bash
uvicorn app.main:app --reload
```
API docs: http://localhost:8000/docs

## Step 3: Run the frontend (new terminal)
```bash
cd frontend
npm install
cp .env.example .env          # Windows: copy .env.example .env  (API URL, default http://localhost:8000)
npm run dev
```
Open http://localhost:5173 and sign in with the admin from your `.env`.

---

## Demo walkthrough (5 minutes)
1. Sign in as admin. Create two more users with the API docs page (`POST /users`, click **Authorize** first using the admin email and password):
   - `{"email":"reviewer@example.com","password":"Password123","role":"reviewer"}`
   - `{"email":"uploader@example.com","password":"Password123","role":"uploader"}`
   (A Users admin page in the UI is planned for Day 3.)
2. Sign in as **uploader**, go to **Upload**, drop the 3 files from `backend/samples/`.
3. Watch them move from *Processing* to *Needs review*.
4. Sign in as **reviewer**, open an invoice:
   - Yellow fields are low confidence, red fields have validation errors.
   - `invoice_wrong_total.png` triggers **TOTAL_MISMATCH**. Fix the total, then **Save changes** and the error disappears.
   - **Approve** is blocked by remaining errors; the app offers an override. **Reject** needs a reason.
   - The **Audit trail** at the bottom lists every action, who did it and what changed.
5. Sign in as the uploader again: they see only their own invoices and have read-only access to the review page.

> In mock mode every upload returns the same sample data (with a unique invoice number per file), so the wrong-total demo only works with real extraction (`EXTRACTOR_MODE=vision`). You can also edit a total manually to see validation react.

## RBAC matrix
| Action | admin | reviewer | uploader | viewer |
|---|---|---|---|---|
| Manage users (API) | yes | | | |
| Upload invoices | yes | | yes | |
| View invoices | all | all | own only | all (read-only) |
| Edit / approve / reject / reopen / re-extract | yes | yes | | |

Enforced in the backend by `require_role(...)` (`app/deps.py`); the UI hides what a role can't do.

## Status workflow
```
uploaded -> processing -> needs_review -> approved -> (exported: Day 3)
                  |             |  \-> rejected -> reopen -> needs_review
                  v             \----> processing (re-extract)
                failed -> processing (retry) | needs_review (manual entry)
```
Invalid transitions return HTTP 409 (`app/services/workflow.py`).

## Validation rules (`app/services/validation.py`)
Errors (block approval unless overridden): missing vendor / invoice number / invoice date / total, invalid date format, due date before invoice date, line items not matching subtotal, subtotal + tax not matching total, duplicate invoice (same vendor + invoice number).
Warnings: low-confidence fields (< 70%), line qty x price != amount, missing currency / line items, future date, negative total.
Fields a reviewer edits count as 100% confidence.

## API added in Day 2
| Method | Path | Role |
|---|---|---|
| PATCH | `/invoices/{id}` | reviewer: edit fields, re-validates |
| POST | `/invoices/{id}/approve` `{force}` | reviewer: 409 with errors unless `force` |
| POST | `/invoices/{id}/reject` `{reason}` | reviewer |
| POST | `/invoices/{id}/reopen` | reviewer |
| POST | `/invoices/{id}/reprocess` | reviewer |
| GET | `/invoices/stats` | any: counts by status |
| GET | `/invoices/{id}/audit` | any (visible invoices) |

## Run the tests
```bash
cd backend
pip install -r requirements-dev.txt
pytest
```
Covers login, RBAC, upload, extraction, validation rules, workflow transitions, duplicate detection and audit logging. Uses an in-memory Mongo, so no database is needed.

## Troubleshooting
- **CORS error in browser**: make sure `CORS_ORIGINS` in `backend/.env` matches the frontend URL (default `http://localhost:5173`).
- **Invoices stuck on "Failed" with an API key error**: set `ANTHROPIC_API_KEY`, or switch to `EXTRACTOR_MODE=mock`. Restart uvicorn after editing `.env`.
- **Mongo connection refused**: check `docker ps` shows `cortex-mongo`, or fix `MONGO_URI`.
- **Re-seeding the admin**: the admin is only created if that email does not exist yet.
- **PDF scans**: PDFs are sent to the model directly; OpenCV preprocessing applies to images (JPG/PNG).

## Coming in Day 3
Export (CSV/JSON), admin Users page, error handling polish, Docker Compose for the full stack, demo data.
