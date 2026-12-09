from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pymongo import ReturnDocument

from ..database import get_db
from ..deps import get_current_user, require_role
from ..schemas import ApproveBody, DuplicateReviewBody, InvoiceFields, InvoiceStatus, RejectBody, Role
from ..services import audit
from ..services.pipeline import process_invoice
from ..services.storage import save_upload
from ..services.validation import detect_duplicates, validate_invoice
from ..services.vendors import sync_vendor_from_invoice
from ..services.workflow import EDITABLE, assert_transition
from ..utils import oid, serialize, utcnow

router = APIRouter(prefix="/invoices", tags=["invoices"])

FIELD_KEYS = [
    "vendor_name", "vendor_address", "vendor_tax_id", "customer_name", "invoice_number", "po_number",
    "invoice_date", "due_date", "currency", "payment_terms", "subtotal", "tax_total", "total",
]


def blank_fields() -> dict:
    return {**{k: None for k in FIELD_KEYS}, "line_items": []}


def scope_filter(user: dict) -> dict:
    """Uploaders only see their own invoices. Admin/reviewer/viewer see everything (viewer read-only)."""
    if user["role"] == Role.uploader.value:
        return {"uploaded_by": str(user["_id"])}
    return {}


async def _get_visible(invoice_id: str, user: dict) -> dict:
    inv = await get_db().invoices.find_one({"_id": oid(invoice_id), **scope_filter(user)})
    if not inv:
        raise HTTPException(404, "Invoice not found")
    return inv


async def _apply(inv: dict, set_fields: dict) -> dict:
    set_fields["updated_at"] = utcnow()
    return await get_db().invoices.find_one_and_update(
        {"_id": inv["_id"]}, {"$set": set_fields}, return_document=ReturnDocument.AFTER
    )


# --------------------------------------------------------------------------- upload
@router.post("/upload", status_code=202)
async def upload_invoices(
    background: BackgroundTasks,
    files: list[UploadFile] = File(...),
    user: dict = Depends(require_role(Role.uploader)),
):
    db = get_db()
    results = []
    for f in files:
        try:
            saved = await save_upload(f)
        except HTTPException as e:
            results.append({"filename": f.filename, "error": e.detail})
            continue

        dup = await db.invoices.find_one({"file_hash": saved.sha256}, {"_id": 1})
        if dup:
            Path(saved.path).unlink(missing_ok=True)
            results.append({"filename": f.filename, "error": "Duplicate file", "duplicate_of": str(dup["_id"])})
            continue

        now = utcnow()
        doc = {
            "original_filename": saved.original_name,
            "file_path": saved.path,
            "file_hash": saved.sha256,
            "file_size": saved.size,
            "content_type": saved.content_type,
            "status": InvoiceStatus.uploaded.value,
            "uploaded_by": str(user["_id"]),
            "uploaded_by_email": user["email"],
            "extracted_data": None,
            "confidences": {},
            "validation_errors": [],
            "edited_fields": [],
            "reviewed_by": None,
            "reviewed_by_email": None,
            "reviewed_at": None,
            "reject_reason": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
        }
        res = await db.invoices.insert_one(doc)
        invoice_id = str(res.inserted_id)
        await audit.log(str(user["_id"]), "invoice_uploaded", invoice_id, {"filename": saved.original_name})
        background.add_task(process_invoice, invoice_id)
        results.append({"filename": f.filename, "id": invoice_id, "status": "uploaded"})
    return {"results": results}


