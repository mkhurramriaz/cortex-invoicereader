from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from .config import settings

_client: AsyncIOMotorClient | None = None


def get_db() -> AsyncIOMotorDatabase:
    assert _client is not None, "Database not connected"
    return _client[settings.mongo_db]


async def connect() -> None:
    global _client
    _client = AsyncIOMotorClient(settings.mongo_uri)
    db = get_db()
    await db.users.create_index("email", unique=True)
    await db.invoices.create_index("status")
    await db.invoices.create_index("uploaded_by")
    await db.invoices.create_index("file_hash")
    await db.invoices.create_index("vendor_id")
    await db.invoices.create_index([("created_at", -1)])
    await db.audit_logs.create_index([("invoice_id", 1), ("timestamp", -1)])
    await db.audit_logs.create_index([("timestamp", -1)])
    await db.audit_logs.create_index("action")
    await db.vendors.create_index("normalized_name", unique=True)


async def disconnect() -> None:
    if _client:
        _client.close()
