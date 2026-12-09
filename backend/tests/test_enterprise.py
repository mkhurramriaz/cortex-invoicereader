"""Enterprise features test suite: signup/approval, RBAC, vendors, duplicates, audit, settings, analytics."""
import copy
import re
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from bson import ObjectId
from fastapi.testclient import TestClient
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app import database
from app.config import settings


# Minimal pure-Python async Mongo stub fallback if mongomock-motor is not installed
class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)
        self._pos = 0

    def sort(self, key, direction=1):
        self._docs.sort(key=lambda d: (d.get(key) is not None, d.get(key)), reverse=(direction == -1))
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    async def to_list(self, length=None):
        items = self._docs[:length] if length is not None else self._docs
        return [copy.deepcopy(d) for d in items]

    def __aiter__(self):
        self._pos = 0
        return self

    async def __anext__(self):
        if self._pos >= len(self._docs):
            raise StopAsyncIteration
        item = copy.deepcopy(self._docs[self._pos])
        self._pos += 1
        return item


def _get_nested(doc, path):
    cur = doc
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _match(doc, query):
    if not query:
        return True
    for k, v in query.items():
        if k == "$or":
            if not any(_match(doc, sub) for sub in v):
                return False
            continue
        if k == "$and":
            if not all(_match(doc, sub) for sub in v):
                return False
            continue
        val = _get_nested(doc, k)
        if isinstance(v, dict):
            for op, arg in v.items():
                if op == "$ne" and val == arg:
                    return False
                elif op == "$in" and val not in arg:
                    return False
                elif op == "$nin" and val in arg:
                    return False
                elif op == "$gte" and (val is None or val < arg):
                    return False
                elif op == "$lte" and (val is None or val > arg):
                    return False
                elif op == "$exists" and ((_get_nested(doc, k) is not None) != arg):
                    return False
                elif op == "$regex":
                    flags = re.IGNORECASE if "i" in v.get("$options", "") else 0
                    if val is None or not re.search(arg, str(val), flags):
                        return False
        else:
            if val != v:
                return False
    return True


def _apply_update(doc, update):
    if "$set" in update:
        for k, v in update["$set"].items():
            doc[k] = copy.deepcopy(v)
    if "$unset" in update:
        for k in update["$unset"]:
            doc.pop(k, None)
    if "$inc" in update:
        for k, v in update["$inc"].items():
            doc[k] = (doc.get(k) or 0) + v


class _Collection:
    def __init__(self, unique_keys=()):
        self.docs = []
        self.unique_keys = list(unique_keys)

    async def create_index(self, *_a, **_kw):
        return None

    def _project(self, doc, proj):
        if not proj:
            return copy.deepcopy(doc)
        out = {"_id": doc["_id"]}
        for k, inc in proj.items():
            if inc and k in doc:
                out[k] = copy.deepcopy(doc[k])
            elif inc and "." in k:
                root = k.split(".")[0]
                if root in doc:
                    out[root] = copy.deepcopy(doc[root])
        return out

    async def find_one(self, query=None, proj=None):
        for d in self.docs:
            if _match(d, query):
                return self._project(d, proj)
        return None

    def find(self, query=None, proj=None):
        matched = [self._project(d, proj) for d in self.docs if _match(d, query)]
        return _Cursor(matched)

    async def insert_one(self, doc):
        d = copy.deepcopy(doc)
        d.setdefault("_id", ObjectId())
        for uk in self.unique_keys:
            if uk in d and any(x.get(uk) == d[uk] for x in self.docs):
                raise DuplicateKeyError(f"Duplicate {uk}")
        self.docs.append(d)
        return SimpleNamespace(inserted_id=d["_id"])

    async def update_one(self, query, update, upsert=False):
        for d in self.docs:
            if _match(d, query):
                _apply_update(d, update)
                return SimpleNamespace(matched_count=1)
        if upsert:
            d = {"_id": query.get("_id", ObjectId())}
            if "$setOnInsert" in update:
                d.update(copy.deepcopy(update["$setOnInsert"]))
            _apply_update(d, update)
            self.docs.append(d)
            return SimpleNamespace(matched_count=1)
        return SimpleNamespace(matched_count=0)

    async def update_many(self, query, update):
        cnt = 0
        for d in self.docs:
            if _match(d, query):
                _apply_update(d, update)
                cnt += 1
        return SimpleNamespace(matched_count=cnt)

    async def find_one_and_update(self, query, update, return_document=ReturnDocument.AFTER):
        for d in self.docs:
            if _match(d, query):
                before = copy.deepcopy(d)
                _apply_update(d, update)
                return copy.deepcopy(d) if return_document == ReturnDocument.AFTER else before
        return None

    async def count_documents(self, query=None):
        return sum(1 for d in self.docs if _match(d, query))

    async def distinct(self, key):
        return list({d[key] for d in self.docs if key in d})

    def aggregate(self, pipeline):
        rows = list(self.docs)
        for stage in pipeline:
            if "$match" in stage:
                rows = [r for r in rows if _match(r, stage["$match"])]
            elif "$group" in stage:
                gid = stage["$group"]["_id"].lstrip("$")
                groups = {}
                for r in rows:
                    k = r.get(gid)
                    groups[k] = groups.get(k, 0) + 1
                rows = [{"_id": k, "n": v} for k, v in groups.items()]
        return _Cursor(rows)


