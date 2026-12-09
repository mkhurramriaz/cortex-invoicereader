from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ..database import get_db
from ..deps import require_role
from ..schemas import Role, VendorCreate, VendorUpdate
from ..services import audit
from ..services.vendors import normalize_vendor_name
from ..utils import oid, serialize, utcnow

router = APIRouter(prefix="/vendors", tags=["vendors"])

viewer_or_above = require_role(Role.reviewer, Role.viewer)
admin_only = require_role(Role.admin)


def _vendor_stats_map(invoices: list[dict]) -> dict[str, dict]:
    stats: dict[str, dict] = {}
    for inv in invoices:
        ed = inv.get("extracted_data") or {}
        vid = inv.get("vendor_id")
        vnorm = normalize_vendor_name(ed.get("vendor_name"))
        keys = [k for k in (vid, f"name:{vnorm}" if vnorm else None) if k]
        if not keys:
            continue
        inv_date = ed.get("invoice_date") or (inv["created_at"].strftime("%Y-%m-%d") if inv.get("created_at") else None)
        total = ed.get("total")
        for key in keys:
            st = stats.setdefault(
                key,
                {"total_invoices": 0, "total_amount": 0.0, "first_invoice_date": None, "last_invoice_date": None},
            )
            st["total_invoices"] += 1
            if total is not None and inv.get("status") not in ("rejected", "failed"):
                st["total_amount"] = round(st["total_amount"] + float(total), 2)
            if inv_date:
                if not st["first_invoice_date"] or inv_date < st["first_invoice_date"]:
                    st["first_invoice_date"] = inv_date
                if not st["last_invoice_date"] or inv_date > st["last_invoice_date"]:
                    st["last_invoice_date"] = inv_date
    return stats


def _attach_stats(vendor: dict, stats_map: dict[str, dict]) -> dict:
    v = serialize(vendor)
    vid = v["id"]
    norm = v.get("normalized_name") or normalize_vendor_name(v.get("name"))
    st = stats_map.get(vid) or stats_map.get(f"name:{norm}") or {
        "total_invoices": 0,
        "total_amount": 0.0,
        "first_invoice_date": None,
        "last_invoice_date": None,
    }
    v.update(st)
    return v


@router.get("")
async def list_vendors(
    search: str | None = Query(None),
    is_active: bool | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    _user: dict = Depends(viewer_or_above),
):
    db = get_db()
    query: dict = {}
    if is_active is not None:
        query["is_active"] = is_active
    if search:
        rx = {"$regex": search.strip(), "$options": "i"}
        query["$or"] = [{"name": rx}, {"email": rx}, {"tax_id": rx}, {"address": rx}]

    total = await db.vendors.count_documents(query)
    vendors = await db.vendors.find(query).sort("name", 1).skip(skip).limit(limit).to_list(limit)
    invoices = await db.invoices.find(
        {},
        {"vendor_id": 1, "status": 1, "created_at": 1, "extracted_data.vendor_name": 1, "extracted_data.total": 1, "extracted_data.invoice_date": 1},
    ).to_list(10000)
    stats_map = _vendor_stats_map(invoices)
    return {"total": total, "items": [_attach_stats(v, stats_map) for v in vendors]}


@router.post("", status_code=201)
async def create_vendor(body: VendorCreate, admin: dict = Depends(admin_only)):
    norm = normalize_vendor_name(body.name)
    if not norm:
        raise HTTPException(400, "Vendor name is required")
    db = get_db()
    now = utcnow()
    doc = {
        "name": body.name,
        "normalized_name": norm,
        "email": body.email,
        "phone": body.phone,
        "address": body.address,
        "tax_id": body.tax_id,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
        "created_by": str(admin["_id"]),
    }
    try:
        res = await db.vendors.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "A vendor with this name already exists")
    doc["_id"] = res.inserted_id
    vid = str(res.inserted_id)
    await audit.log(
        str(admin["_id"]),
        "vendor_created",
        entity_type="vendor",
        entity_id=vid,
        user_email=admin["email"],
        changes={"vendor_id": vid, "name": body.name},
    )
    return _attach_stats(doc, {})


@router.get("/{vendor_id}")
async def get_vendor(vendor_id: str, _user: dict = Depends(viewer_or_above)):
    db = get_db()
    vendor = await db.vendors.find_one({"_id": oid(vendor_id)})
    if not vendor:
        raise HTTPException(404, "Vendor not found")

    norm = vendor.get("normalized_name") or normalize_vendor_name(vendor.get("name"))
    all_invs = await db.invoices.find({}).sort("created_at", -1).to_list(10000)
    matched = [
        inv
        for inv in all_invs
        if inv.get("vendor_id") == vendor_id
        or normalize_vendor_name((inv.get("extracted_data") or {}).get("vendor_name")) == norm
    ]
    stats_map = _vendor_stats_map(matched)
    return {
        "vendor": _attach_stats(vendor, stats_map),
        "invoices": serialize(matched[:200]),
    }


@router.patch("/{vendor_id}")
async def update_vendor(vendor_id: str, body: VendorUpdate, admin: dict = Depends(admin_only)):
    _id = oid(vendor_id)
    db = get_db()
    existing = await db.vendors.find_one({"_id": _id})
    if not existing:
        raise HTTPException(404, "Vendor not found")

    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No fields to update")

    if "name" in changes:
        if not changes["name"]:
            raise HTTPException(400, "Vendor name cannot be blank")
        norm = normalize_vendor_name(changes["name"])
        conflict = await db.vendors.find_one({"normalized_name": norm, "_id": {"$ne": _id}})
        if conflict:
            raise HTTPException(409, "Another vendor with this name already exists")
        changes["normalized_name"] = norm

    changes["updated_at"] = utcnow()
    # Explicitly update ONLY the vendor document; historical invoice records remain untouched.
    updated = await db.vendors.find_one_and_update({"_id": _id}, {"$set": changes}, return_document=ReturnDocument.AFTER)

    action = "vendor_updated"
    if "is_active" in changes and changes["is_active"] != existing.get("is_active"):
        action = "vendor_activated" if changes["is_active"] else "vendor_deactivated"
    await audit.log(
        str(admin["_id"]),
        action,
        entity_type="vendor",
        entity_id=vendor_id,
        user_email=admin["email"],
        changes={"vendor_id": vendor_id, **{k: v for k, v in changes.items() if k != "updated_at"}},
    )

    all_invs = await db.invoices.find(
        {},
        {"vendor_id": 1, "status": 1, "created_at": 1, "extracted_data.vendor_name": 1, "extracted_data.total": 1, "extracted_data.invoice_date": 1},
    ).to_list(10000)
    return _attach_stats(updated, _vendor_stats_map(all_invs))
