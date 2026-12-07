from ..database import get_db
from ..utils import utcnow


async def log(user_id: str | None, action: str, invoice_id: str | None = None, changes: dict | None = None):
    await get_db().audit_logs.insert_one(
        {
            "user_id": user_id,
            "action": action,
            "invoice_id": invoice_id,
            "changes": changes or {},
            "timestamp": utcnow(),
        }
    )
