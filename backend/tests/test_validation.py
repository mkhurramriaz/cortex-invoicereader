import pytest
from mongomock_motor import AsyncMongoMockClient

from app import database
from app.services.validation import validate_invoice


@pytest.fixture(autouse=True)
def _db():
    database._client = AsyncMongoMockClient()


GOOD = {
    "vendor_name": "Acme", "invoice_number": "1", "invoice_date": "2026-01-10", "due_date": "2026-02-10",
    "currency": "USD", "subtotal": 100.0, "tax_total": 10.0, "total": 110.0,
    "line_items": [{"description": "a", "quantity": 2, "unit_price": 50, "amount": 100}],
}


async def codes(fields, conf=None):
    return {i["code"] for i in await validate_invoice(fields, conf)}


async def test_clean_invoice_has_no_issues():
    assert await codes(GOOD) == set()


async def test_missing_required():
    f = {**GOOD, "vendor_name": None, "total": None}
    assert "MISSING_REQUIRED" in await codes(f)


async def test_dates():
    assert "INVALID_DATE" in await codes({**GOOD, "invoice_date": "10/01/2026"})
    assert "DUE_BEFORE_INVOICE" in await codes({**GOOD, "due_date": "2025-01-01"})


async def test_math():
    assert "TOTAL_MISMATCH" in await codes({**GOOD, "total": 120.0})
    assert "ITEMS_SUBTOTAL_MISMATCH" in await codes({**GOOD, "subtotal": 90.0, "total": 100.0})
    bad = {**GOOD, "line_items": [{"description": "a", "quantity": 3, "unit_price": 50, "amount": 100}]}
    assert "LINE_ITEM_MATH" in await codes(bad)


async def test_low_confidence_only_when_value_present():
    c = await codes(GOOD, {"vendor_name": 0.4, "po_number": 0.1})
    assert c == {"LOW_CONFIDENCE"}
