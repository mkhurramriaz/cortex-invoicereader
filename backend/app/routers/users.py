from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ..database import get_db
from ..deps import require_role
from ..schemas import ApproveUserBody, RejectUserBody, Role, UserCreate, UserOut, UserUpdate
from ..security import hash_password
from ..services import audit
from ..utils import oid, user_out, utcnow

router = APIRouter(prefix="/users", tags=["users"])
admin_only = require_role(Role.admin)


async def _ensure_not_last_active_admin(target_user: dict) -> None:
    if target_user.get("role") == Role.admin.value and target_user.get("is_active", False):
        count = await get_db().users.count_documents({"role": Role.admin.value, "is_active": True})
        if count <= 1:
            raise HTTPException(400, "Cannot demote or deactivate the last active admin account")


@router.post("", response_model=UserOut, status_code=201)
async def create_user(body: UserCreate, admin: dict = Depends(admin_only)):
    doc = {
        "email": body.email.lower().strip(),
        "full_name": body.full_name,
        "hashed_password": hash_password(body.password),
        "role": body.role.value,
        "status": "active",
        "is_active": True,
        "token_version": 0,
        "created_at": utcnow(),
        "created_by": str(admin["_id"]),
    }
    try:
        res = await get_db().users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "A user with this email already exists")
    doc["_id"] = res.inserted_id
    uid = str(res.inserted_id)
    await audit.log(
        str(admin["_id"]),
        "user_created",
        entity_type="user",
        entity_id=uid,
        user_email=admin["email"],
        changes={"user_id": uid, "email": doc["email"], "role": doc["role"]},
    )
    return user_out(doc)


@router.get("", response_model=list[UserOut])
async def list_users(
    status: str | None = Query(None),
    role: Role | None = Query(None),
    admin: dict = Depends(admin_only),
):
    query: dict = {}
    if role:
        query["role"] = role.value
    docs = await get_db().users.find(query).sort("created_at", -1).to_list(500)
    out = [user_out(d) for d in docs]
    if status:
        out = [u for u in out if u["status"] == status]
    return out


@router.post("/{user_id}/approve", response_model=UserOut)
async def approve_user(user_id: str, body: ApproveUserBody | None = None, admin: dict = Depends(admin_only)):
    _id = oid(user_id)
    db = get_db()
    existing = await db.users.find_one({"_id": _id})
    if not existing:
        raise HTTPException(404, "User not found")
    assigned_role = body.role.value if body and body.role else existing.get("requested_role") or existing["role"]
    user = await db.users.find_one_and_update(
        {"_id": _id},
        {
            "$set": {
                "role": assigned_role,
                "status": "active",
                "is_active": True,
                "approved_by": str(admin["_id"]),
                "approved_at": utcnow(),
                "updated_at": utcnow(),
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    await audit.log(
        str(admin["_id"]),
        "user_approved",
        entity_type="user",
        entity_id=user_id,
        user_email=admin["email"],
        changes={"user_id": user_id, "email": user["email"], "role": assigned_role},
    )
    return user_out(user)


@router.post("/{user_id}/reject", response_model=UserOut)
async def reject_user(user_id: str, body: RejectUserBody | None = None, admin: dict = Depends(admin_only)):
    _id = oid(user_id)
    db = get_db()
    existing = await db.users.find_one({"_id": _id})
    if not existing:
        raise HTTPException(404, "User not found")
    if _id == admin["_id"]:
        raise HTTPException(400, "You cannot reject your own account")
    await _ensure_not_last_active_admin(existing)

    reason = (body.reason.strip() if body and body.reason else "") or None
    user = await db.users.find_one_and_update(
        {"_id": _id},
        {
            "$set": {
                "status": "rejected",
                "is_active": False,
                "reject_reason": reason,
                "rejected_by": str(admin["_id"]),
                "rejected_at": utcnow(),
                "updated_at": utcnow(),
            },
            "$inc": {"token_version": 1},
        },
        return_document=ReturnDocument.AFTER,
    )
    await audit.log(
        str(admin["_id"]),
        "user_rejected",
        entity_type="user",
        entity_id=user_id,
        user_email=admin["email"],
        changes={"user_id": user_id, "email": user["email"], "reason": reason},
    )
    return user_out(user)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(user_id: str, body: UserUpdate, admin: dict = Depends(admin_only)):
    _id = oid(user_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No fields to update")
    if _id == admin["_id"] and (changes.get("is_active") is False or changes.get("role") not in (None, Role.admin)):
        raise HTTPException(400, "You cannot demote or disable your own account")

    db = get_db()
    existing = await db.users.find_one({"_id": _id})
    if not existing:
        raise HTTPException(404, "User not found")

    demoting = "role" in changes and Role(changes["role"]).value != Role.admin.value
    disabling = changes.get("is_active") is False
    if demoting or disabling:
        await _ensure_not_last_active_admin(existing)

    update_set: dict = {"updated_at": utcnow()}
    inc_tv = False
    if "full_name" in changes:
        update_set["full_name"] = changes["full_name"]
    if "password" in changes:
        update_set["hashed_password"] = hash_password(changes["password"])
        inc_tv = True
    if "role" in changes:
        new_role = Role(changes["role"]).value
        update_set["role"] = new_role
        if new_role != existing.get("role"):
            inc_tv = True
    if "is_active" in changes:
        active = bool(changes["is_active"])
        update_set["is_active"] = active
        update_set["status"] = "active" if active else "disabled"
        if not active:
            inc_tv = True

    update_ops: dict = {"$set": update_set}
    if inc_tv:
        update_ops["$inc"] = {"token_version": 1}

    user = await db.users.find_one_and_update({"_id": _id}, update_ops, return_document=ReturnDocument.AFTER)

    logged = {k: v for k, v in update_set.items() if k not in ("hashed_password", "updated_at")}
    if "role" in changes and changes["role"].value != existing.get("role"):
        await audit.log(
            str(admin["_id"]),
            "role_changed",
            entity_type="user",
            entity_id=user_id,
            user_email=admin["email"],
            changes={"user_id": user_id, "email": user["email"], "from": existing.get("role"), "to": user["role"]},
        )
    if "is_active" in changes and bool(changes["is_active"]) != existing.get("is_active"):
        act_name = "user_activated" if changes["is_active"] else "user_deactivated"
        await audit.log(
            str(admin["_id"]),
            act_name,
            entity_type="user",
            entity_id=user_id,
            user_email=admin["email"],
            changes={"user_id": user_id, "email": user["email"]},
        )
    if "password" in changes:
        await audit.log(
            str(admin["_id"]),
            "password_changed",
            entity_type="user",
            entity_id=user_id,
            user_email=admin["email"],
            changes={"user_id": user_id, "email": user["email"], "reset_by_admin": True},
        )
    if "full_name" in changes:
        await audit.log(
            str(admin["_id"]),
            "user_updated",
            entity_type="user",
            entity_id=user_id,
            user_email=admin["email"],
            changes={"user_id": user_id, **logged},
        )
    return user_out(user)
