import csv
import io
import json

from app.config import settings
from tests.test_flow import client, login, make_user, upload  # noqa: F401  (reuse fixtures/helpers)


def setup(c):
    admin = login(c, settings.first_admin_email, settings.first_admin_password)
    return admin, make_user(c, admin, "rev@x.com", "reviewer"), make_user(c, admin, "up@x.com", "uploader")


def approved(c, reviewer, uploader, seed, **edit):
    inv = upload(c, uploader, seed)
    if edit:
        assert c.patch(f"/invoices/{inv}", json=edit, headers=reviewer).status_code == 200
    assert c.post(f"/invoices/{inv}/approve", json={}, headers=reviewer).status_code == 200
    return inv


def test_export_formats_and_status(client):
    c = client
    admin, reviewer, uploader = setup(c)
    a = approved(c, reviewer, uploader, 1)
    b = approved(c, reviewer, uploader, 2, vendor_name="=HYPERLINK(\"http://evil\")")

    # RBAC: uploader cannot export
    assert c.post("/export", json={}, headers=uploader).status_code == 403

    # QuickBooks-style: line items + tax row, US dates
    r = c.post("/export", json={"format": "quickbooks", "invoice_ids": [a], "mark_exported": False}, headers=reviewer)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0][0] == "*BillNo" and len(rows) == 1 + 3  # 2 items + Tax
    assert rows[1][2] == "11/28/2026" and rows[3][8] == "Tax"
    assert c.get(f"/invoices/{a}", headers=reviewer).json()["status"] == "approved"  # not marked

    # CSV with injection guard; default export = all approved, marks exported
    r = c.post("/export", json={"format": "csv"}, headers=reviewer)
    assert r.headers["x-exported-count"] == "2"
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert any(row["vendor_name"].startswith("'=") for row in rows)
    assert c.get(f"/invoices/{a}", headers=reviewer).json()["status"] == "exported"
    assert c.post("/export", json={"format": "csv"}, headers=reviewer).status_code == 404  # nothing left

    # JSON, re-export of exported by explicit id
    r = c.post("/export", json={"format": "json", "invoice_ids": [a, b]}, headers=reviewer)
    data = json.loads(r.content)
    assert len(data) == 2 and data[0]["data"]["total"] == 330.0

    # audit + exported invoices are locked
    actions = [x["action"] for x in c.get(f"/invoices/{a}/audit", headers=reviewer).json()]
    assert actions.count("invoice_exported") == 3
    assert c.patch(f"/invoices/{a}", json={"total": 1}, headers=reviewer).status_code == 409


def test_cannot_export_unapproved(client):
    c = client
    admin, reviewer, uploader = setup(c)
    pending = upload(c, uploader, 3)
    r = c.post("/export", json={"invoice_ids": [pending]}, headers=reviewer)
    assert r.status_code == 409
