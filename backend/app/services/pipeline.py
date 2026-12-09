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
from .validation import detect_duplicates, validate_invoice
from .vendors import sync_vendor_from_invoice

logger = logging.getLogger("pipeline")


async def process_invoice(invoice_id: str) -> None:
    """Background job: preprocess -> extract -> vendor sync -> duplicate check -> validate -> needs_review."""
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
        vendor_id = await sync_vendor_from_invoice(result["fields"], invoice_id)
        dup_matches = await detect_duplicates(result["fields"], invoice_id, vendor_id)
        issues = await validate_invoice(
            result["fields"], result["confidences"], invoice_id, vendor_id=vendor_id, duplicate_matches=dup_matches
        )
        dup_status = "suspected" if dup_matches else "none"

        await db.invoices.update_one(
            {"_id": _id},
            {
                "$set": {
                    "status": "needs_review",
                    "vendor_id": vendor_id,
                    "extracted_data": result["fields"],
                    "confidences": result["confidences"],
                    "validation_errors": issues,
                    "duplicate_matches": dup_matches,
                    "duplicate_status": dup_status,
                    "edited_fields": [],
                    "error": None,
                    "extractor": settings.extractor_mode if settings.extractor_mode == "mock" else settings.vision_model,
                    "processing_ms": int((time.perf_counter() - started) * 1000),
                    "updated_at": utcnow(),
                }
            },
        )
        await audit.log(None, "extraction_completed", invoice_id)
        if dup_matches:
            await audit.log(
                None,
                "duplicate_detected",
                invoice_id,
                {"match_count": len(dup_matches), "matches": [m["invoice_id"] for m in dup_matches]},
            )
    except Exception as e:
        logger.exception("Extraction failed for %s", invoice_id)
        await db.invoices.update_one(
            {"_id": _id}, {"$set": {"status": "failed", "error": str(e)[:500], "updated_at": utcnow()}}
        )
        await audit.log(None, "extraction_failed", invoice_id, {"error": str(e)[:500]})
