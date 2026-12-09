import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.requests import Request

from . import database
from .config import settings
from .routers import analytics, audit, auth, export, invoices, settings as settings_router, users, vendors
from .schemas import Role
from .security import hash_password
from .services.vendors import backfill_vendors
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
    await backfill_vendors()
    yield
    await database.disconnect()


app = FastAPI(title="Cortex InvoiceReader API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Exported-Count"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(invoices.router)
app.include_router(export.router)
app.include_router(vendors.router)
app.include_router(audit.router)
app.include_router(settings_router.router)
app.include_router(analytics.router)


@app.exception_handler(Exception)
async def unhandled_error(_request: Request, exc: Exception):
    logging.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok"}
