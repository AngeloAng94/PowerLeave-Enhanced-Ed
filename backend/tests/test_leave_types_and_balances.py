"""Tipi di assenza per azienda, migrazione dai tipi globali e saldi nelle approvazioni.

Test unitari: route e migrazione vere, database finto in memoria.
"""

import asyncio
import copy
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "powerleave_unit_tests")
os.environ.setdefault("SECRET_KEY", "unit-test-secret-not-used")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from pymongo.errors import BulkWriteError, DuplicateKeyError  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import database  # noqa: E402
import routes.ai as ai_routes  # noqa: E402
import routes.auth as auth_routes  # noqa: E402
import routes.leave as leave  # noqa: E402
import routes.stats as stats_routes  # noqa: E402
import seed  # noqa: E402
from rate_limit import limiter  # noqa: E402

YEAR = datetime.now(timezone.utc).year
IDS = {"ferie", "permesso", "malattia", "maternita"}


class Cursor:
    def __init__(self, docs):
        self.docs = copy.deepcopy(docs)

    def skip(self, n):
        return Cursor(self.docs[n:])

    def sort(self, keys, direction=None):
        keys = keys if isinstance(keys, list) else [(keys, direction)]
        docs = self.docs
        for key, direction in reversed(keys):
            docs = sorted(docs, key=lambda d: d[key], reverse=direction < 0)
        return Cursor(docs)

    async def to_list(self, n):
        return self.docs[:n]

    async def __aiter__(self):
        for d in self.docs:
            yield d


class Collection:
    def __init__(self, *docs):
        self.docs = []
        for d in docs:
            self._add(d)

    def _add(self, doc):
        doc = {"_id": uuid.uuid4().hex, **doc}
        if any(d["_id"] == doc["_id"] for d in self.docs):
            raise DuplicateKeyError("E11000")
        self.docs.append(doc)

    def _find(self, flt):
        def ok(doc, key, want):
            if key == "$or":
                return any(all(ok(doc, k, v) for k, v in alt.items()) for alt in want)
            if isinstance(want, dict):
                if "$in" in want:
                    return doc.get(key) in want["$in"]
                if "$gt" in want:
                    return doc.get(key) > want["$gt"]
                return bool(re.match(want["$regex"], doc.get(key, ""))) if "$regex" in want else (
                    want.get("$lte", "9") >= doc.get(key, "") >= want.get("$gte", ""))
            return doc.get(key) == want
        return [d for d in self.docs if all(ok(d, k, v) for k, v in flt.items())]

    def find(self, flt, *_):
        return Cursor([{k: v for k, v in d.items() if k != "_id"} | ({"_id": d["_id"]} if not _ else {})
                       for d in self._find(flt)])

    async def find_one(self, flt, *_):
        return next((dict(d) for d in self._find(flt)), None)

    async def distinct(self, key, flt=None):
        return list({d[key]: 1 for d in self._find(flt or {})})

    async def insert_one(self, doc):
        self._add(doc)

    async def insert_many(self, docs, ordered=True):
        errors = []
        for doc in docs:
            try:
                self._add(doc)
            except DuplicateKeyError:
                errors.append({"code": 11000})
        if errors:
            raise BulkWriteError({"writeErrors": errors})

    async def count_documents(self, flt):
        return len(self._find(flt))

    async def update_one(self, flt, update, upsert=False):
        found = self._find(flt)[:1]
        for d in found:
            d.update(copy.deepcopy(update.get("$set", {})))
            for k, n in update.get("$inc", {}).items():
                d[k] = d.get(k, 0) + n
        if not found and upsert:
            self._add({**flt, **update.get("$setOnInsert", {}), **update.get("$set", {}), **update.get("$inc", {})})
        return SimpleNamespace(matched_count=len(found))

    async def update_many(self, flt, update):
        for d in self._find(flt):
            d.update(copy.deepcopy(update["$set"]))


def global_types():
    names = {"ferie": "Ferie", "permesso": "Permesso", "malattia": "Malattia", "maternita": "Maternità/Paternità"}
    return [{"id": i, "name": n, "color": "#111111", "days_per_year": 26, "org_id": None} for i, n in names.items()]


