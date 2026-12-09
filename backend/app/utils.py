from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def oid(value: str) -> ObjectId:
    if not ObjectId.is_valid(value):
        raise HTTPException(404, "Not found")
    return ObjectId(value)


def serialize(obj):
    """Convert Mongo documents to JSON-friendly dicts (_id -> id, ObjectId -> str)."""
    if isinstance(obj, list):
        return [serialize(o) for o in obj]
    if isinstance(obj, dict):
        return {("id" if k == "_id" else k): serialize(v) for k, v in obj.items()}
    if isinstance(obj, ObjectId):
        return str(obj)
    return obj


def user_out(doc: dict) -> dict:
    out = serialize(doc)
    out.pop("hashed_password", None)
    out.pop("token_version", None)
    if not out.get("status"):
        out["status"] = "active" if out.get("is_active", False) else "disabled"
    return out
