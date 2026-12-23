"""Email transazionali: test con un SendGrid simulato.

Nessuna rete, nessuna chiave reale, nessun MongoDB: l'API SendGrid e' servita da
httpx.MockTransport e il database e' un finto in memoria. Route, template e
gestione degli errori sono quelli veri.
"""

import json
import logging
import os
import sys

os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "powerleave_unit_tests")
os.environ.setdefault("SECRET_KEY", "unit-test-secret-not-used")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timedelta  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import email_service as es  # noqa: E402
import routes.leave as leave_routes  # noqa: E402
import routes.organization as org_routes  # noqa: E402
import routes.team as team_routes  # noqa: E402

KEY = "SG.chiave-finta-per-i-test"
APP = "https://app.example.test"
ADMIN = {"user_id": "u_admin", "name": "Ada Capo", "email": "ada@azienda.test", "role": "admin", "org_id": "org_1"}
ADMIN2 = {"user_id": "u_admin2", "name": "Bruno Capo", "email": "bruno@azienda.test", "role": "admin", "org_id": "org_1"}
USER = {"user_id": "u_mario", "name": "Mario Bianchi", "email": "mario@azienda.test", "role": "user", "org_id": "org_1"}
LEAVE_DAY = datetime.now() + timedelta(days=30)  # il saldo scalato e' quello di questo anno
OTHER_ORG_ADMIN = {"user_id": "u_x", "name": "Estraneo", "email": "x@altra.test", "role": "admin", "org_id": "org_2"}


class Cursor:
    def __init__(self, docs):
        self.docs = docs

    def sort(self, key, direction):
        return Cursor(sorted(self.docs, key=lambda d: d[key], reverse=direction < 0))

    async def to_list(self, n):
        return [dict(d) for d in self.docs[:n]]


class Collection:
    def __init__(self, docs=()):
        self.docs = [dict(d) for d in docs]

    @staticmethod
    def _match(doc, flt):
        for k, v in flt.items():
            if k == "$or":
                continue
            if isinstance(v, dict):
                value = doc.get(k)
                if "$ne" in v and value == v["$ne"]:
                    return False
                if "$in" in v and value not in v["$in"]:
                    return False
                if "$gte" in v and not value >= v["$gte"]:
                    return False
                if "$lte" in v and not value <= v["$lte"]:
                    return False
            elif doc.get(k) != v:
                return False
        return True

    def find(self, flt, *_):
        return Cursor([d for d in self.docs if self._match(d, flt)])

    async def find_one(self, flt, *_):
        return next((dict(d) for d in self.docs if self._match(d, flt)), None)

    async def insert_one(self, doc):
        self.docs.append(dict(doc))

    async def update_one(self, flt, update, upsert=False):
        for d in self.docs:
            if self._match(d, flt):
                d.update(update.get("$set", {}))
                for k, n in update.get("$inc", {}).items():
                    d[k] = d.get(k, 0) + n
                return SimpleNamespace(matched_count=1)
        return SimpleNamespace(matched_count=0)

    async def count_documents(self, flt):
        return sum(self._match(d, flt) for d in self.docs)


class FakeDB:
    def __init__(self):
        self.users = Collection([ADMIN, ADMIN2, USER, OTHER_ORG_ADMIN])
        self.organizations = Collection([{"org_id": "org_1", "name": "Rossi & Figli <srl>"}])
        self.leave_types = Collection([{"id": "ferie", "name": "Ferie", "org_id": "org_1"}])
        self.leave_requests = Collection()
        self.leave_balances = Collection([{"user_id": "u_mario", "leave_type_id": "ferie",
                                           "year": LEAVE_DAY.year, "used_days": 0}])
        self.email_log = Collection()


class FakeSendGrid:
    def __init__(self):
        self.status = 202
        self.raise_error = None
        self.requests = []

    def handler(self, request):
        assert str(request.url) == es.SENDGRID_URL
        self.requests.append(request)
        if self.raise_error:
            raise self.raise_error
        return httpx.Response(self.status, json={} if self.status == 202 else {"errors": [{"message": "x"}]})

    @property
    def mails(self):
        return [json.loads(r.content) for r in self.requests]

    @property
    def recipients(self):
        return [m["personalizations"][0]["to"][0]["email"] for m in self.mails]


@pytest.fixture
def db(monkeypatch):
    fake = FakeDB()
    for module in (es, team_routes, leave_routes, org_routes):
        monkeypatch.setattr(module, "db", fake)

    async def no_balances(*_):
        return None
    monkeypatch.setattr(team_routes, "init_leave_balances", no_balances)
    return fake


