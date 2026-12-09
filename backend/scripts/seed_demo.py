"""Create demo users (reviewer / uploader / viewer) if missing. Uses the existing .env (Mongo URI etc.).
Run from backend/:  python scripts/seed_demo.py   (change these passwords outside demos!)"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import database  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.utils import utcnow  # noqa: E402

DEMO = [
    ("reviewer@example.com", "Demo Reviewer", "reviewer"),
    ("uploader@example.com", "Demo Uploader", "uploader"),
    ("viewer@example.com", "Demo Viewer", "viewer"),
]
PASSWORD = "Password123"


async def main():
    await database.connect()
    db = database.get_db()
    for email, name, role in DEMO:
        if await db.users.find_one({"email": email}):
            print(f"exists  {email}")
            continue
        await db.users.insert_one({"email": email, "full_name": name, "hashed_password": hash_password(PASSWORD),
                                   "role": role, "is_active": True, "created_at": utcnow()})
        print(f"created {email} ({role})")
    await database.disconnect()


asyncio.run(main())
