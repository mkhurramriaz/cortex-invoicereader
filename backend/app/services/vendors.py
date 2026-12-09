import re

from pymongo.errors import DuplicateKeyError

from ..database import get_db
from ..utils import oid, utcnow


def normalize_vendor_name(name: str | None) -> str:
    if not name:
        return ""
    cleaned = re.sub(r"\s+", " ", name.strip()).strip(" .,;")
    return cleaned.lower()


async def sync_vendor_from_invoice(fields: dict | None, invoice_id: str | None = None) -> str | None:
    """Find or create a vendor record from extracted invoice fields without overwriting existing vendor edits."""
    if not fields:
        return None
    raw_name = (fields.get("vendor_name") or "").strip()
    norm = normalize_vendor_name(raw_name)
    if not norm:
        return None

    db = get_db()
    vendor = await db.vendors.find_one({"normalized_name": norm})
    tax_id = (fields.get("vendor_tax_id") or "").strip() or None
    address = (fields.get("vendor_address") or "").strip() or None

    if not vendor and tax_id:
        vendor = await db.vendors.find_one({"tax_id": tax_id})

    now = utcnow()
    if vendor:
        updates = {}
        if address and not vendor.get("address"):
            updates["address"] = address
        if tax_id and not vendor.get("tax_id"):
            updates["tax_id"] = tax_id
        if updates:
            updates["updated_at"] = now
            await db.vendors.update_one({"_id": vendor["_id"]}, {"$set": updates})
        vendor_id = str(vendor["_id"])
    else:
        doc = {
            "name": raw_name,
            "normalized_name": norm,
            "email": None,
            "phone": None,
            "address": address,
            "tax_id": tax_id,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        try:
            res = await db.vendors.insert_one(doc)
            vendor_id = str(res.inserted_id)
        except DuplicateKeyError:
            existing = await db.vendors.find_one({"normalized_name": norm})
            vendor_id = str(existing["_id"]) if existing else None

    if invoice_id and vendor_id:
        await db.invoices.update_one({"_id": oid(invoice_id)}, {"$set": {"vendor_id": vendor_id}})
    return vendor_id


async def backfill_vendors() -> None:
    """Link existing invoices that have extracted vendor_name but no vendor_id yet."""
    db = get_db()
    cursor = db.invoices.find(
        {"extracted_data.vendor_name": {"$nin": [None, ""]}, "$or": [{"vendor_id": {"$exists": False}}, {"vendor_id": None}]},
        {"_id": 1, "extracted_data": 1},
    )
    async for inv in cursor:
        await sync_vendor_from_invoice(inv.get("extracted_data"), str(inv["_id"]))