@pytest.fixture
def sendgrid(monkeypatch):
    fake = FakeSendGrid()
    monkeypatch.setenv("SENDGRID_API_KEY", KEY)
    monkeypatch.setenv("EMAIL_FROM", "PowerLeave <noreply@mittente.test>")
    monkeypatch.setenv("PUBLIC_APP_URL", APP + "/")
    monkeypatch.setattr(es, "HTTP_TRANSPORT", httpx.MockTransport(fake.handler))
    return fake


@pytest.fixture
def as_user():
    def make(user):
        app = FastAPI()
        for module in (team_routes, leave_routes, org_routes):
            app.include_router(module.router)
        app.dependency_overrides[auth.get_current_user] = lambda: dict(user)
        return TestClient(app)
    return make


def invite(client, email="nuovo@azienda.test", name="Nuovo Arrivato"):
    return client.post("/api/team/invite", json={"email": email, "name": name, "role": "user"})


def new_request(client, **extra):
    day = LEAVE_DAY.strftime("%Y-%m-%d")
    return client.post("/api/leave-requests", json={
        "leave_type_id": "ferie", "start_date": day, "end_date": day, "notes": "visita medica", **extra})


def html_of(mail):
    return next(c["value"] for c in mail["content"] if c["type"] == "text/html")


def text_of(mail):
    return next(c["value"] for c in mail["content"] if c["type"] == "text/plain")


# ------------------------------------------------------------------- invito
def test_invite_sends_email_with_link_and_password(db, sendgrid, as_user):
    data = invite(as_user(ADMIN)).json()
    assert data["email_status"] == "sent" and data["email_error"] is None
    assert "Invito inviato a nuovo@azienda.test" in data["message"]
    request, mail = sendgrid.requests[0], sendgrid.mails[0]
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert sendgrid.recipients == ["nuovo@azienda.test"]
    assert mail["from"] == {"email": "noreply@mittente.test", "name": "PowerLeave"}
    assert [c["type"] for c in mail["content"]] == ["text/plain", "text/html"]
    assert mail["tracking_settings"]["click_tracking"]["enable"] is False
    for body in (html_of(mail), text_of(mail)):
        assert data["temp_password"] in body and f"{APP}/#/login" in body
    assert f"{APP}/brand/email-logo.png" in html_of(mail)
    assert db.email_log.docs[0]["status"] == "sent"


def test_user_content_is_escaped_in_html(db, sendgrid, as_user):
    invite(as_user(ADMIN), name='<img src=x onerror="1">')
    html = html_of(sendgrid.mails[0])
    assert "<img src=x" not in html and "&lt;img src=x" in html
    assert "Rossi &amp; Figli &lt;srl&gt;" in html


@pytest.mark.parametrize("missing", ["SENDGRID_API_KEY", "EMAIL_FROM"])
def test_invite_without_config_is_honest(db, sendgrid, as_user, monkeypatch, missing):
    monkeypatch.delenv(missing)
    resp = invite(as_user(ADMIN))
    data = resp.json()
    assert resp.status_code == 200 and data["email_status"] == "disabled"
    assert "non è partita" in data["message"] and "inviato" not in data["message"]
    assert data["temp_password"]
    assert sendgrid.requests == [] and db.email_log.docs == []
    status = as_user(ADMIN).get("/api/settings/email").json()
    assert status["configured"] is False and status["missing"] == [missing]


@pytest.mark.parametrize("status,error", [
    (401, "auth"), (403, "sender"), (429, "rate_limit"), (400, "rejected"), (500, "unreachable")])
def test_invite_survives_provider_error_and_admin_sees_it(db, sendgrid, as_user, status, error):
    sendgrid.status = status
    client = as_user(ADMIN)
    resp = invite(client)
    data = resp.json()
    assert resp.status_code == 200 and data["email_status"] == "failed"
    assert data["email_error"] == es.ERROR_MESSAGES[error]
    assert data["temp_password"] and any(u["email"] == "nuovo@azienda.test" for u in db.users.docs)
    page = client.get("/api/settings/email").json()
    assert page["failures_24h"] == 1
    assert page["recent"][0]["status"] == "failed" and page["recent"][0]["error"] == es.ERROR_MESSAGES[error]


