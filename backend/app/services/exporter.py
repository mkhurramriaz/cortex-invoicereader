"""Export builders: generic CSV, QuickBooks-style bill CSV, JSON."""
import csv
import io
import json
import os
from datetime import datetime

CSV_COLUMNS = [
    "invoice_id", "status", "vendor_name", "vendor_tax_id", "invoice_number", "po_number", "invoice_date",
    "due_date", "currency", "subtotal", "tax_total", "total", "payment_terms", "line_item_count",
    "reviewed_by", "reviewed_at", "source_file",
]
QB_COLUMNS = [
    "*BillNo", "*Vendor", "*BillDate", "*DueDate", "Terms", "Location", "Memo",
    "*Account", "LineDescription", "*LineAmount", "LineTaxCode", "LineTaxAmount",
]


def _safe(v):
    """Neutralise CSV/Excel formula injection for text cells."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return "" if v is None else v


def _us_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").strftime("%m/%d/%Y")
    except (TypeError, ValueError):
        return s or ""


def _write(columns, rows) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(columns)
    w.writerows(rows)
    return buf.getvalue()


def build_csv(invoices: list[dict]) -> str:
    rows = []
    for inv in invoices:
        d = inv.get("extracted_data") or {}
        rows.append([
            _safe(v) for v in (
                str(inv["_id"]), inv["status"], d.get("vendor_name"), d.get("vendor_tax_id"), d.get("invoice_number"),
                d.get("po_number"), d.get("invoice_date"), d.get("due_date"), d.get("currency"), d.get("subtotal"),
                d.get("tax_total"), d.get("total"), d.get("payment_terms"), len(d.get("line_items") or []),
                inv.get("reviewed_by_email"), inv["reviewed_at"].isoformat() if inv.get("reviewed_at") else "",
                inv.get("original_filename"),
            )
        ])
    return _write(CSV_COLUMNS, rows)


def build_quickbooks(invoices: list[dict]) -> str:
    """One row per line item (+ a Tax row), QuickBooks Online bill-import style."""
    account = os.environ.get("EXPORT_DEFAULT_ACCOUNT", "Uncategorized Expense")
    rows = []
    for inv in invoices:
        d = inv.get("extracted_data") or {}
        head = [d.get("invoice_number"), d.get("vendor_name"), _us_date(d.get("invoice_date")),
                _us_date(d.get("due_date")), d.get("payment_terms"), "", f"Cortex export {inv['original_filename']}"]
        lines = [(it.get("description") or "Item", it.get("amount")) for it in (d.get("line_items") or [])]
        if not lines:
            lines = [("Invoice total", d.get("total"))]
        elif d.get("tax_total"):
            lines.append(("Tax", d["tax_total"]))
        for desc, amount in lines:
            rows.append([_safe(v) for v in head] + [account, _safe(desc), "" if amount is None else amount, "", ""])
    return _write(QB_COLUMNS, rows)


def build_json(invoices: list[dict]) -> str:
    out = []
    for inv in invoices:
        out.append({
            "id": str(inv["_id"]),
            "status": inv["status"],
            "source_file": inv.get("original_filename"),
            "data": inv.get("extracted_data"),
            "warnings": [v for v in inv.get("validation_errors", []) if v["severity"] == "warning"],
            "reviewed_by": inv.get("reviewed_by_email"),
            "reviewed_at": inv.get("reviewed_at"),
            "uploaded_by": inv.get("uploaded_by_email"),
        })
    return json.dumps(out, indent=2, default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o))


# format -> (builder, media type, extension)
EXPORTERS = {
    "csv": (build_csv, "text/csv", "csv"),
    "quickbooks": (build_quickbooks, "text/csv", "csv"),
    "json": (build_json, "application/json", "json"),
}
