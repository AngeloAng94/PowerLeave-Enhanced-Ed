"""Login con Google: test con un provider Google simulato.

Nessuna rete, nessuna credenziale reale, nessun MongoDB: le chiavi RSA sono
generate qui, gli endpoint token/JWKS sono serviti da httpx.MockTransport e il
database e' un finto in memoria. Le route e la verifica dell'id_token sono
quelle vere.
"""

import base64
import hashlib
import os
import sys
import time
from urllib.parse import parse_qs, urlparse

os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "powerleave_unit_tests")
os.environ.setdefault("SECRET_KEY", "unit-test-secret-not-used")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402
import pytest  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from jose import jwt  # noqa: E402
from slowapi import _rate_limit_exceeded_handler  # noqa: E402
from slowapi.errors import RateLimitExceeded  # noqa: E402

import google_oauth as g  # noqa: E402
import routes.google_auth as routes  # noqa: E402
from config import SECRET_KEY, ALGORITHM  # noqa: E402
from rate_limit import limiter  # noqa: E402

CLIENT_ID = "test-client-id.apps.googleusercontent.com"
APP = "https://app.example.test"


# ----------------------------------------------------------- finto Google
def _b64(n: int) -> str:
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _keypair(kid):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    pub = key.public_key().public_numbers()
    return pem, {"kty": "RSA", "alg": "RS256", "use": "sig", "kid": kid, "n": _b64(pub.n), "e": _b64(pub.e)}


GOOGLE_PEM, GOOGLE_JWK = _keypair("google-kid-1")
ATTACKER_PEM, _ = _keypair("google-kid-1")  # stesso kid, chiave diversa


class FakeGoogle:
    def __init__(self):
        self.claims = {}
        self.sign_with = GOOGLE_PEM
        self.last_token_request = None
        self.token_status = 200

    def id_token(self):
        now = int(time.time())
        claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": "google-sub-123",
                  "email": "nuovo@example.com", "email_verified": True, "name": "Nuova Persona",
                  "picture": "https://example.test/avatar.png", "iat": now, "exp": now + 600}
        claims.update(self.claims)
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(claims, self.sign_with, algorithm="RS256", headers={"kid": "google-kid-1"})

    def handler(self, request: httpx.Request):
        if request.url == httpx.URL(g.JWKS_URL):
            return httpx.Response(200, json={"keys": [GOOGLE_JWK]})
        if request.url == httpx.URL(g.TOKEN_URL):
            form = parse_qs(request.content.decode())
            self.last_token_request = {k: v[0] for k, v in form.items()}
            if self.token_status != 200 or self.last_token_request.get("code") != "good-code":
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(200, json={"id_token": self.id_token(), "access_token": "at-123"})
        return httpx.Response(404)


# ------------------------------------------------------------ finto database
class FakeCollection:
    def __init__(self):
        self.docs = []

    @staticmethod
    def _match(doc, flt):
        import re
        for k, v in flt.items():
            if isinstance(v, dict) and "$regex" in v:
                flags = re.I if "i" in v.get("$options", "") else 0
                if not re.match(v["$regex"], str(doc.get(k, "")), flags):
                    return False
            elif doc.get(k) != v:
                return False
        return True

    async def find_one(self, flt, *_):
        return next((dict(d) for d in self.docs if self._match(d, flt)), None)

    async def insert_one(self, doc):
        self.docs.append(dict(doc))

    async def update_one(self, flt, update):
        for d in self.docs:
            if self._match(d, flt):
                d.update(update.get("$set", {}))
                return


class FakeDB:
    def __init__(self):
        self.users = FakeCollection()
        self.organizations = FakeCollection()


# -------------------------------------------------------------- fixture
@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setenv("PUBLIC_APP_URL", APP)
    monkeypatch.setattr(g, "HTTP_TRANSPORT", httpx.MockTransport(fake.handler))
    g.reset_jwks_cache()
    return fake


@pytest.fixture
def db(monkeypatch):
    fake = FakeDB()
    monkeypatch.setattr(routes, "db", fake)

    async def _no_balances(*_a, **_k):
        return None
    monkeypatch.setattr(routes, "init_leave_balances", _no_balances)
    return fake


