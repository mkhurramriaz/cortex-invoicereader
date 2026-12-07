"""Validation rules. Each issue: {field, code, severity: 'error'|'warning', message}."""
import re
from datetime import date, datetime, timedelta

from bson import ObjectId

from ..database import get_db

REQUIRED = {
    "vendor_name": "Vendor name",
    "invoice_number": "Invoice number",
    "invoice_date": "Invoice date",
    "total": "Total",
}
LOW_CONFIDENCE = 0.7


def _issue(field: str, code: str, severity: str, message: str) -> dict:
    return {"field": field, "code": code, "severity": severity, "message": message}


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _tol(n_items: int = 1) -> float:
    return max(0.02, 0.01 * n_items)


async def validate_invoice(fields: dict, confidences: dict | None, invoice_id: str | None = None) -> list[dict]:
    issues: list[dict] = []
    confidences = confidences or {}

    # 1. required fields
    for key, label in REQUIRED.items():
        if fields.get(key) in (None, ""):
            issues.append(_issue(key, "MISSING_REQUIRED", "error", f"{label} is required"))

    # 2. dates
    inv_date = _parse_date(fields.get("invoice_date"))
    due_date = _parse_date(fields.get("due_date"))
    if fields.get("invoice_date") and not inv_date:
        issues.append(_issue("invoice_date", "INVALID_DATE", "error", "Invoice date must be YYYY-MM-DD"))
    if fields.get("due_date") and not due_date:
        issues.append(_issue("due_date", "INVALID_DATE", "error", "Due date must be YYYY-MM-DD"))
    if inv_date and inv_date > date.today() + timedelta(days=1):
        issues.append(_issue("invoice_date", "DATE_IN_FUTURE", "warning", "Invoice date is in the future"))
    if inv_date and due_date and due_date < inv_date:
        issues.append(_issue("due_date", "DUE_BEFORE_INVOICE", "error", "Due date is before the invoice date"))

    # 3. currency
    cur = fields.get("currency")
    if not cur:
        issues.append(_issue("currency", "MISSING_CURRENCY", "warning", "Currency not detected"))
    elif not re.fullmatch(r"[A-Z]{3}", cur):
        issues.append(_issue("currency", "INVALID_CURRENCY", "warning", "Currency should be a 3-letter ISO code"))

    # 4. amounts
    items = fields.get("line_items") or []
    subtotal, tax, total = fields.get("subtotal"), fields.get("tax_total"), fields.get("total")

    if total is not None and total < 0:
        issues.append(_issue("total", "NEGATIVE_TOTAL", "warning", "Total is negative (credit note?)"))

    if not items:
        issues.append(_issue("line_items", "NO_LINE_ITEMS", "warning", "No line items found"))
    else:
        for i, it in enumerate(items):
            q, p, a = it.get("quantity"), it.get("unit_price"), it.get("amount")
            if q is not None and p is not None and a is not None and abs(q * p - a) > _tol():
                issues.append(
                    _issue(f"line_items[{i}]", "LINE_ITEM_MATH", "warning",
                           f"Line {i + 1}: {q:g} x {p:g} = {q * p:.2f}, but amount is {a:.2f}")
                )
        amounts = [it["amount"] for it in items if it.get("amount") is not None]
        if subtotal is not None and amounts and len(amounts) == len(items):
            s = sum(amounts)
            if abs(s - subtotal) > _tol(len(items)):
                issues.append(
                    _issue("subtotal", "ITEMS_SUBTOTAL_MISMATCH", "error",
                           f"Line items sum to {s:.2f} but subtotal is {subtotal:.2f}")
                )

    if subtotal is not None and total is not None:
        expected = subtotal + (tax or 0)
        if abs(expected - total) > _tol():
            issues.append(
                _issue("total", "TOTAL_MISMATCH", "error",
                       f"Subtotal {subtotal:.2f} + tax {(tax or 0):.2f} = {expected:.2f}, but total is {total:.2f}")
            )

    # 5. low confidence
    for key, conf in confidences.items():
        if key in fields and fields[key] not in (None, "", []) and conf < LOW_CONFIDENCE:
            issues.append(_issue(key, "LOW_CONFIDENCE", "warning", f"Low extraction confidence ({conf:.0%}), please verify"))

    # 6. duplicate detection (same vendor + invoice number)
    vendor, number = fields.get("vendor_name"), fields.get("invoice_number")
    if vendor and number:
        q = {
            "extracted_data.vendor_name": {"$regex": f"^{re.escape(vendor)}$", "$options": "i"},
            "extracted_data.invoice_number": {"$regex": f"^{re.escape(number)}$", "$options": "i"},
            "status": {"$nin": ["rejected", "failed"]},
        }
        if invoice_id:
            q["_id"] = {"$ne": ObjectId(invoice_id)}
        dup = await get_db().invoices.find_one(q, {"_id": 1})
        if dup:
            issues.append(
                _issue("invoice_number", "DUPLICATE_INVOICE", "error",
                       f"Possible duplicate: another invoice from this vendor has number {number} (id {dup['_id']})")
            )

    return issues
