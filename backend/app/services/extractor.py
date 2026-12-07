
"""Invoice extraction using Groq vision or mock mode."""

import base64
import hashlib
import json
import re
import io

import fitz
from PIL import Image
from groq import AsyncGroq

from ..config import settings


SYSTEM_PROMPT = """You are an expert invoice data extraction engine.
Extract data from the supplied invoice, bill or scanned form and return ONLY a JSON object, no prose, no markdown.

Schema:
{
  "fields": {
    "vendor_name": string|null,
    "vendor_address": string|null,
    "vendor_tax_id": string|null,
    "customer_name": string|null,
    "invoice_number": string|null,
    "po_number": string|null,
    "invoice_date": "YYYY-MM-DD"|null,
    "due_date": "YYYY-MM-DD"|null,
    "currency": "ISO 4217 code, e.g. USD"|null,
    "payment_terms": string|null,
    "subtotal": number|null,
    "tax_total": number|null,
    "total": number|null,
    "line_items": [
      {"description": string, "quantity": number|null, "unit_price": number|null, "amount": number|null}
    ]
  },
  "confidence": {
    "<each top-level field name>": number between 0 and 1
  }
}

Rules:
- Use null when a value is missing or unreadable. Never guess or invent values.
- Numbers must be plain numbers (no currency symbols or thousands separators).
- Dates must be ISO format YYYY-MM-DD.
- Confidence reflects how legible and certain each field is.
- Include every line item in order. Use [] if there are none.
"""


NUMERIC_FIELDS = ["subtotal", "tax_total", "total"]

TEXT_FIELDS = [
    "vendor_name",
    "vendor_address",
    "vendor_tax_id",
    "customer_name",
    "invoice_number",
    "po_number",
    "invoice_date",
    "due_date",
    "currency",
    "payment_terms",
]


def _num(v):
    if v is None or v == "":
        return None

    if isinstance(v, (int, float)):
        return float(v)

    s = re.sub(r"[^\d.,\-]", "", str(v))

    if "," in s and "." in s:
        s = (
            s.replace(".", "").replace(",", ".")
            if s.rfind(",") > s.rfind(".")
            else s.replace(",", "")
        )
    elif "," in s:
        s = (
            s.replace(",", ".")
            if re.search(r",\d{1,2}$", s)
            else s.replace(",", "")
        )

    try:
        return float(s)
    except ValueError:
        return None


def _parse_json(text: str) -> dict:
    text = text.strip()
    start, end = text.find("{"), text.rfind("}")

    if start == -1 or end == -1:
        raise ValueError("Model did not return JSON")

    return json.loads(text[start:end + 1])


def _normalize(raw: dict) -> dict:
    fields_in = raw.get("fields", raw)
    conf_in = raw.get("confidence", {}) or {}

    fields = {
        k: str(fields_in[k]).strip() or None
        if fields_in.get(k) is not None
        else None
        for k in TEXT_FIELDS
    }

    for k in NUMERIC_FIELDS:
        fields[k] = _num(fields_in.get(k))

    if fields["currency"]:
        fields["currency"] = fields["currency"].upper()[:3]

    items = []

    for it in fields_in.get("line_items") or []:
        items.append({
            "description": str(it.get("description") or "").strip(),
            "quantity": _num(it.get("quantity")),
            "unit_price": _num(it.get("unit_price")),
            "amount": _num(it.get("amount")),
        })

    fields["line_items"] = items

    confidences = {}

    for k in fields:
        try:
            confidences[k] = max(
                0.0,
                min(1.0, float(conf_in.get(k, 0.75)))
            )
        except (TypeError, ValueError):
            confidences[k] = 0.75

    return {
        "fields": fields,
        "confidences": confidences
    }


def _prepare_images(data: bytes, media_type: str) -> list:
    """Convert uploaded invoice into JPEG images for Groq vision."""

    images = []

    if media_type == "application/pdf":
        document = fitz.open(stream=data, filetype="pdf")

        if len(document) == 0:
            raise ValueError("Uploaded PDF contains no pages")

        # Groq vision currently supports up to 3 images per request.
        for page_number in range(min(len(document), 3)):
            page = document.load_page(page_number)
            pix = page.get_pixmap(
                matrix=fitz.Matrix(1.5, 1.5),
                alpha=False
            )

            image_bytes = pix.tobytes("jpeg")
            images.append(image_bytes)

        document.close()

    elif media_type.startswith("image/"):
        image = Image.open(io.BytesIO(data)).convert("RGB")

        output = io.BytesIO()
        image.save(output, format="JPEG", quality=85)
        images.append(output.getvalue())

    else:
        raise ValueError(
            f"Unsupported invoice file type: {media_type}"
        )

    return images


