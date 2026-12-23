"""Password dimenticata e chiusura delle sessioni.

Test unitari: route, template e invio veri; SendGrid e database simulati.
"""

import hashlib
import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "powerleave_unit_tests")
os.environ.setdefault("SECRET_KEY", "unit-test-secret-not-used")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from slowapi import _rate_limit_exceeded_handler  # noqa: E402
from slowapi.errors import RateLimitExceeded  # noqa: E402

import auth  # noqa: E402
import email_service  # noqa: E402
import routes.auth as auth_routes  # noqa: E402
from rate_limit import limiter  # noqa: E402

APP = "https://app.example.test"
OLD, NEW = "VecchiaPass1", "NuovaPass22"
HASH = auth.get_password_hash(OLD)


class Collection:
    def __init__(self, *docs):
        self.docs = [dict(d) for d in docs]

    @staticmethod
    def _ok(value, want):
        if not isinstance(want, dict):
            return value == want
        if "$regex" in want:
            return bool(re.match(want["$regex"], value or "", re.I))
        return (("$ne" not in want or value != want["$ne"])
                and ("$gt" not in want or value > want["$gt"])
                and ("$gte" not in want or value >= want["$gte"]))

    def _find(self, flt):
        return [d for d in self.docs if all(self._ok(d.get(k), v) for k, v in flt.items())]

    @staticmethod
    def _apply(doc, update):
        doc.update(update.get("$set", {}))
        for k, n in update.get("$inc", {}).items():
            doc[k] = doc.get(k, 0) + n

    def find(self, flt, *_):
        found = [dict(d) for d in self._find(flt)]

        async def to_list(n):
            return found[:n]
        return SimpleNamespace(to_list=to_list)

    async def find_one(self, flt, *_):
        return next((dict(d) for d in self._find(flt)), None)

    async def insert_one(self, doc):
        self.docs.append(dict(doc))

    async def count_documents(self, flt):
        return len(self._find(flt))

    async def update_one(self, flt, update):
        found = self._find(flt)[:1]
        for d in found:
            self._apply(d, update)
        return SimpleNamespace(matched_count=len(found))

    async def update_many(self, flt, update):
        for d in self._find(flt):
            self._apply(d, update)

    async def find_one_and_update(self, flt, update):
        found = self._find(flt)[:1]
        before = dict(found[0]) if found else None
        for d in found:
            self._apply(d, update)
        return before


def person(user_id, email, org, **extra):
    return {"user_id": user_id, "email": email, "name": user_id.title(), "org_id": org, "role": "admin",
            "password_hash": HASH, **extra}


@pytest.fixture
def db(monkeypatch):
    fake = SimpleNamespace(
        users=Collection(person("mario", "Mario@alfa.test", "org_a"), person("anna", "anna@beta.test", "org_b"),
                         person("spento", "spento@alfa.test", "org_a", disabled=True)),
        password_resets=Collection(), email_log=Collection())
    import routes.password_reset as reset_routes
    for module in (auth, auth_routes, reset_routes, email_service):
        monkeypatch.setattr(module, "db", fake)
    limiter.reset()
    yield fake
    limiter.reset()


@pytest.fixture
def outbox(monkeypatch):
    sent = SimpleNamespace(mails=[], status=202)

    def handler(request):
        sent.mails.append(json.loads(request.content))
        return httpx.Response(sent.status, json={})
    monkeypatch.setenv("SENDGRID_API_KEY", "SG.finta")
    monkeypatch.setenv("EMAIL_FROM", "noreply@mittente.test")
    monkeypatch.setenv("PUBLIC_APP_URL", APP)
    monkeypatch.setattr(email_service, "HTTP_TRANSPORT", httpx.MockTransport(handler))
    return sent


@pytest.fixture
def client(db):
    import routes.password_reset as reset_routes
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(auth_routes.router)
    app.include_router(reset_routes.router)
    return TestClient(app, base_url="https://testserver")


def forgot(client, email="Mario@alfa.test"):
    return client.post("/api/auth/forgot-password", json={"email": email})


def reset(client, token, password=NEW):
    return client.post("/api/auth/reset-password", json={"token": token, "new_password": password})


def token_in(mail):
    return re.search(r"/#/reset-password\?token=([\w-]+)", mail["content"][0]["value"]).group(1)


def login(client, email, password):
    client.cookies.clear()
    return client.post("/api/auth/login", json={"email": email, "password": password})


def me(client, token):
    client.cookies.clear()
    return client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code


# --------------------------------------------------------------- richiesta
def test_link_is_emailed_and_only_hash_is_stored(client, db, outbox, caplog):
    caplog.set_level(logging.DEBUG)
    assert forgot(client).status_code == 200
    mail = outbox.mails[0]
    token = token_in(mail)
    assert mail["personalizations"][0]["to"][0]["email"] == "Mario@alfa.test"
    assert f"{APP}/#/reset-password?token={token}" in mail["content"][1]["value"]
    assert db.password_resets.docs[0]["_id"] == hashlib.sha256(token.encode()).hexdigest()
    for place in (str(db.password_resets.docs), str(db.email_log.docs), caplog.text):
        assert token not in place


