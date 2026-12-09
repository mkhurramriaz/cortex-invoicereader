from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from ..database import get_db
from ..deps import require_role
from ..schemas import Role
from ..services import audit
from ..services.exporter import EXPORTERS
from ..utils import oid, utcnow

router = APIRouter(prefix="/export", tags=["export"])


class ExportBody(BaseModel):
    format: Literal["csv", "quickbooks", "json"] = "csv"
    invoice_ids: list[str] | None = None  # omit = all approved (not yet exported)
    mark_exported: bool = True


@router.post("")
async def export_invoices(body: ExportBody, user: dict = Depends(require_role(Role.reviewer))):
    db = get_db()
    if body.invoice_ids:
        ids = [oid(i) for i in body.invoice_ids]
        query = {"_id": {"$in": ids}, "status": {"$in": ["approved", "exported"]}}
    else:
        ids = None
        query = {"status": "approved"}
    docs = await db.invoices.find(query).sort("created_at", 1).to_list(5000)

    if ids is not None:
        missing = len(set(ids)) - len(docs)
        if missing:
            raise HTTPException(409, f"{missing} selected invoice(s) are not approved and cannot be exported")
    if not docs:
        raise HTTPException(404, "No approved invoices to export")

    build, media_type, ext = EXPORTERS[body.format]
    content = build(docs)

    now = utcnow()
    if body.mark_exported:
        to_mark = [d["_id"] for d in docs if d["status"] == "approved"]
        if to_mark:
            await db.invoices.update_many(
                {"_id": {"$in": to_mark}},
                {"$set": {"status": "exported", "exported_at": now, "exported_by": str(user["_id"]),
                          "export_format": body.format, "updated_at": now}},
            )
    for d in docs:
        await audit.log(str(user["_id"]), "invoice_exported", str(d["_id"]),
                        {"format": body.format, "marked_exported": body.mark_exported})

    filename = f"invoices_{body.format}_{now:%Y%m%d_%H%M%S}.{ext}"
    payload = content.encode("utf-8-sig" if ext == "csv" else "utf-8")  # BOM so Excel reads UTF-8
    return Response(
        payload,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "X-Exported-Count": str(len(docs))},
    )
