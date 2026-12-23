"""Isolamento tra aziende: un admin non puo' agire sui dati di un'altra.

Test unitari: route vere, database finto in memoria, nessun backend avviato.
"""

import copy
import os
import sys
from datetime import datetime
from types import SimpleNamespace

os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "powerleave_unit_tests")
os.environ.setdefault("SECRET_KEY", "unit-test-secret-not-used")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import routes.closures as closures  # noqa: E402
import routes.leave as leave  # noqa: E402

EMPLOYEE = {"user_id": "u_mario", "org_id": "org_a"}


class Collection:
    def __init__(self, *docs):
        self.docs = list(docs)

    def _find(self, flt):
        def ok(doc, key, want):
            return doc.get(key) in want["$in"] if isinstance(want, dict) else doc.get(key) == want
        return [d for d in self.docs if all(ok(d, k, v) for k, v in flt.items())]

    async def find_one(self, flt, *_):
        return next((dict(d) for d in self._find(flt)), None)

    async def update_one(self, flt, update, upsert=False):
        found = self._find(flt)[:1]
        for d in found:
            d.update(update.get("$set", {}))
            for k, n in update.get("$inc", {}).items():
                d[k] += n
        return SimpleNamespace(matched_count=len(found))

    async def delete_one(self, flt):
        found = self._find(flt)[:1]
        self.docs = [d for d in self.docs if d not in found]
        return SimpleNamespace(deleted_count=len(found))


@pytest.fixture
def db(monkeypatch):
    fake = SimpleNamespace(
        users=Collection({**EMPLOYEE, "name": "Mario", "email": "mario@example.com"}),
        leave_requests=Collection({"id": "r1", **EMPLOYEE, "user_name": "Mario", "leave_type_id": "ferie",
                                   "leave_type_name": "Ferie", "start_date": "2027-02-08", "end_date": "2027-02-09",
                                   "days": 2, "hours": 8, "status": "pending", "closure_id": "c1"}),
        leave_balances=Collection({"user_id": "u_mario", "leave_type_id": "ferie",
                                   "year": datetime.now().year, "used_days": 0}),
        leave_types=Collection({"id": "t_a", "org_id": "org_a", "name": "Smart", "is_custom": True},
                               {"id": "ferie", "org_id": "org_a", "name": "Ferie"}),
        closure_exceptions=Collection({"id": "e1", **EMPLOYEE, "closure_id": "c1", "status": "pending"}),
    )
    monkeypatch.setattr(leave, "db", fake)
    monkeypatch.setattr(closures, "db", fake)
    return fake


def admin_of(org_id):
    app = FastAPI()
    app.include_router(leave.router)
    app.include_router(closures.router)
    user = {"user_id": f"admin_{org_id}", "org_id": org_id, "role": "admin", "name": "Admin"}
    app.dependency_overrides[auth.get_current_user] = lambda: user
    return TestClient(app)


ACTIONS = [
    ("put", "/api/leave-requests/r1/review", {"status": "approved"}),
    ("put", "/api/leave-requests/r1/review", {"status": "rejected"}),
    ("put", "/api/closures/exceptions/e1/review", {"status": "approved"}),
    ("put", "/api/leave-types/t_a", {"name": "Altro"}),
    ("delete", "/api/leave-types/t_a", None),
]


@pytest.mark.parametrize("method,url,body", ACTIONS)
def test_admin_of_another_company_gets_404_and_changes_nothing(db, method, url, body):
    before = copy.deepcopy({k: v.docs for k, v in vars(db).items()})
    resp = admin_of("org_b").request(method, url, json=body)
    assert resp.status_code == 404
    assert {k: v.docs for k, v in vars(db).items()} == before


@pytest.mark.parametrize("method,url,body", ACTIONS)
def test_admin_of_same_company_can_act(db, method, url, body):
    assert admin_of("org_a").request(method, url, json=body).status_code == 200


def test_own_approval_updates_request_and_balance(db):
    admin_of("org_a").put("/api/leave-requests/r1/review", json={"status": "approved"})
    assert db.leave_requests.docs[0]["status"] == "approved"
    assert db.leave_balances.docs[0]["used_days"] == 2