# --------------------------------------------------------------------------- list / stats
@router.get("")
async def list_invoices(
    status: InvoiceStatus | None = None,
    duplicate_only: bool = False,
    search: str | None = Query(None, description="Match filename, invoice number or vendor"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    query = scope_filter(user)
    if status:
        query["status"] = status.value
    if duplicate_only:
        query["duplicate_status"] = {"$in": ["suspected", "confirmed_duplicate"]}
    if search:
        rx = {"$regex": search, "$options": "i"}
        query["$or"] = [
            {"original_filename": rx},
            {"extracted_data.invoice_number": rx},
            {"extracted_data.vendor_name": rx},
        ]
    db = get_db()
    total = await db.invoices.count_documents(query)
    docs = await db.invoices.find(query).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    return {"total": total, "items": serialize(docs)}


@router.get("/stats")
async def stats(user: dict = Depends(get_current_user)):
    rows = await get_db().invoices.aggregate(
        [{"$match": scope_filter(user)}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]
    ).to_list(50)
    counts = {r["_id"]: r["n"] for r in rows}
    return {"counts": counts, "total": sum(counts.values())}


# --------------------------------------------------------------------------- read
@router.get("/{invoice_id}")
async def get_invoice(invoice_id: str, user: dict = Depends(get_current_user)):
    return serialize(await _get_visible(invoice_id, user))


@router.get("/{invoice_id}/file")
async def get_invoice_file(invoice_id: str, user: dict = Depends(get_current_user)):
    inv = await _get_visible(invoice_id, user)
    path = Path(inv["file_path"])
    if not path.exists():
        raise HTTPException(404, "File missing on disk")
    return FileResponse(path, media_type=inv["content_type"], filename=inv["original_filename"])


@router.get("/{invoice_id}/audit")
async def invoice_audit(invoice_id: str, user: dict = Depends(get_current_user)):
    await _get_visible(invoice_id, user)
    db = get_db()
    logs = await db.audit_logs.find({"invoice_id": invoice_id}).sort("timestamp", 1).to_list(500)
    ids = list({l["user_id"] for l in logs if l.get("user_id")})
    emails = {}
    if ids:
        users = await db.users.find({"_id": {"$in": [oid(i) for i in ids]}}, {"email": 1}).to_list(len(ids))
        emails = {str(u["_id"]): u["email"] for u in users}
    for l in logs:
        l["user_email"] = emails.get(l.get("user_id"), "system" if not l.get("user_id") else "unknown")
    return serialize(logs)


# --------------------------------------------------------------------------- review workflow
@router.patch("/{invoice_id}")
async def update_invoice(
    invoice_id: str, body: InvoiceFields, user: dict = Depends(require_role(Role.reviewer))
):
    """Reviewer edits extracted fields. Re-runs validation; edited fields become 100% confidence."""
    inv = await _get_visible(invoice_id, user)
    if inv["status"] not in EDITABLE:
        raise HTTPException(409, f"Invoice in status '{inv['status']}' cannot be edited. Reopen it first.")

    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No fields to update")
    if changes.get("currency"):
        changes["currency"] = changes["currency"].upper()

    old = inv.get("extracted_data") or blank_fields()
    new, diff = dict(old), {}
    for k, v in changes.items():
        if v != old.get(k):
            diff[k] = {"from": old.get(k), "to": v}
            new[k] = v
    if not diff and inv["status"] != "failed":
        return serialize(inv)

    confidences = {**(inv.get("confidences") or {}), **{k: 1.0 for k in diff}}
    vendor_id = await sync_vendor_from_invoice(new, invoice_id)
    dup_matches = await detect_duplicates(new, invoice_id, vendor_id=vendor_id)
    issues = await validate_invoice(new, confidences, invoice_id, vendor_id=vendor_id, duplicate_matches=dup_matches)
    dup_status = "suspected" if dup_matches else "none"
    if inv.get("duplicate_status") == "dismissed" and dup_matches:
        # Preserve dismissal only if vendor/number/total didn't change
        if not any(k in diff for k in ("vendor_name", "invoice_number", "total", "invoice_date")):
            dup_status = "dismissed"
    set_fields = {
        "extracted_data": new,
        "vendor_id": vendor_id,
        "confidences": confidences,
        "validation_errors": issues,
        "duplicate_matches": dup_matches,
        "duplicate_status": dup_status,
        "edited_fields": sorted(set(inv.get("edited_fields") or []) | set(diff)),
    }
    if inv["status"] == "failed":
        assert_transition("failed", "needs_review")
        set_fields.update(status="needs_review", error=None)
    updated = await _apply(inv, set_fields)
    await audit.log(str(user["_id"]), "invoice_edited", invoice_id, diff, user_email=user["email"])
    if dup_matches and dup_status == "suspected":
        await audit.log(
            str(user["_id"]),
            "duplicate_detected",
            invoice_id,
            {"match_count": len(dup_matches), "matches": [m["invoice_id"] for m in dup_matches]},
            user_email=user["email"],
        )
    return serialize(updated)


@router.post("/{invoice_id}/approve")
async def approve_invoice(
    invoice_id: str, body: ApproveBody | None = None, user: dict = Depends(require_role(Role.reviewer))
):
    inv = await _get_visible(invoice_id, user)
    assert_transition(inv["status"], "approved")
    force = bool(body and body.force)

    fields = inv.get("extracted_data") or blank_fields()
    vendor_id = inv.get("vendor_id") or await sync_vendor_from_invoice(fields, invoice_id)
    dup_matches = await detect_duplicates(fields, invoice_id, vendor_id=vendor_id)
    issues = await validate_invoice(fields, inv.get("confidences"), invoice_id, vendor_id=vendor_id, duplicate_matches=dup_matches)
    errors = [i for i in issues if i["severity"] == "error"]
    unresolved_dups = [] if inv.get("duplicate_status") == "dismissed" else dup_matches
    if (errors or unresolved_dups) and not force:
        dup_status = inv.get("duplicate_status") or ("suspected" if dup_matches else "none")
        if dup_matches and dup_status == "none":
            dup_status = "suspected"
        await _apply(inv, {"validation_errors": issues, "duplicate_matches": dup_matches, "duplicate_status": dup_status})
        parts = []
        if errors:
            parts.append(f"{len(errors)} validation error(s)")
        if unresolved_dups:
            parts.append(f"{len(unresolved_dups)} suspected duplicate(s)")
        raise HTTPException(
            409,
            {
                "message": f"{' and '.join(parts)} must be resolved or confirmed before approval",
                "errors": errors,
                "duplicates": unresolved_dups,
            },
        )

    updated = await _apply(
        inv,
        {
            "status": "approved",
            "vendor_id": vendor_id,
            "validation_errors": issues,
            "duplicate_matches": dup_matches,
            "reviewed_by": str(user["_id"]),
            "reviewed_by_email": user["email"],
            "reviewed_at": utcnow(),
            "reject_reason": None,
        },
    )
    await audit.log(
        str(user["_id"]),
        "invoice_approved",
        invoice_id,
        {"forced": force, "open_errors": len(errors), "duplicate_matches": len(unresolved_dups)},
        user_email=user["email"],
    )
    return serialize(updated)


@router.post("/{invoice_id}/duplicate-review")
async def review_duplicate(
    invoice_id: str, body: DuplicateReviewBody, user: dict = Depends(require_role(Role.reviewer))
):
    inv = await _get_visible(invoice_id, user)
    updated = await _apply(
        inv,
        {
            "duplicate_status": body.decision,
            "duplicate_reviewed_by": str(user["_id"]),
            "duplicate_reviewed_by_email": user["email"],
            "duplicate_reviewed_at": utcnow(),
            "duplicate_review_note": body.note.strip() or None,
        },
    )
    await audit.log(
        str(user["_id"]),
        "duplicate_reviewed",
        invoice_id,
        {"decision": body.decision, "note": body.note.strip() or None},
        user_email=user["email"],
    )
    return serialize(updated)


@router.post("/{invoice_id}/reject")
async def reject_invoice(invoice_id: str, body: RejectBody, user: dict = Depends(require_role(Role.reviewer))):
    inv = await _get_visible(invoice_id, user)
    assert_transition(inv["status"], "rejected")
    updated = await _apply(
        inv,
        {
            "status": "rejected",
            "reject_reason": body.reason,
            "reviewed_by": str(user["_id"]),
            "reviewed_by_email": user["email"],
            "reviewed_at": utcnow(),
        },
    )
    await audit.log(str(user["_id"]), "invoice_rejected", invoice_id, {"reason": body.reason})
    return serialize(updated)


@router.post("/{invoice_id}/reopen")
async def reopen_invoice(invoice_id: str, user: dict = Depends(require_role(Role.reviewer))):
    inv = await _get_visible(invoice_id, user)
    assert_transition(inv["status"], "needs_review")
    updated = await _apply(
        inv,
        {"status": "needs_review", "reviewed_by": None, "reviewed_by_email": None, "reviewed_at": None, "reject_reason": None},
    )
    await audit.log(str(user["_id"]), "invoice_reopened", invoice_id, {"from": inv["status"]})
    return serialize(updated)


@router.post("/{invoice_id}/reprocess", status_code=202)
async def reprocess(invoice_id: str, background: BackgroundTasks, user: dict = Depends(require_role(Role.reviewer))):
    inv = await _get_visible(invoice_id, user)
    assert_transition(inv["status"], "processing")
    await _apply(inv, {"status": "processing", "error": None})
    await audit.log(str(user["_id"]), "invoice_reprocessed", invoice_id)
    background.add_task(process_invoice, invoice_id)
    return {"id": invoice_id, "status": "processing"}
