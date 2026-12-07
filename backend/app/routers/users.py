from fastapi import APIRouter, Depends, HTTPException
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ..database import get_db
from ..deps import require_role
from ..schemas import Role, UserCreate, UserOut, UserUpdate
from ..security import hash_password
from ..services import audit
from ..utils import oid, user_out, utcnow

router = APIRouter(prefix="/users", tags=["users"])
admin_only = require_role(Role.admin)


@router.post("", response_model=UserOut, status_code=201)
async def create_user(body: UserCreate, admin: dict = Depends(admin_only)):
    doc = {
        "email": body.email.lower(),
        "full_name": body.full_name,
        "hashed_password": hash_password(body.password),
        "role": body.role.value,
        "is_active": True,
        "created_at": utcnow(),
        "created_by": str(admin["_id"]),
    }
    try:
        res = await get_db().users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "A user with this email already exists")
    doc["_id"] = res.inserted_id
    await audit.log(str(admin["_id"]), "user_created", changes={"email": doc["email"], "role": doc["role"]})
    return user_out(doc)


@router.get("", response_model=list[UserOut])
async def list_users(admin: dict = Depends(admin_only)):
    docs = await get_db().users.find().sort("created_at", -1).to_list(500)
    return [user_out(d) for d in docs]


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(user_id: str, body: UserUpdate, admin: dict = Depends(admin_only)):
    _id = oid(user_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "No fields to update")
    if _id == admin["_id"] and (changes.get("is_active") is False or changes.get("role") not in (None, "admin")):
        raise HTTPException(400, "You cannot demote or disable your own account")
    if "password" in changes:
        changes["hashed_password"] = hash_password(changes.pop("password"))
    if "role" in changes:
        changes["role"] = Role(changes["role"]).value
    changes["updated_at"] = utcnow()

    user = await get_db().users.find_one_and_update({"_id": _id}, {"$set": changes}, return_document=ReturnDocument.AFTER)
    if not user:
        raise HTTPException(404, "User not found")
    logged = {k: v for k, v in changes.items() if k != "hashed_password"}
    await audit.log(str(admin["_id"]), "user_updated", changes={"user_id": user_id, **logged})
    return user_out(user)