@pytest.mark.parametrize("email", ["nessuno@alfa.test", "spento@alfa.test", "non-una-email"])
def test_response_never_reveals_if_account_exists(client, db, outbox, email):
    known, unknown = forgot(client), forgot(client, email)
    assert (known.status_code, known.content) == (unknown.status_code, unknown.content)
    assert len(outbox.mails) == 1  # solo all'account vero


def test_provider_failure_does_not_change_response(client, db, outbox):
    ok = forgot(client, "anna@beta.test")
    outbox.status = 500
    assert forgot(client).content == ok.content
    assert db.email_log.docs[-1]["status"] == "failed"  # l'admin lo vede in Impostazioni > Email


def test_without_email_service_nothing_is_promised(client, db, monkeypatch):
    monkeypatch.delenv("SENDGRID_API_KEY", raising=False)
    known, unknown = forgot(client), forgot(client, "nessuno@alfa.test")
    assert known.json()["email_active"] is False and known.content == unknown.content
    assert db.password_resets.docs == []


def test_email_is_case_insensitive_unless_ambiguous(client, db, outbox):
    forgot(client, "mario@ALFA.test")
    assert len(outbox.mails) == 1
    db.users.docs.append(person("altro", "MARIO@alfa.test", "org_b"))
    forgot(client, "mario@alfa.test")
    assert len(outbox.mails) == 1


def test_requests_are_rate_limited(client, db, outbox):
    codes = [forgot(client).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]
    assert len(outbox.mails) == 3  # e al massimo 3 email all'ora per account


# ------------------------------------------------------------ nuova password
def test_reset_changes_password_and_closes_sessions(client, db, outbox):
    old_session = login(client, "Mario@alfa.test", OLD).json()["token"]
    assert me(client, old_session) == 200
    forgot(client)
    assert reset(client, token_in(outbox.mails[0])).status_code == 200
    assert me(client, old_session) == 401
    assert login(client, "Mario@alfa.test", OLD).status_code == 401
    fresh = login(client, "Mario@alfa.test", NEW)
    assert fresh.status_code == 200 and me(client, fresh.json()["token"]) == 200


def test_token_works_only_once(client, db, outbox):
    forgot(client)
    token = token_in(outbox.mails[0])
    assert reset(client, token).status_code == 200
    again = reset(client, token, "AltraPass333")
    assert again.status_code == 400
    assert login(client, "Mario@alfa.test", NEW).status_code == 200


def test_expired_token_is_rejected(client, db, outbox):
    forgot(client)
    assert db.password_resets.docs[0]["expires_at"] - db.password_resets.docs[0]["created_at"] == timedelta(minutes=30)
    db.password_resets.docs[0]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert reset(client, token_in(outbox.mails[0])).status_code == 400
    assert login(client, "Mario@alfa.test", OLD).status_code == 200


def test_only_latest_link_is_valid(client, db, outbox):
    forgot(client)
    forgot(client)
    first, second = map(token_in, outbox.mails)
    assert reset(client, first).status_code == 400
    assert reset(client, second).status_code == 200


def test_invalid_tokens_give_same_error(client, db, outbox):
    forgot(client)
    used = token_in(outbox.mails[0])
    reset(client, used)
    stored_hash = db.password_resets.docs[0]["_id"]
    errors = {reset(client, t).text for t in (used, "x" * 43, stored_hash)}  # l'hash rubato dal database non serve
    assert len(errors) == 1


def test_weak_password_does_not_burn_the_link(client, db, outbox):
    forgot(client)
    token = token_in(outbox.mails[0])
    assert reset(client, token, "corta").status_code == 422
    assert reset(client, token).status_code == 200


def test_account_disabled_after_request_cannot_reset(client, db, outbox):
    forgot(client)
    db.users.docs[0]["disabled"] = True
    assert reset(client, token_in(outbox.mails[0])).status_code == 400
    assert db.users.docs[0]["password_hash"] == HASH


# ------------------------------------------------------------- isolamento
def test_reset_does_not_touch_other_company(client, db, outbox):
    anna = login(client, "anna@beta.test", OLD).json()["token"]
    before = dict(db.users.docs[1])
    forgot(client)
    client.post("/api/auth/reset-password", json={
        "token": token_in(outbox.mails[0]), "new_password": NEW,
        "user_id": "anna", "email": "anna@beta.test", "org_id": "org_b"})  # campi in piu': ignorati
    assert db.users.docs[1] == before
    assert me(client, anna) == 200 and login(client, "anna@beta.test", OLD).status_code == 200
    assert {e["org_id"] for e in db.email_log.docs} == {"org_a"}


# ----------------------------------------------------- cambio password e JWT
def test_change_password_closes_other_sessions_and_renews_current(client, db, outbox):
    other = login(client, "Mario@alfa.test", OLD).json()["token"]
    forgot(client)
    login(client, "Mario@alfa.test", OLD)
    resp = client.post("/api/auth/change-password", json={"current_password": OLD, "new_password": NEW})
    assert resp.status_code == 200
    assert client.get("/api/auth/me").status_code == 200  # cookie rinnovato
    assert me(client, other) == 401
    assert reset(client, token_in(outbox.mails[0]), "AltraPass333").status_code == 400


def test_sessions_issued_before_this_feature_stay_valid(client, db):
    legacy = auth.create_access_token({"sub": "mario"})  # senza versione, come i token di oggi
    assert me(client, legacy) == 200
    db.users.docs[0]["session_version"] = 1
    assert me(client, legacy) == 401