class _FakeDB:
    def __init__(self):
        self.users = _Collection(unique_keys=("email",))
        self.invoices = _Collection()
        self.vendors = _Collection(unique_keys=("normalized_name",))
        self.audit_logs = _Collection()
        self.settings = _Collection(unique_keys=("_id",))


class _FakeClient:
    def __init__(self):
        self._db = _FakeDB()

    def __getitem__(self, _name):
        return self._db

    def close(self):
        pass


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "extractor_mode", "mock")
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))

    try:
        from mongomock_motor import AsyncMongoMockClient
        fake = AsyncMongoMockClient()
    except ImportError:
        fake = _FakeClient()

    async def fake_connect():
        database._client = fake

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


def test_signup_approval_rbac_and_last_admin(client):
    c = client
    admin = login(c, settings.first_admin_email, settings.first_admin_password)

    # 1. Public signup rejects admin role
    r = c.post("/auth/signup", json={
        "email": "bad@x.com", "password": "Password1", "confirm_password": "Password1", "requested_role": "admin"
    })
    assert r.status_code == 422

    # 2. Signup creates pending user, blocks login until approved
    r = c.post("/auth/signup", json={
        "email": "newrev@x.com", "full_name": "New Rev", "password": "Password1", "confirm_password": "Password1", "requested_role": "reviewer"
    })
    assert r.status_code == 201
    assert r.json()["user"]["status"] == "pending"
    assert c.post("/auth/login", data={"username": "newrev@x.com", "password": "Password1"}).status_code == 403

    # Duplicate email blocked
    assert c.post("/auth/signup", json={
        "email": "newrev@x.com", "password": "Password1", "confirm_password": "Password1", "requested_role": "viewer"
    }).status_code == 409

    # 3. Admin approves and assigns role
    pending = [u for u in c.get("/users?status=pending", headers=admin).json() if u["email"] == "newrev@x.com"]
    assert len(pending) == 1
    r = c.post(f"/users/{pending[0]['id']}/approve", json={"role": "reviewer"}, headers=admin)
    assert r.status_code == 200 and r.json()["status"] == "active"

    rev_hdr = login(c, "newrev@x.com", "Password1")

    # 4. Signup + reject flow
    c.post("/auth/signup", json={
        "email": "rej@x.com", "password": "Password1", "confirm_password": "Password1", "requested_role": "uploader"
    })
    rej_u = [u for u in c.get("/users?status=pending", headers=admin).json() if u["email"] == "rej@x.com"][0]
    assert c.post(f"/users/{rej_u['id']}/reject", json={"reason": "Not authorized"}, headers=admin).status_code == 200
    assert c.post("/auth/login", data={"username": "rej@x.com", "password": "Password1"}).status_code == 403

    # 5. Last active admin protection & self-change protection
    me = c.get("/auth/me", headers=admin).json()
    assert c.patch(f"/users/{me['id']}", json={"role": "viewer"}, headers=admin).status_code == 400
    assert c.patch(f"/users/{me['id']}", json={"is_active": False}, headers=admin).status_code == 400

    # Create second admin, ensure first admin still cannot change own role, but can demote second admin while 2 exist
    u2 = c.post("/users", json={"email": "admin2@x.com", "password": "Password1", "role": "admin"}, headers=admin).json()
    assert c.patch(f"/users/{u2['id']}", json={"role": "viewer"}, headers=admin).status_code == 200

    # 6. RBAC checks for reviewer vs uploader vs viewer
    up_u = c.post("/users", json={"email": "up@x.com", "password": "Password1", "role": "uploader"}, headers=admin).json()
    vw_u = c.post("/users", json={"email": "vw@x.com", "password": "Password1", "role": "viewer"}, headers=admin).json()
    up_hdr = login(c, "up@x.com", "Password1")
    vw_hdr = login(c, "vw@x.com", "Password1")

    assert c.get("/users", headers=rev_hdr).status_code == 403
    assert c.patch("/settings/organization", json={"org_name": "X"}, headers=rev_hdr).status_code == 403
    assert c.get("/audit", headers=up_hdr).status_code == 403
    assert c.get("/audit", headers=vw_hdr).status_code == 403
    assert c.get("/audit", headers=rev_hdr).status_code == 200
    assert c.get("/audit/export", headers=rev_hdr).status_code == 403
    assert c.get("/audit/export", headers=admin).status_code == 200
    assert c.get("/vendors", headers=vw_hdr).status_code == 200
    assert c.post("/vendors", json={"name": "Test"}, headers=vw_hdr).status_code == 403
    assert up_u["id"] and vw_u["id"]


