import base64
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile

from ..database import get_db
from ..deps import get_current_user, require_role
from ..schemas import OrgSettingsUpdate, Role
from ..services import audit
from ..utils import utcnow

router = APIRouter(prefix="/settings", tags=["settings"])

DEFAULT_ORG_NAME = "Cortex InvoiceReader"
MAX_LOGO_BYTES = 2 * 1024 * 1024  # 2 MB
ALLOWED_LOGO = {
    ".png": ("image/png", b"\x89PNG"),
    ".jpg": ("image/jpeg", b"\xff\xd8"),
    ".jpeg": ("image/jpeg", b"\xff\xd8"),
    ".webp": ("image/webp", b"RIFF"),
}


async def _get_org_doc() -> dict:
    doc = await get_db().settings.find_one({"_id": "organization"})
    return doc or {"_id": "organization", "org_name": DEFAULT_ORG_NAME}


def _org_out(doc: dict) -> dict:
    has_logo = bool(doc.get("logo_b64"))
    return {
        "org_name": doc.get("org_name") or DEFAULT_ORG_NAME,
        "has_logo": has_logo,
        "logo_url": f"/settings/organization/logo?v={int(doc['logo_updated_at'].timestamp())}" if has_logo and doc.get("logo_updated_at") else ("/settings/organization/logo" if has_logo else None),
        "logo_filename": doc.get("logo_filename"),
        "updated_at": doc.get("updated_at"),
    }


@router.get("/public")
async def get_public_settings():
    doc = await _get_org_doc()
    out = _org_out(doc)
    return {"org_name": out["org_name"], "has_logo": out["has_logo"], "logo_url": out["logo_url"]}


@router.get("/organization")
async def get_organization_settings(_user: dict = Depends(get_current_user)):
    return _org_out(await _get_org_doc())


@router.patch("/organization")
async def update_organization_settings(body: OrgSettingsUpdate, admin: dict = Depends(require_role(Role.admin))):
    name = body.org_name.strip()
    if not name:
        raise HTTPException(400, "Organization name cannot be empty")
    now = utcnow()
    await get_db().settings.update_one(
        {"_id": "organization"},
        {"$set": {"org_name": name, "updated_at": now, "updated_by": str(admin["_id"])}},
        upsert=True,
    )
    await audit.log(
        str(admin["_id"]),
        "org_settings_updated",
        entity_type="settings",
        entity_id="organization",
        user_email=admin["email"],
        changes={"org_name": name},
    )
    return _org_out(await _get_org_doc())


@router.post("/organization/logo")
async def upload_organization_logo(file: UploadFile = File(...), admin: dict = Depends(require_role(Role.admin))):
    name = file.filename or "logo"
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_LOGO:
        raise HTTPException(415, "Unsupported logo format. Use PNG, JPG, or WEBP.")
    content_type, magic = ALLOWED_LOGO[ext]

    data = await file.read(MAX_LOGO_BYTES + 1)
    if len(data) > MAX_LOGO_BYTES:
        raise HTTPException(413, "Logo exceeds 2 MB limit")
    if not data.startswith(magic):
        raise HTTPException(400, "File content does not match its image extension")
    if ext == ".webp" and data[8:12] != b"WEBP":
        raise HTTPException(400, "Invalid WEBP image")

    now = utcnow()
    b64 = base64.b64encode(data).decode("ascii")
    await get_db().settings.update_one(
        {"_id": "organization"},
        {
            "$set": {
                "logo_b64": b64,
                "logo_content_type": content_type,
                "logo_filename": name,
                "logo_updated_at": now,
                "updated_at": now,
                "updated_by": str(admin["_id"]),
            },
            "$setOnInsert": {"org_name": DEFAULT_ORG_NAME},
        },
        upsert=True,
    )
    await audit.log(
        str(admin["_id"]),
        "org_logo_updated",
        entity_type="settings",
        entity_id="organization",
        user_email=admin["email"],
        changes={"filename": name, "size": len(data)},
    )
    return _org_out(await _get_org_doc())


@router.delete("/organization/logo")
async def remove_organization_logo(admin: dict = Depends(require_role(Role.admin))):
    now = utcnow()
    await get_db().settings.update_one(
        {"_id": "organization"},
        {
            "$unset": {"logo_b64": "", "logo_content_type": "", "logo_filename": "", "logo_updated_at": ""},
            "$set": {"updated_at": now, "updated_by": str(admin["_id"])},
        },
    )
    await audit.log(
        str(admin["_id"]),
        "org_logo_removed",
        entity_type="settings",
        entity_id="organization",
        user_email=admin["email"],
    )
    return _org_out(await _get_org_doc())


@router.get("/organization/logo")
async def get_organization_logo():
    doc = await _get_org_doc()
    b64 = doc.get("logo_b64")
    if not b64:
        raise HTTPException(404, "No logo configured")
    raw = base64.b64decode(b64)
    return Response(raw, media_type=doc.get("logo_content_type", "image/png"), headers={"Cache-Control": "no-cache"})
