"""Login con Google: OAuth 2.0 authorization code + PKCE, OpenID Connect.

Nessuna libreria Google: redirect server-side verso Google, scambio del code
lato server e verifica dell'id_token (firma RS256 con le chiavi pubbliche di
Google, audience = GOOGLE_CLIENT_ID, issuer Google, scadenza, nonce).

Configurazione (solo variabili d'ambiente, lette a ogni richiesta):
  GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET  -> se manca una delle due, Google e' disattivato
  PUBLIC_APP_URL                          -> URL pubblico del frontend (redirect URI e ritorno)
"""

import base64
import hashlib
import logging
import os
import secrets
import time
from typing import Optional
from urllib.parse import urlencode

import httpx
from jose import jwt, JWTError

from config import SECRET_KEY, ALGORITHM, CORS_ORIGINS

logger = logging.getLogger("powerleave")

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
SCOPE = "openid email profile"

CALLBACK_PATH = "/api/auth/google/callback"
STATE_COOKIE = "pl_google_oauth"
STATE_TTL_SECONDS = 600

# I test sostituiscono il trasporto HTTP con un finto provider Google.
HTTP_TRANSPORT: Optional[httpx.AsyncBaseTransport] = None

_jwks_cache = {"keys": None, "fetched_at": 0.0}
JWKS_TTL_SECONDS = 3600


class GoogleAuthError(Exception):
    """Errore mostrato all'utente tramite un codice (mai token o dettagli)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


# ------------------------------------------------------------ configurazione
def client_id() -> str:
    return os.environ.get("GOOGLE_CLIENT_ID", "").strip()


def client_secret() -> str:
    return os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()


def is_configured() -> bool:
    return bool(client_id() and client_secret())


def _public_app_url() -> str:
    return os.environ.get("PUBLIC_APP_URL", "").strip().rstrip("/")


def request_origin(request) -> str:
    """Origine vista dal browser (rispetta gli header di un reverse proxy)."""
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc)).split(",")[0].strip()
    return f"{proto}://{host}"


def redirect_uri(request) -> str:
    """Redirect URI registrata in Google Cloud Console.

    Produzione: PUBLIC_APP_URL + /api/auth/google/callback (dominio del frontend,
    inoltrato al backend dal rewrite /api). Senza PUBLIC_APP_URL: origine della richiesta.
    """
    return (_public_app_url() or request_origin(request)) + CALLBACK_PATH


def frontend_url() -> str:
    """Dove riportare il browser dopo il login: PUBLIC_APP_URL o la prima origine CORS."""
    return _public_app_url() or CORS_ORIGINS[0].rstrip("/")


# --------------------------------------------------------------------- PKCE
def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def new_pkce_pair():
    verifier = _b64url(secrets.token_bytes(48))  # 64 caratteri, nel range 43-128 della RFC 7636
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


# ------------------------------------------------------- state firmato (cookie)
def build_state(mode: str):
    """Crea state, nonce e code_verifier; ritorna (url params, cookie firmato)."""
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier, challenge = new_pkce_pair()
    cookie = jwt.encode(
        {"st": state, "nn": nonce, "cv": verifier, "md": mode, "exp": int(time.time()) + STATE_TTL_SECONDS},
        SECRET_KEY, algorithm=ALGORITHM,
    )
    return {"state": state, "nonce": nonce, "code_challenge": challenge}, cookie


def read_state(cookie_value: Optional[str], state_param: Optional[str]) -> dict:
    """Verifica che lo state ricevuto da Google sia quello emesso a questo browser."""
    if not cookie_value or not state_param:
        raise GoogleAuthError("invalid_state")
    try:
        data = jwt.decode(cookie_value, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        raise GoogleAuthError("invalid_state")
    if not secrets.compare_digest(str(data.get("st", "")), str(state_param)):
        raise GoogleAuthError("invalid_state")
    return data


def authorization_url(request, params: dict) -> str:
    query = {
        "client_id": client_id(),
        "redirect_uri": redirect_uri(request),
        "response_type": "code",
        "scope": SCOPE,
        "state": params["state"],
        "nonce": params["nonce"],
        "code_challenge": params["code_challenge"],
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{AUTH_URL}?{urlencode(query)}"


# --------------------------------------------------- scambio code e id_token
def _client() -> httpx.AsyncClient:
    if HTTP_TRANSPORT is not None:
        return httpx.AsyncClient(transport=HTTP_TRANSPORT, timeout=10)
    return httpx.AsyncClient(timeout=10)


async def exchange_code(request, code: str, code_verifier: str) -> dict:
    data = {
        "code": code,
        "client_id": client_id(),
        "client_secret": client_secret(),
        "redirect_uri": redirect_uri(request),
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }
    try:
        async with _client() as http:
            resp = await http.post(TOKEN_URL, data=data)
    except httpx.HTTPError as exc:
        logger.warning("Google OAuth: errore di rete nello scambio del code: %s", type(exc).__name__)
        raise GoogleAuthError("exchange_failed")
    if resp.status_code != 200:
        # Il corpo puo' contenere dettagli utili ma mai segreti nostri: logghiamo solo il tipo di errore.
        err = ""
        try:
            err = resp.json().get("error", "")
        except ValueError:
            pass
        logger.warning("Google OAuth: scambio del code rifiutato (%s %s)", resp.status_code, err)
        raise GoogleAuthError("exchange_failed")
    tokens = resp.json()
    if not tokens.get("id_token"):
        raise GoogleAuthError("exchange_failed")
    return tokens


async def _jwks(force: bool = False) -> dict:
    fresh = time.time() - _jwks_cache["fetched_at"] < JWKS_TTL_SECONDS
    if _jwks_cache["keys"] and fresh and not force:
        return _jwks_cache["keys"]
    try:
        async with _client() as http:
            resp = await http.get(JWKS_URL)
        resp.raise_for_status()
        keys = resp.json()
    except (httpx.HTTPError, ValueError):
        raise GoogleAuthError("exchange_failed", "chiavi Google non disponibili")
    _jwks_cache.update(keys=keys, fetched_at=time.time())
    return keys


def reset_jwks_cache():
    _jwks_cache.update(keys=None, fetched_at=0.0)


async def verify_id_token(id_token: str, nonce: str, access_token: Optional[str] = None) -> dict:
    """Firma RS256 (chiavi Google), audience, issuer, scadenza, nonce."""
    try:
        kid = jwt.get_unverified_header(id_token).get("kid")
    except JWTError:
        raise GoogleAuthError("token_invalid")
    keys = await _jwks()
    if kid and not any(k.get("kid") == kid for k in keys.get("keys", [])):
        keys = await _jwks(force=True)  # Google ruota le chiavi
    key = next((k for k in keys.get("keys", []) if k.get("kid") == kid), None)
    if key is None:
        raise GoogleAuthError("token_invalid")
    try:
        claims = jwt.decode(
            id_token, key, algorithms=["RS256"],
            audience=client_id(), issuer=ISSUERS, access_token=access_token,
        )
    except JWTError as exc:
        logger.info("Google OAuth: id_token rifiutato (%s)", exc)
        raise GoogleAuthError("token_invalid")
    if not nonce or not secrets.compare_digest(str(claims.get("nonce", "")), str(nonce)):
        raise GoogleAuthError("token_invalid")
    if claims.get("email_verified") not in (True, "true") or not claims.get("email"):
        raise GoogleAuthError("email_not_verified")
    return claims