def test_invite_survives_network_error(db, sendgrid, as_user):
    sendgrid.raise_error = httpx.ConnectTimeout("lento")
    resp = invite(as_user(ADMIN))
    assert resp.status_code == 200 and resp.json()["email_status"] == "failed"


def test_logs_and_registry_have_no_sensitive_data(db, sendgrid, as_user, caplog):
    caplog.set_level(logging.DEBUG)
    ok = invite(as_user(ADMIN)).json()
    sendgrid.status = 401
    ko = invite(as_user(ADMIN), email="altro@azienda.test").json()
    ours = "\n".join(r.getMessage() for r in caplog.records)
    page = as_user(ADMIN).get("/api/settings/email").text
    for secret in (KEY, ok["temp_password"], ko["temp_password"], "nuovo@azienda.test", "altro@azienda.test"):
        assert secret not in ours
        assert secret not in page
        assert secret not in str(db.email_log.docs)


# ----------------------------------------------------------------- notifiche
def test_new_request_notifies_only_admins_of_same_company(db, sendgrid, as_user):
    assert new_request(as_user(USER)).status_code == 200
    assert sorted(sendgrid.recipients) == ["ada@azienda.test", "bruno@azienda.test"]
    html = html_of(sendgrid.mails[0])
    assert "Mario Bianchi" in html and f"{APP}/#/dashboard" in html
    assert "visita medica" not in html + text_of(sendgrid.mails[0])  # le note restano nell'app


def test_admin_own_request_does_not_notify_self(db, sendgrid, as_user):
    new_request(as_user(ADMIN))
    assert sendgrid.recipients == ["bruno@azienda.test"]


@pytest.mark.parametrize("status,word,other", [
    ("approved", "approvata", "rifiutata"), ("rejected", "rifiutata", "approvata")])
def test_review_notifies_employee(db, sendgrid, as_user, status, word, other):
    request_id = new_request(as_user(USER), hours=4).json()["request_id"]
    sendgrid.requests.clear()
    client = as_user(ADMIN)
    resp = client.put(f"/api/leave-requests/{request_id}/review", json={"status": status})
    assert resp.json() == {"success": True, "email_queued": True}
    assert sendgrid.recipients == ["mario@azienda.test"]
    mail = sendgrid.mails[0]
    assert word in mail["subject"]
    assert other not in html_of(mail).lower() and "4 ore" in html_of(mail) and "Ada Capo" in html_of(mail)
    # stesso esito una seconda volta: nessuna email doppia
    sendgrid.requests.clear()
    assert client.put(f"/api/leave-requests/{request_id}/review",
                      json={"status": status}).json()["email_queued"] is False
    assert sendgrid.requests == []


def test_leave_flow_survives_provider_failure(db, sendgrid, as_user):
    sendgrid.raise_error = httpx.ConnectError("giu'")
    created = new_request(as_user(USER))
    assert created.status_code == 200
    client = as_user(ADMIN)
    resp = client.put(f"/api/leave-requests/{created.json()['request_id']}/review", json={"status": "approved"})
    assert resp.status_code == 200
    assert db.leave_requests.docs[0]["status"] == "approved"
    assert db.leave_balances.docs[0]["used_days"] == 1
    assert client.get("/api/settings/email").json()["failures_24h"] == 3  # 2 admin + dipendente


def test_review_without_config_reports_no_email(db, as_user, monkeypatch):
    monkeypatch.delenv("SENDGRID_API_KEY", raising=False)
    request_id = new_request(as_user(USER)).json()["request_id"]
    resp = as_user(ADMIN).put(f"/api/leave-requests/{request_id}/review", json={"status": "approved"})
    assert resp.json() == {"success": True, "email_queued": False}


def test_demo_addresses_are_never_contacted(db, sendgrid):
    assert es.can_email("mario@demo.it") is False
    assert es.can_email("mario@azienda.test") is True


# --------------------------------------------------------------- stato in UI
def test_email_status_is_admin_only_and_never_exposes_key(db, sendgrid, as_user):
    assert as_user(USER).get("/api/settings/email").status_code == 403
    resp = as_user(ADMIN).get("/api/settings/email")
    assert resp.json()["configured"] is True and resp.json()["sender"] == "noreply@mittente.test"
    assert KEY not in resp.text


@pytest.mark.parametrize("value", ["", "PowerLeave", "non-un-indirizzo"])
def test_invalid_sender_disables_email(sendgrid, monkeypatch, value):
    monkeypatch.setenv("EMAIL_FROM", value)
    assert es.missing_config() == ["EMAIL_FROM"]