@pytest.fixture
def db(monkeypatch):
    fake = SimpleNamespace(
        organizations=Collection({"org_id": "org_a"}, {"org_id": "org_b"}),
        users=Collection({"user_id": "u_mario", "org_id": "org_a", "name": "Mario", "email": "mario@example.com"}),
        leave_types=Collection(*global_types()),
        leave_requests=Collection(),
        company_closures=Collection(),
        balance_adjustments=Collection(),
        leave_balances=Collection(*[
            {"user_id": "u_mario", "org_id": "org_a", "leave_type_id": "ferie", "year": y,
             "total_days": 26, "used_days": 0} for y in (YEAR - 1, YEAR)]),
    )
    for module in (database, seed, leave, auth_routes, ai_routes, stats_routes):
        monkeypatch.setattr(module, "db", fake)
    return fake


def client(org_id="org_a", role="admin"):
    app = FastAPI()
    app.state.limiter = limiter
    for module in (leave, auth_routes, ai_routes, stats_routes):
        app.include_router(module.router)
    user = {"user_id": f"{role}_{org_id}", "org_id": org_id, "role": role, "name": "Test"}
    app.dependency_overrides[auth.get_current_user] = lambda: user
    return TestClient(app)


def migrate():
    asyncio.run(seed.migrate_global_leave_types())


def types_of(org_id):
    return {t["id"]: t for t in client(org_id).get("/api/leave-types").json()}


# ------------------------------------------------------- tipi per azienda
def test_editing_own_type_leaves_other_company_unchanged(db):
    if hasattr(seed, "migrate_global_leave_types"):  # sul codice precedente si verifica il difetto
        migrate()
    before = types_of("org_b")
    resp = client("org_a").put("/api/leave-types/ferie", json={"name": "Vacanze", "days_per_year": 30, "color": "#000000"})
    assert resp.status_code == 200
    assert types_of("org_b") == before
    mine = types_of("org_a")["ferie"]
    assert (mine["name"], mine["days_per_year"], mine["color"]) == ("Vacanze", 30, "#000000")


def test_new_company_gets_its_own_copy_at_registration(db):
    # nessun tipo globale: come un database nuovo o gia' migrato
    db.leave_types.docs.clear()
    resp = client().post("/api/auth/register", json={
        "email": "nuova@example.com", "name": "Nuova", "password": "PasswordProva1", "organization_name": "Nuova"})
    assert resp.status_code == 200
    org_id = resp.json()["org_id"]
    copies = db.leave_types._find({"org_id": org_id})
    assert {t["id"] for t in copies} == IDS and len(copies) == 4
    balances = db.leave_balances._find({"user_id": resp.json()["user_id"]})
    assert {b["leave_type_id"]: b["total_days"] for b in balances} == {
        "ferie": 26, "permesso": 32, "malattia": 180, "maternita": 150}
    assert set(types_of(org_id)) == IDS


def test_new_company_is_not_affected_by_edits_of_others(db):
    migrate()
    client("org_a").put("/api/leave-types/ferie", json={"name": "Vacanze"})
    org_id = client().post("/api/auth/register", json={
        "email": "altra@example.com", "name": "Altra", "password": "PasswordProva1"}).json()["org_id"]
    assert types_of(org_id)["ferie"]["name"] == "Ferie"


def test_balances_and_requests_use_the_company_type(db):
    migrate()
    client("org_b").put("/api/leave-types/ferie", json={"name": "Nome di B"})
    client("org_a").put("/api/leave-types/ferie", json={"name": "Vacanze"})
    row = client("org_a").get("/api/leave-balances").json()[0]
    assert row["leave_type_name"] == "Vacanze"


def test_ai_suggestion_sees_only_own_types(db, monkeypatch):
    migrate()
    client("org_b").post("/api/leave-types", json={"name": "Segreto di B"})
    seen = []

    async def fake_suggest(_notes, types):
        seen.extend(t["name"] for t in types)
    monkeypatch.setattr(ai_routes, "is_ai_enabled", lambda: True)
    monkeypatch.setattr(ai_routes, "suggest_leave_type", fake_suggest)
    client("org_a").post("/api/ai/suggest-leave-type", json={"notes": "vado al mare"})
    assert len(seen) == 4 and "Segreto di B" not in seen


