"""End-to-end API test using an in-memory Mongo (mongomock-motor) and the mock extractor."""
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

from app import database
from app.config import settings


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "extractor_mode", "mock")
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))

    async def fake_connect():
        database._client = AsyncMongoMockClient()

    async def fake_disconnect():
        pass

    monkeypatch.setattr(database, "connect", fake_connect)
    monkeypatch.setattr(database, "disconnect", fake_disconnect)
    from app.main import app

    with TestClient(app) as c:
        yield c


def png(seed: int) -> bytes:
    img = np.full((600, 800, 3), 255, np.uint8)
    cv2.putText(img, f"Invoice {seed}", (50, 100 + seed), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
    return cv2.imencode(".png", img)[1].tobytes()


def login(c, email, pw):
    r = c.post("/auth/login", data={"username": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_user(c, admin, email, role):
    r = c.post("/users", json={"email": email, "password": "Password123", "role": role}, headers=admin)
    assert r.status_code == 201, r.text
    return login(c, email, "Password123")


def upload(c, headers, seed):
    r = c.post("/invoices/upload", files=[("files", (f"inv{seed}.png", png(seed), "image/png"))], headers=headers)
    assert r.status_code == 202, r.text
    res = r.json()["results"][0]
    assert "id" in res, res
    return res["id"]


def test_full_flow(client):
    c = client
    admin = login(c, settings.first_admin_email, settings.first_admin_password)
    reviewer = make_user(c, admin, "rev@x.com", "reviewer")
    uploader = make_user(c, admin, "up@x.com", "uploader")
    uploader2 = make_user(c, admin, "up2@x.com", "uploader")
    viewer = make_user(c, admin, "view@x.com", "viewer")

    # bad login / unauthenticated
    assert c.post("/auth/login", data={"username": "rev@x.com", "password": "nope"}).status_code == 401
    assert c.get("/invoices").status_code == 401

    # RBAC on uploads and users
    assert c.post("/users", json={"email": "z@x.com", "password": "Password123"}, headers=reviewer).status_code == 403
    r = c.post("/invoices/upload", files=[("files", ("a.png", png(1), "image/png"))], headers=viewer)
    assert r.status_code == 403
    r = c.post("/invoices/upload", files=[("files", ("a.exe", b"MZ", "application/octet-stream"))], headers=uploader)
    assert "Unsupported" in r.json()["results"][0]["error"]

    # upload -> background extraction -> needs_review with validation + confidence
    inv_id = upload(c, uploader, 1)
    inv = c.get(f"/invoices/{inv_id}", headers=uploader).json()
    assert inv["status"] == "needs_review", inv
    assert inv["extracted_data"]["total"] == 330.0
    codes = {i["code"] for i in inv["validation_errors"]}
    assert "LOW_CONFIDENCE" in codes  # mock due_date confidence is 0.55
    assert not [i for i in inv["validation_errors"] if i["severity"] == "error"]

    # exact duplicate file rejected
    r = c.post("/invoices/upload", files=[("files", ("again.png", png(1), "image/png"))], headers=uploader)
    assert r.json()["results"][0]["error"] == "Duplicate file"

    # visibility scoping
    assert c.get(f"/invoices/{inv_id}", headers=uploader2).status_code == 404
    assert c.get(f"/invoices/{inv_id}", headers=viewer).status_code == 200
    assert c.get("/invoices", headers=uploader2).json()["total"] == 0
    assert c.get("/invoices/stats", headers=reviewer).json()["counts"]["needs_review"] == 1

    # editing: uploader/viewer forbidden, reviewer allowed
    assert c.patch(f"/invoices/{inv_id}", json={"total": 1}, headers=uploader).status_code == 403
    assert c.patch(f"/invoices/{inv_id}", json={"total": 1}, headers=viewer).status_code == 403
    r = c.patch(f"/invoices/{inv_id}", json={"total": 999.0, "due_date": "2026-12-30"}, headers=reviewer)
    assert r.status_code == 200
    data = r.json()
    assert "TOTAL_MISMATCH" in {i["code"] for i in data["validation_errors"]}
    assert "LOW_CONFIDENCE" not in {i["code"] for i in data["validation_errors"]}  # edited fields -> 100%

    # approve blocked by errors, then fix and approve
    r = c.post(f"/invoices/{inv_id}/approve", json={}, headers=reviewer)
    assert r.status_code == 409 and r.json()["detail"]["errors"]
    assert c.patch(f"/invoices/{inv_id}", json={"total": 330.0}, headers=reviewer).status_code == 200
    r = c.post(f"/invoices/{inv_id}/approve", json={}, headers=reviewer)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert r.json()["reviewed_by_email"] == "rev@x.com"

    # state machine: no editing/approving approved invoices; reopen works
    assert c.patch(f"/invoices/{inv_id}", json={"total": 5}, headers=reviewer).status_code == 409
    assert c.post(f"/invoices/{inv_id}/approve", json={}, headers=reviewer).status_code == 409
    assert c.post(f"/invoices/{inv_id}/reopen", headers=reviewer).json()["status"] == "needs_review"

    # reject needs a reason; rejected invoices can be reopened
    assert c.post(f"/invoices/{inv_id}/reject", json={"reason": "x"}, headers=reviewer).status_code == 422
    r = c.post(f"/invoices/{inv_id}/reject", json={"reason": "Blurry scan"}, headers=reviewer)
    assert r.json()["status"] == "rejected" and r.json()["reject_reason"] == "Blurry scan"
    assert c.post(f"/invoices/{inv_id}/reopen", headers=reviewer).json()["status"] == "needs_review"

    # duplicate-invoice detection across invoices (same vendor + number)
    inv2 = upload(c, uploader, 2)
    num1 = c.get(f"/invoices/{inv_id}", headers=reviewer).json()["extracted_data"]["invoice_number"]
    r = c.patch(f"/invoices/{inv2}", json={"invoice_number": num1}, headers=reviewer)
    assert "DUPLICATE_INVOICE" in {i["code"] for i in r.json()["validation_errors"]}
    # force approve overrides errors
    r = c.post(f"/invoices/{inv2}/approve", json={"force": True}, headers=reviewer)
    assert r.status_code == 200

    # audit trail
    actions = [a["action"] for a in c.get(f"/invoices/{inv_id}/audit", headers=reviewer).json()]
    for expected in ("invoice_uploaded", "extraction_completed", "invoice_edited", "invoice_approved",
                     "invoice_reopened", "invoice_rejected"):
        assert expected in actions, actions
    audit = c.get(f"/invoices/{inv_id}/audit", headers=reviewer).json()
    assert any(a["user_email"] == "rev@x.com" for a in audit)

    # user management: admin cannot disable self; disabled users cannot log in
    me = c.get("/auth/me", headers=admin).json()
    assert c.patch(f"/users/{me['id']}", json={"is_active": False}, headers=admin).status_code == 400
    uid = [u for u in c.get("/users", headers=admin).json() if u["email"] == "view@x.com"][0]["id"]
    assert c.patch(f"/users/{uid}", json={"is_active": False}, headers=admin).status_code == 200
    assert c.post("/auth/login", data={"username": "view@x.com", "password": "Password123"}).status_code == 403
    assert c.get("/auth/me", headers=viewer).status_code == 401
