import csv
import io
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, Response

from ..database import get_db
from ..deps import require_role
from ..schemas import Role
from ..utils import oid, serialize

router = APIRouter(prefix="/audit", tags=["audit"])


def _parse_dt(val: str | None, end_of_day: bool = False) -> datetime | None:
    if not val:
        return None
    try:
        dt = datetime.strptime(val, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if end_of_day:
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
        return dt
    except ValueError:
        return None


def _build_query(
    user: dict,
    search: str | None,
    action: str | None,
    user_id: str | None,
    entity_type: str | None,
    date_from: str | None,
    date_to: str | None,
) -> dict:
    q: dict = {}
    if user["role"] != Role.admin.value:
        # Reviewers can view invoice-related audit history only
        q["$or"] = [{"entity_type": "invoice"}, {"invoice_id": {"$ne": None}}]
    if action:
        q["action"] = action
    if user_id:
        q["user_id"] = user_id
    if entity_type:
        q["entity_type"] = entity_type
    dt_from = _parse_dt(date_from, end_of_day=False)
    dt_to = _parse_dt(date_to, end_of_day=True)
    if dt_from or dt_to:
        ts_q: dict = {}
        if dt_from:
            ts_q["$gte"] = dt_from
        if dt_to:
            ts_q["$lte"] = dt_to
        q["timestamp"] = ts_q
    if search:
        rx = {"$regex": search.strip(), "$options": "i"}
        search_or = [
            {"action": rx},
            {"entity_type": rx},
            {"entity_id": rx},
            {"invoice_id": rx},
            {"user_email": rx},
        ]
        if "$or" in q:
            q = {"$and": [q, {"$or": search_or}]}
        else:
            q["$or"] = search_or
    return q


async def _enrich_logs(logs: list[dict]) -> list[dict]:
    db = get_db()
    ids = list({l["user_id"] for l in logs if l.get("user_id") and not l.get("user_email")})
    emails: dict[str, str] = {}
    if ids:
        valid_oids = [oid(i) for i in ids if len(i) == 24]
        if valid_oids:
            users = await db.users.find({"_id": {"$in": valid_oids}}, {"email": 1}).to_list(len(valid_oids))
            emails = {str(u["_id"]): u["email"] for u in users}
    for l in logs:
        if not l.get("user_email"):
            l["user_email"] = emails.get(l.get("user_id"), "system" if not l.get("user_id") else "unknown")
        if not l.get("entity_type"):
            l["entity_type"] = "invoice" if l.get("invoice_id") else "system"
        if not l.get("entity_id"):
            l["entity_id"] = l.get("invoice_id") or l.get("user_id")
    return serialize(logs)


@router.get("")
async def list_audit_logs(
    search: str | None = Query(None),
    action: str | None = Query(None),
    user_id: str | None = Query(None),
    entity_type: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=200),
    user: dict = Depends(require_role(Role.reviewer)),
):
    db = get_db()
    q = _build_query(user, search, action, user_id, entity_type, date_from, date_to)
    total = await db.audit_logs.count_documents(q)
    logs = await db.audit_logs.find(q).sort("timestamp", -1).skip(skip).limit(limit).to_list(limit)
    actions = await db.audit_logs.distinct("action")
    users = []
    if user["role"] == Role.admin.value:
        u_docs = await db.users.find({}, {"email": 1, "role": 1}).sort("email", 1).to_list(200)
        users = [{"id": str(u["_id"]), "email": u["email"], "role": u["role"]} for u in u_docs]
    return {
        "total": total,
        "items": await _enrich_logs(logs),
        "actions": sorted(actions),
        "users": users,
    }


def _safe_csv(v) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s.startswith(("=", "+", "-", "@", "\t", "\r")) else s


@router.get("/export")
async def export_audit_csv(
    search: str | None = Query(None),
    action: str | None = Query(None),
    user_id: str | None = Query(None),
    entity_type: str | None = Query(None),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    admin: dict = Depends(require_role(Role.admin)),
):
    q = _build_query(admin, search, action, user_id, entity_type, date_from, date_to)
    logs = await get_db().audit_logs.find(q).sort("timestamp", -1).to_list(5000)
    enriched = await _enrich_logs(logs)

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Timestamp", "User Email", "User ID", "Action", "Entity Type", "Entity ID", "Details"])
    for item in enriched:
        w.writerow(
            [
                _safe_csv(item.get("timestamp")),
                _safe_csv(item.get("user_email")),
                _safe_csv(item.get("user_id") or "system"),
                _safe_csv(item.get("action")),
                _safe_csv(item.get("entity_type")),
                _safe_csv(item.get("entity_id")),
                _safe_csv(json.dumps(item.get("changes") or {}, default=str)),
            ]
        )

    payload = buf.getvalue().encode("utf-8-sig")
    return Response(
        payload,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="audit_logs.csv"'},
    )