# ------------------------------------------------------------- migrazione
def test_migration_copies_current_values_and_keeps_data(db):
    db.leave_types._find({"id": "ferie"})[0].update(name="Ferie e ROL", days_per_year=28)
    db.leave_types._add({"id": "uuid-1", "name": "Smart", "color": "#222222", "days_per_year": 5,
                         "org_id": "org_a", "is_custom": True})
    balances = copy.deepcopy(db.leave_balances.docs)
    migrate()
    for org in ("org_a", "org_b"):  # stesse voci e stessi valori di prima
        assert types_of(org)["ferie"]["name"] == "Ferie e ROL" and types_of(org)["ferie"]["days_per_year"] == 28
    assert set(types_of("org_a")) == IDS | {"uuid-1"} and set(types_of("org_b")) == IDS
    assert db.leave_balances.docs == balances
    # globali archiviati, non cancellati, e non piu' visibili
    assert db.leave_types._find({"org_id": None}) == []
    assert sum(str(t["org_id"]).startswith("_archived:") for t in db.leave_types.docs) == 4


def test_migration_is_idempotent_and_preserves_customizations(db):
    migrate()
    client("org_a").put("/api/leave-types/ferie", json={"name": "Vacanze"})
    after = copy.deepcopy([{k: v for k, v in d.items() if k != "_id"} for d in db.leave_types.docs])
    migrate()
    assert [{k: v for k, v in d.items() if k != "_id"} for d in db.leave_types.docs] == after


def test_interrupted_migration_resumes_without_overwriting(db):
    db.leave_types._add({"id": "ferie", "name": "Vacanze", "color": "#000000", "days_per_year": 30, "org_id": "org_a"})
    migrate()
    assert types_of("org_a")["ferie"]["name"] == "Vacanze"
    assert set(types_of("org_a")) == IDS and set(types_of("org_b")) == IDS


# ------------------------------------------------------------------- saldi
def add_request(db, **extra):
    db.leave_requests._add({"id": "r1", "user_id": "u_mario", "user_name": "Mario", "org_id": "org_a",
                            "leave_type_id": "ferie", "leave_type_name": "Ferie", "start_date": f"{YEAR}-02-08",
                            "end_date": f"{YEAR}-02-10", "days": 3, "hours": 8, "status": "pending", **extra})


def review(status):
    return client().put("/api/leave-requests/r1/review", json={"status": status})


def used(db, year=YEAR):
    return db.leave_balances._find({"user_id": "u_mario", "leave_type_id": "ferie", "year": year})[0]["used_days"]


def test_approving_twice_charges_once(db):
    add_request(db)
    assert review("approved").status_code == 200 and used(db) == 3
    assert review("approved").status_code == 200
    assert used(db) == 3


def test_rejecting_an_approved_request_gives_days_back(db):
    add_request(db, hours=4)
    review("approved")
    assert used(db) == 1.5
    assert review("rejected").status_code == 200
    assert used(db) == 0 and db.leave_requests.docs[0]["status"] == "rejected"
    review("rejected")
    assert used(db) == 0  # rifiutare di nuovo non restituisce altro
    review("approved")
    assert used(db) == 1.5


def test_rejecting_a_pending_request_does_not_touch_balance(db):
    add_request(db)
    review("rejected")
    assert used(db) == 0


def test_days_go_back_to_the_year_they_were_taken_from(db):
    # approvata l'anno scorso, prima che l'addebito venisse registrato sulla richiesta
    add_request(db, status="approved", reviewed_at=datetime(YEAR - 1, 12, 20))
    db.leave_balances._find({"year": YEAR - 1})[0]["used_days"] = 10
    review("rejected")
    assert used(db, YEAR - 1) == 7 and used(db) == 0


def test_closure_leave_never_charged_is_never_given_back(db):
    add_request(db, status="approved", is_closure_leave=True, reviewed_at=datetime.now(timezone.utc))
    review("rejected")
    assert used(db) == 0


def test_simultaneous_approvals_charge_once(db, monkeypatch):
    add_request(db)
    real = db.leave_requests.update_one

    async def other_admin_first(flt, update, upsert=False):
        monkeypatch.setattr(db.leave_requests, "update_one", real)
        db.leave_requests.docs[0]["status"] = "approved"
        return await real(flt, update, upsert)
    monkeypatch.setattr(db.leave_requests, "update_one", other_admin_first)
    assert review("approved").status_code == 409
    assert used(db) == 0


def test_approval_without_balance_creates_a_complete_one(db):
    migrate()
    db.leave_balances.docs.clear()
    add_request(db)
    review("approved")
    row = client().get("/api/leave-balances").json()[0]
    assert (row["total_days"], row["used_days"]) == (26, 3)
