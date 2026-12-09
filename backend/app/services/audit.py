from ..database import get_db
from ..utils import utcnow


def _infer_entity(action: str, invoice_id: str | None, changes: dict | None) -> tuple[str, str | None]:
    if invoice_id:
        return "invoice", invoice_id
    c = changes or {}
    if action.startswith("vendor_"):
        return "vendor", c.get("vendor_id")
    if action.startswith("org_"):
        return "settings", "organization"
    if action in (
        "login", "logout", "user_registered", "user_created", "user_updated",
        "user_approved", "user_rejected", "role_changed", "user_activated",
        "user_deactivated", "password_changed",
    ):
        return "user", c.get("user_id")
    return "system", None


async def log(
    user_id: str | None,
    action: str,
    invoice_id: str | None = None,
    changes: dict | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    user_email: str | None = None,
):
    inferred_type, inferred_id = _infer_entity(action, invoice_id, changes)
    doc = {
        "user_id": user_id,
        "action": action,
        "invoice_id": invoice_id,
        "entity_type": entity_type or inferred_type,
        "entity_id": entity_id or inferred_id or user_id,
        "changes": changes or {},
        "timestamp": utcnow(),
    }
    if user_email:
        doc["user_email"] = user_email
    await get_db().audit_logs.insert_one(doc)