@pytest.fixture
def client():
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(routes.router)
    return TestClient(app, base_url="https://testserver", follow_redirects=False)


def start(client, mode="login"):
    resp = client.get("/api/auth/google/start", params={"mode": mode})
    assert resp.status_code == 303
    return resp, {k: v[0] for k, v in parse_qs(urlparse(resp.headers["location"]).query).items()}


def callback(client, google, **params):
    return client.get("/api/auth/google/callback", params=params)


def error_of(resp):
    return parse_qs(urlparse(resp.headers["location"].replace("#", "")).query).get("google_error", [None])[0]


# -------------------------------------------------------------- test
def test_providers_without_env_hides_google(monkeypatch, client):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    assert client.get("/api/auth/providers").json() == {"password": True, "google": False}


def test_start_without_env_returns_to_app_with_error(monkeypatch, client):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    resp = client.get("/api/auth/google/start")
    assert resp.status_code == 303
    assert "accounts.google.com" not in resp.headers["location"]
    assert error_of(resp) == "not_configured"


def test_start_redirects_to_google_with_state_nonce_pkce(google, client):
    resp, q = start(client)
    loc = resp.headers["location"]
    assert loc.startswith(g.AUTH_URL)
    assert q["client_id"] == CLIENT_ID
    assert q["redirect_uri"] == APP + "/api/auth/google/callback"
    assert q["scope"] == "openid email profile"
    assert q["response_type"] == "code"
    assert q["code_challenge_method"] == "S256"
    assert len(q["state"]) > 30 and len(q["nonce"]) > 30
    assert "test-secret" not in loc  # il secret non va mai nell'URL
    cookie = resp.headers["set-cookie"]
    assert g.STATE_COOKIE in cookie and "HttpOnly" in cookie and "Secure" in cookie


def test_callback_new_email_creates_company_admin(google, db, client):
    _, q = start(client)
    google.claims = {"nonce": q["nonce"]}
    resp = callback(client, google, code="good-code", state=q["state"])
    assert resp.status_code == 303
    assert resp.headers["location"] == APP + "/#/dashboard"
    # PKCE: il verifier inviato a Google corrisponde al challenge dell'URL
    sent = google.last_token_request
    challenge = base64.urlsafe_b64encode(hashlib.sha256(sent["code_verifier"].encode()).digest()).rstrip(b"=").decode()
    assert challenge == q["code_challenge"]
    assert sent["redirect_uri"] == APP + "/api/auth/google/callback"
    # account: nuova azienda, ruolo admin, nessuna password, collegato a Google
    assert len(db.users.docs) == 1 and len(db.organizations.docs) == 1
    user = db.users.docs[0]
    assert user["email"] == "nuovo@example.com" and user["role"] == "admin"
    assert user["password_hash"] == "" and user["google_sub"] == "google-sub-123"
    assert db.organizations.docs[0]["owner_id"] == user["user_id"]
    # sessione: stesso cookie e stesso JWT del login con password
    cookies = resp.headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith("session_token="))
    assert "HttpOnly" in session and "Secure" in session and "SameSite=none" in session
    assert "Max-Age=604800" in session
    token = session.split(";")[0].split("=", 1)[1]
    assert jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])["sub"] == user["user_id"]
    assert any(c.startswith(g.STATE_COOKIE + "=") and "Max-Age=0" in c for c in cookies)
    assert "token" not in resp.headers["location"]


def test_callback_existing_email_links_and_logs_in(google, db, client):
    db.users.docs.append({"user_id": "user_mario", "email": "Mario@Demo.it", "name": "Mario",
                          "password_hash": "x", "role": "user", "org_id": "org_demo"})
    _, q = start(client)
    google.claims = {"nonce": q["nonce"], "email": "mario@demo.it"}
    resp = callback(client, google, code="good-code", state=q["state"])
    assert resp.headers["location"] == APP + "/#/dashboard"
    assert len(db.users.docs) == 1 and db.organizations.docs == []  # nessun account o azienda nuova
    assert db.users.docs[0]["google_sub"] == "google-sub-123"
    assert db.users.docs[0]["role"] == "user" and db.users.docs[0]["password_hash"] == "x"
    session = next(c for c in resp.headers.get_list("set-cookie") if c.startswith("session_token="))
    token = session.split(";")[0].split("=", 1)[1]
    assert jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])["sub"] == "user_mario"


