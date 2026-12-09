import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from .database import get_db
from .schemas import Role
from .security import decode_token
from .utils import oid

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    cred_exc = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise cred_exc
    user = await get_db().users.find_one({"_id": oid(payload["sub"])})
    if not user or not user.get("is_active", False):
        raise cred_exc
    if user.get("status", "active") != "active":
        raise cred_exc
    if payload.get("tv", 0) != user.get("token_version", 0):
        raise cred_exc
    return user


def require_role(*allowed: Role):
    """RBAC dependency. Admin always passes. Usage: Depends(require_role(Role.reviewer))"""
    allowed_values = {r.value for r in allowed} | {Role.admin.value}

    async def checker(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in allowed_values:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user

    return checker
