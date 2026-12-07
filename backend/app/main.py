import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import database
from .config import settings
from .routers import auth, invoices, users
from .schemas import Role
from .security import hash_password
from .utils import utcnow

logging.basicConfig(level=logging.INFO)


async def seed_admin() -> None:
    db = database.get_db()
    email = settings.first_admin_email.lower()
    if not await db.users.find_one({"email": email}):
        await db.users.insert_one(
            {
                "email": email,
                "full_name": "Administrator",
                "hashed_password": hash_password(settings.first_admin_password),
                "role": Role.admin.value,
                "is_active": True,
                "created_at": utcnow(),
            }
        )
        logging.info("Created first admin user: %s", email)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await database.connect()
    await seed_admin()
    yield
    await database.disconnect()


app = FastAPI(title="Cortex InvoiceReader API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(invoices.router)


@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok"}