def test_callback_invalid_state_is_rejected(google, db, client):
    _, q = start(client)
    google.claims = {"nonce": q["nonce"]}
    resp = callback(client, google, code="good-code", state="state-falso")
    assert error_of(resp) == "invalid_state"
    assert google.last_token_request is None  # il code non viene nemmeno scambiato
    assert db.users.docs == []


def test_callback_without_state_cookie_is_rejected(google, db, client):
    _, q = start(client)
    client.cookies.clear()
    resp = callback(client, google, code="good-code", state=q["state"])
    assert error_of(resp) == "invalid_state"


@pytest.mark.parametrize("bad", [
    {"aud": "altro-client.apps.googleusercontent.com"},
    {"iss": "https://evil.example.com"},
    {"exp": int(time.time()) - 60},
    {"nonce": "nonce-sbagliato"},
    "firma",
])
def test_callback_invalid_id_token_is_rejected(google, db, client, bad):
    _, q = start(client)
    google.claims = {"nonce": q["nonce"]}
    if bad == "firma":
        google.sign_with = ATTACKER_PEM
    else:
        google.claims.update(bad)
    resp = callback(client, google, code="good-code", state=q["state"])
    assert error_of(resp) == "token_invalid"
    assert db.users.docs == []
    assert not any(c.startswith("session_token=") for c in resp.headers.get_list("set-cookie"))


def test_callback_unverified_email_is_rejected(google, db, client):
    _, q = start(client)
    google.claims = {"nonce": q["nonce"], "email_verified": False}
    resp = callback(client, google, code="good-code", state=q["state"])
    assert error_of(resp) == "email_not_verified"
    assert db.users.docs == []


def test_callback_consent_denied(google, db, client):
    _, q = start(client, mode="register")
    resp = callback(client, google, error="access_denied", state=q["state"])
    assert error_of(resp) == "denied"
    assert "/#/register" in resp.headers["location"]  # torna alla pagina da cui era partito


def test_callback_disabled_account(google, db, client):
    db.users.docs.append({"user_id": "user_x", "email": "nuovo@example.com", "name": "X",
                          "password_hash": "x", "role": "user", "org_id": "org_x", "disabled": True})
    _, q = start(client)
    google.claims = {"nonce": q["nonce"]}
    resp = callback(client, google, code="good-code", state=q["state"])
    assert error_of(resp) == "account_disabled"


def test_callback_code_exchange_failure(google, db, client):
    _, q = start(client)
    google.claims = {"nonce": q["nonce"]}
    resp = callback(client, google, code="code-scaduto", state=q["state"])
    assert error_of(resp) == "exchange_failed"
    assert db.users.docs == []


def test_state_is_single_use(google, db, client):
    _, q = start(client)
    google.claims = {"nonce": q["nonce"]}
    assert callback(client, google, code="good-code", state=q["state"]).headers["location"].endswith("/#/dashboard")
    # Il cookie di state e' stato cancellato: lo stesso state non funziona una seconda volta.
    resp = callback(client, google, code="good-code", state=q["state"])
    assert error_of(resp) == "invalid_state"


def test_redirect_uri_falls_back_to_request_origin(google, monkeypatch, client):
    monkeypatch.delenv("PUBLIC_APP_URL", raising=False)
    resp = client.get("/api/auth/google/start", headers={"x-forwarded-proto": "https", "x-forwarded-host": "pl.example.test"})
    q = parse_qs(urlparse(resp.headers["location"]).query)
    assert q["redirect_uri"][0] == "https://pl.example.test/api/auth/google/callback"


def test_password_login_on_google_only_account_does_not_crash():
    from auth import verify_password
    assert verify_password("qualunque1", "") is False
    assert verify_password("qualunque1", None) is False
