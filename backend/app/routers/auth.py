from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from ..database import get_db
from ..deps import get_current_user
from ..schemas import Token, UserOut
from ..security import create_access_token, verify_password
from ..services import audit
from ..utils import user_out

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=Token)
async def login(form: OAuth2PasswordRequestForm = Depends()):
    """OAuth2 form login: `username` field = email."""
    user = await get_db().users.find_one({"email": form.username.lower().strip()})
    if not user or not verify_password(form.password, user["hashed_password"]):
        raise HTTPException(401, "Incorrect email or password")
    if not user["is_active"]:
        raise HTTPException(403, "Account disabled")
    await audit.log(str(user["_id"]), "login")
    token = create_access_token(str(user["_id"]), user["role"])
    return {"access_token": token, "token_type": "bearer", "user": user_out(user)}


@router.get("/me", response_model=UserOut)
async def me(user: dict = Depends(get_current_user)):
    return user_out(user)
