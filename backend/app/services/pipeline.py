import asyncio
import logging
import time
from pathlib import Path

from bson import ObjectId

from ..config import settings
from ..database import get_db
from ..utils import utcnow
from . import audit
from .extractor import extract_invoice
from .preprocess import preprocess_image_bytes
from .validation import validate_invoice

logger = logging.getLogger("pipeline")


async def process_invoice(invoice_id: str) -> None:
    """Background job: preprocess -> extract -> store. validate -> status needs_review."""
    db = get_db()
    _id = ObjectId(invoice_id)
    await db.invoices.update_one({"_id": _id}, {"$set": {"status": "processing", "updated_at": utcnow()}})
    started = time.perf_counter()
    try:
        inv = await db.invoices.find_one({"_id": _id})
        data = await asyncio.to_thread(Path(inv["file_path"]).read_bytes)
        media_type = inv["content_type"]
        if media_type != "application/pdf":
            data = await asyncio.to_thread(preprocess_image_bytes, data)
            media_type = "image/jpeg"

        result = await extract_invoice(data, media_type)
        issues = await validate_invoice(result["fields"], result["confidences"], invoice_id)

        await db.invoices.update_one(
            {"_id": _id},
            {
                "$set": {
                    "status": "needs_review",
                    "extracted_data": result["fields"],
                    "confidences": result["confidences"],
                    "validation_errors": issues,
                    "edited_fields": [],
                    "error": None,
                    "extractor": settings.extractor_mode if settings.extractor_mode == "mock" else settings.vision_model,
                    "processing_ms": int((time.perf_counter() - started) * 1000),
                    "updated_at": utcnow(),
                }
            },
        )
        await audit.log(None, "extraction_completed", invoice_id)
    except Exception as e:
        logger.exception("Extraction failed for %s", invoice_id)
        await db.invoices.update_one(
            {"_id": _id}, {"$set": {"status": "failed", "error": str(e)[:500], "updated_at": utcnow()}}
        )
        await audit.log(None, "extraction_failed", invoice_id, {"error": str(e)[:500]})