async def _extract_vision(data: bytes, media_type: str) -> dict:
    if not settings.groq_api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Configure it in backend/.env "
            "or use EXTRACTOR_MODE=mock."
        )

    client = AsyncGroq(
        api_key=settings.groq_api_key
    )

    images = _prepare_images(data, media_type)

    content = [
        {
            "type": "text",
            "text": (
                "Extract this invoice as JSON following the schema. "
                "Read all visible invoice details carefully."
            )
        }
    ]

    for image_bytes in images:
        b64 = base64.b64encode(image_bytes).decode("utf-8")

        content.append({
            "type": "image_url",
            "image_url": {
                "url": f"data:image/jpeg;base64,{b64}"
            }
        })

    response = await client.chat.completions.create(
        model=settings.vision_model,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": content
            }
        ],
        response_format={"type": "json_object"},
        max_completion_tokens=4096,
        temperature=0.2
    )

    result = response.choices[0].message.content

    if not result:
        raise ValueError("Groq returned an empty response")

    return _normalize(_parse_json(result))


async def _extract_mock(_data: bytes, _media_type: str) -> dict:
    tag = hashlib.md5(_data).hexdigest()[:4].upper()

    return _normalize({
        "fields": {
            "vendor_name": "Acme Supplies Ltd",
            "vendor_address": "12 Market Road, Lahore",
            "invoice_number": f"INV-2026-{tag}",
            "invoice_date": "2026-11-28",
            "due_date": "2026-12-28",
            "currency": "USD",
            "subtotal": 300.0,
            "tax_total": 30.0,
            "total": 330.0,
            "line_items": [
                {
                    "description": "Widget A",
                    "quantity": 10,
                    "unit_price": 20,
                    "amount": 200
                },
                {
                    "description": "Widget B",
                    "quantity": 5,
                    "unit_price": 20,
                    "amount": 100
                }
            ]
        },
        "confidence": {
            "vendor_name": 0.95,
            "invoice_number": 0.9,
            "total": 0.97,
            "due_date": 0.55
        }
    })


async def extract_invoice(data: bytes, media_type: str) -> dict:
    """Returns {"fields": {...}, "confidences": {...}}"""

    if settings.extractor_mode == "mock":
        return await _extract_mock(data, media_type)

    return await _extract_vision(data, media_type)

# """Invoice field extraction. Vision LLM (Claude) primary, mock mode for frontend dev."""
# import base64
# import hashlib
# import json
# import re

# from ..config import settings

# SYSTEM_PROMPT = """You are an expert invoice data extraction engine.
# Extract data from the supplied invoice, bill or scanned form and return ONLY a JSON object, no prose, no markdown.

# Schema:
# {
#   "fields": {
#     "vendor_name": string|null,
#     "vendor_address": string|null,
#     "vendor_tax_id": string|null,
#     "customer_name": string|null,
#     "invoice_number": string|null,
#     "po_number": string|null,
#     "invoice_date": "YYYY-MM-DD"|null,
#     "due_date": "YYYY-MM-DD"|null,
#     "currency": "ISO 4217 code, e.g. USD"|null,
#     "payment_terms": string|null,
#     "subtotal": number|null,
#     "tax_total": number|null,
#     "total": number|null,
#     "line_items": [
#       {"description": string, "quantity": number|null, "unit_price": number|null, "amount": number|null}
#     ]
#   },
#   "confidence": {
#     "<each top-level field name>": number between 0 and 1
#   }
# }

# Rules:
# - Use null when a value is missing or unreadable. Never guess or invent values.
# - Numbers must be plain numbers (no currency symbols or thousands separators).
# - Dates must be ISO format YYYY-MM-DD.
# - confidence reflects how legible and certain each field is; use low values for blurry, ambiguous or inferred fields.
# - Include every line item in order. Use [] if there are none."""

