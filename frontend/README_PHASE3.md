# Phase 3 additions

## Export (reviewer / admin)

On the **Invoices** page: tick approved rows (or tick none to export all approved), choose **CSV**, **QuickBooks CSV** or **JSON**, click Export.

- "Mark as exported" moves invoices `approved -> exported` (locked from further edits) and writes an audit entry per invoice.
- QuickBooks-style CSV: one row per line item plus a Tax row, US dates. Set `EXPORT_DEFAULT_ACCOUNT` in `backend/.env` to change the default account name (default `Uncategorized Expense`).
- CSV cells starting with `= + - @` are escaped to prevent spreadsheet formula injection.
- API: `POST /export` `{format, invoice_ids?, mark_exported}`.

## Users page (admin)

`/users`: create users, change role, disable/enable, reset password. You cannot demote or disable yourself.

## Error handling

Network/server errors show readable messages, a React error boundary catches UI crashes, and the API returns JSON for unhandled errors.

## Demo data

`cd backend && python scripts/seed_demo.py` creates reviewer / uploader / viewer demo users (`Password123`) using your existing `.env`. Sample invoices are in `backend/samples/`.

## Docker (full stack)

```bash
docker compose up -d --build     # frontend :8080, api :8000, uses backend/.env (Atlas + Groq)
```

Local run without Docker is unchanged (uvicorn + `npm run dev`).