def test_vendors_duplicates_analytics_and_settings(client):
    c = client
    admin = login(c, settings.first_admin_email, settings.first_admin_password)

    # 1. Upload two invoices -> mock extraction creates vendor once without duplicates
    r1 = c.post("/invoices/upload", files=[("files", ("inv1.png", png(1), "image/png"))], headers=admin)
    r2 = c.post("/invoices/upload", files=[("files", ("inv2.png", png(2), "image/png"))], headers=admin)
    id1 = r1.json()["results"][0]["id"]
    id2 = r2.json()["results"][0]["id"]

    inv1 = c.get(f"/invoices/{id1}", headers=admin).json()
    inv2 = c.get(f"/invoices/{id2}", headers=admin).json()
    assert inv1["vendor_id"] and inv1["vendor_id"] == inv2["vendor_id"]

    # Possible or strong duplicate flagged on inv2
    assert len(inv2["duplicate_matches"]) >= 1
    assert inv2["duplicate_status"] == "suspected"

    # Approval blocked by duplicate warning unless forced or dismissed
    assert c.post(f"/invoices/{id2}/approve", json={"force": False}, headers=admin).status_code == 409

    # Change invoice number so strong DUPLICATE_INVOICE error isn't active (still possible dup by amount+date)
    c.patch(f"/invoices/{id2}", json={"invoice_number": "UNIQUE-999"}, headers=admin)
    # Dismiss possible duplicate -> approve succeeds
    assert c.post(f"/invoices/{id2}/duplicate-review", json={"decision": "dismissed", "note": "Valid second bill"}, headers=admin).status_code == 200
    assert c.post(f"/invoices/{id2}/approve", json={"force": False}, headers=admin).status_code == 200

    # Different vendor with same invoice_number must NOT be flagged duplicate
    r3 = c.post("/invoices/upload", files=[("files", ("inv3.png", png(3), "image/png"))], headers=admin)
    id3 = r3.json()["results"][0]["id"]
    p3 = c.patch(f"/invoices/{id3}", json={"vendor_name": "Other Co", "invoice_number": inv1["extracted_data"]["invoice_number"]}, headers=admin).json()
    assert p3["duplicate_matches"] == []

    # Vendor name normalization prevents duplicate vendors on spacing/casing
    p4 = c.patch(f"/invoices/{id3}", json={"vendor_name": "  other   co.  "}, headers=admin).json()
    vendors = c.get("/vendors", headers=admin).json()["items"]
    other_vendors = [v for v in vendors if "other" in v["name"].lower()]
    assert len(other_vendors) == 1

    # Editing vendor profile does NOT rewrite historical invoice extracted_data
    vid = inv1["vendor_id"]
    orig_vendor_name = inv1["extracted_data"]["vendor_name"]
    c.patch(f"/vendors/{vid}", json={"name": "Renamed Vendor LLC"}, headers=admin)
    inv1_after = c.get(f"/invoices/{id1}", headers=admin).json()
    assert inv1_after["extracted_data"]["vendor_name"] == orig_vendor_name

    # 2. Analytics dashboard uses live DB data
    dash = c.get("/analytics/dashboard", headers=admin).json()
    assert dash["summary"]["total_invoices"] == 3
    assert dash["summary"]["approved_invoices"] == 1
    assert dash["summary"]["total_vendors"] >= 2

    # 3. Organization settings + logo upload + password change invalidating old token
    assert c.patch("/settings/organization", json={"org_name": "Acme Finance Ops"}, headers=admin).status_code == 200
    assert c.get("/settings/public").json()["org_name"] == "Acme Finance Ops"

    logo_bytes = png(9)
    assert c.post("/settings/organization/logo", files={"file": ("logo.png", logo_bytes, "image/png")}, headers=admin).status_code == 200
    assert c.get("/settings/organization/logo").status_code == 200
    assert c.delete("/settings/organization/logo", headers=admin).status_code == 200

    pw_res = c.post("/auth/change-password", json={
        "current_password": settings.first_admin_password,
        "new_password": "NewPassword99",
        "confirm_password": "NewPassword99",
    }, headers=admin)
    assert pw_res.status_code == 200
    # Old token invalidated
    assert c.get("/auth/me", headers=admin).status_code == 401
    # New token works
    new_hdr = {"Authorization": f"Bearer {pw_res.json()['access_token']}"}
    assert c.get("/auth/me", headers=new_hdr).status_code == 200

    # Audit trail recorded password change without exposing password
    logs = c.get("/audit?action=password_changed", headers=new_hdr).json()["items"]
    assert len(logs) >= 1
    assert "NewPassword99" not in str(logs)
