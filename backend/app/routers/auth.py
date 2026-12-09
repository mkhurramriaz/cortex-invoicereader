from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pymongo.errors import DuplicateKeyError

from ..database import get_db
from ..deps import get_current_user
from ..schemas import ChangePasswordBody, SignupBody, Token, UserOut
from ..security import create_access_token, hash_password, validate_password_strength, verify_password
from ..services import audit
from ..utils import user_out, utcnow

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", status_code=201)
async def signup(body: SignupBody):
    if body.password != body.confirm_password:
        raise HTTPException(400, "Passwords do not match")
    pw_err = validate_password_strength(body.password)
    if pw_err:
        raise HTTPException(400, pw_err)

    email = body.email.lower().strip()
    doc = {
        "email": email,
        "full_name": body.full_name.strip(),
        "hashed_password": hash_password(body.password),
        "role": body.requested_role.value,
        "requested_role": body.requested_role.value,
        "status": "pending",
        "is_active": False,
        "token_version": 0,
        "created_at": utcnow(),
    }
    try:
        res = await get_db().users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "An account with this email already exists")
    doc["_id"] = res.inserted_id
    uid = str(res.inserted_id)
    await audit.log(
        uid,
        "user_registered",
        entity_type="user",
        entity_id=uid,
        user_email=email,
        changes={"user_id": uid, "email": email, "requested_role": body.requested_role.value},
    )
    return {
        "message": "Registration submitted and is pending administrator approval.",
        "user": user_out(doc),
    }


@router.post("/login", response_model=Token)
async def login(form: OAuth2PasswordRequestForm = Depends()):
    """OAuth2 form login: `username` field = email."""
    user = await get_db().users.find_one({"email": form.username.lower().strip()})
    if not user or not verify_password(form.password, user["hashed_password"]):
        raise HTTPException(401, "Incorrect email or password")

    status_val = user.get("status")
    if status_val == "pending":
        raise HTTPException(403, "Your account is pending administrator approval")
    if status_val == "rejected":
        raise HTTPException(403, "Your registration request was rejected")
    if not user.get("is_active", False) or status_val == "disabled":
        raise HTTPException(403, "Account disabled")

    uid = str(user["_id"])
    await audit.log(uid, "login", entity_type="user", entity_id=uid, user_email=user["email"])
    token = create_access_token(uid, user["role"], user.get("token_version", 0))
    return {"access_token": token, "token_type": "bearer", "user": user_out(user)}


@router.post("/logout")
async def logout(user: dict = Depends(get_current_user)):
    uid = str(user["_id"])
    await audit.log(uid, "logout", entity_type="user", entity_id=uid, user_email=user["email"])
    return {"status": "ok"}


@router.get("/me", response_model=UserOut)
async def me(user: dict = Depends(get_current_user)):
    return user_out(user)


@router.post("/change-password")
async def change_password(body: ChangePasswordBody, user: dict = Depends(get_current_user)):
    if not verify_password(body.current_password, user["hashed_password"]):
        raise HTTPException(400, "Current password is incorrect")
    if body.new_password != body.confirm_password:
        raise HTTPException(400, "New passwords do not match")
    if body.new_password == body.current_password:
        raise HTTPException(400, "New password must be different from current password")
    pw_err = validate_password_strength(body.new_password)
    if pw_err:
        raise HTTPException(400, pw_err)

    new_tv = user.get("token_version", 0) + 1
    await get_db().users.update_one(
        {"_id": user["_id"]},
        {"$set": {"hashed_password": hash_password(body.new_password), "token_version": new_tv, "updated_at": utcnow()}},
    )
    uid = str(user["_id"])
    await audit.log(uid, "password_changed", entity_type="user", entity_id=uid, user_email=user["email"])
    new_token = create_access_token(uid, user["role"], new_tv)
    return {"message": "Password updated successfully. Other sessions have been invalidated.", "access_token": new_token}