# NUMERIC_FIELDS = ["subtotal", "tax_total", "total"]
# TEXT_FIELDS = [
#     "vendor_name", "vendor_address", "vendor_tax_id", "customer_name", "invoice_number",
#     "po_number", "invoice_date", "due_date", "currency", "payment_terms",
# ]


# def _num(v):
#     if v is None or v == "":
#         return None
#     if isinstance(v, (int, float)):
#         return float(v)
#     s = re.sub(r"[^\d.,\-]", "", str(v))
#     if "," in s and "." in s:
#         s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
#     elif "," in s:
#         s = s.replace(",", ".") if re.search(r",\d{1,2}$", s) else s.replace(",", "")
#     try:
#         return float(s)
#     except ValueError:
#         return None


# def _parse_json(text: str) -> dict:
#     text = text.strip()
#     start, end = text.find("{"), text.rfind("}")
#     if start == -1 or end == -1:
#         raise ValueError("Model did not return JSON")
#     return json.loads(text[start : end + 1])


# def _normalize(raw: dict) -> dict:
#     fields_in = raw.get("fields", raw)
#     conf_in = raw.get("confidence", {}) or {}

#     fields = {k: (str(fields_in[k]).strip() or None) if fields_in.get(k) is not None else None for k in TEXT_FIELDS}
#     for k in NUMERIC_FIELDS:
#         fields[k] = _num(fields_in.get(k))
#     if fields["currency"]:
#         fields["currency"] = fields["currency"].upper()[:3]

#     items = []
#     for it in fields_in.get("line_items") or []:
#         items.append(
#             {
#                 "description": str(it.get("description") or "").strip(),
#                 "quantity": _num(it.get("quantity")),
#                 "unit_price": _num(it.get("unit_price")),
#                 "amount": _num(it.get("amount")),
#             }
#         )
#     fields["line_items"] = items

#     confidences = {}
#     for k in fields:
#         try:
#             confidences[k] = max(0.0, min(1.0, float(conf_in.get(k, 0.75))))
#         except (TypeError, ValueError):
#             confidences[k] = 0.75
#     return {"fields": fields, "confidences": confidences}


# async def _extract_vision(data: bytes, media_type: str) -> dict:
#     if not settings.anthropic_api_key:
#         raise RuntimeError("ANTHROPIC_API_KEY is not set (or use EXTRACTOR_MODE=mock)")
#     from anthropic import AsyncAnthropic

#     client = AsyncAnthropic(api_key=settings.anthropic_api_key)
#     b64 = base64.standard_b64encode(data).decode()
#     block_type = "document" if media_type == "application/pdf" else "image"
#     content = [
#         {"type": block_type, "source": {"type": "base64", "media_type": media_type, "data": b64}},
#         {"type": "text", "text": "Extract this invoice as JSON following the schema."},
#     ]
#     resp = await client.messages.create(
#         model=settings.vision_model,
#         max_tokens=4096,
#         system=SYSTEM_PROMPT,
#         messages=[{"role": "user", "content": content}],
#     )
#     text = "".join(b.text for b in resp.content if b.type == "text")
#     return _normalize(_parse_json(text))


# async def _extract_mock(_data: bytes, _media_type: str) -> dict:
#     tag = hashlib.md5(_data).hexdigest()[:4].upper()
#     return _normalize(
#         {
#             "fields": {
#                 "vendor_name": "Acme Supplies Ltd",
#                 "vendor_address": "12 Market Road, Lahore",
#                 "invoice_number": f"INV-2026-{tag}",
#                 "invoice_date": "2026-11-28",
#                 "due_date": "2026-12-28",
#                 "currency": "USD",
#                 "subtotal": 300.0,
#                 "tax_total": 30.0,
#                 "total": 330.0,
#                 "line_items": [
#                     {"description": "Widget A", "quantity": 10, "unit_price": 20, "amount": 200},
#                     {"description": "Widget B", "quantity": 5, "unit_price": 20, "amount": 100},
#                 ],
#             },
#             "confidence": {"vendor_name": 0.95, "invoice_number": 0.9, "total": 0.97, "due_date": 0.55},
#         }
#     )


# async def extract_invoice(data: bytes, media_type: str) -> dict:
#     """Returns {"fields": {...}, "confidences": {...}}"""
#     if settings.extractor_mode == "mock":
#         return await _extract_mock(data, media_type)
#     return await _extract_vision(data, media_type)
