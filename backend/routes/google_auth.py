"""Accesso con Google (client OAuth proprio di Anthera).

GET /api/auth/providers         -> quali metodi di accesso sono attivi (il frontend mostra il pulsante)
GET /api/auth/google/start      -> redirect a Google (state anti-CSRF, nonce, PKCE S256)
GET /api/auth/google/callback   -> verifica, login o creazione account, cookie di sessione, redirect all'app

Logica account (identica a quella che c'era prima con il provider esterno):
  - email gia' presente  -> l'account viene collegato a Google e si entra;
  - email nuova          -> nuova azienda con l'utente come amministratore,
                            come nella registrazione con email e password.
Gli errori tornano al frontend come codice in query string: mai token nell'URL.
"""

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

import google_oauth as g
from auth import set_session_cookie
from database import db, init_leave_balances
from rate_limit import limiter

logger = logging.getLogger("powerleave")
router = APIRouter(prefix="/api/auth", tags=["auth"])

_COOKIE_KW = {"httponly": True, "secure": True, "samesite": "lax", "path": "/api/auth/google"}


@router.get("/providers")
async def auth_providers():
    return {"password": True, "google": g.is_configured()}


def _to_app(path: str, error: Optional[str] = None, mode: str = "login") -> RedirectResponse:
    if error:
        page = "/register" if mode == "register" else "/login"
        url = f"{g.frontend_url()}/#{page}?google_error={error}"
    else:
        url = f"{g.frontend_url()}/#{path}"
    resp = RedirectResponse(url, status_code=303)
    resp.delete_cookie(g.STATE_COOKIE, **_COOKIE_KW)
    return resp


@router.get("/google/start")
@limiter.limit("20/minute")
async def google_start(request: Request, mode: str = "login"):
    mode = "register" if mode == "register" else "login"
    if not g.is_configured():
        return _to_app("", error="not_configured", mode=mode)
    params, cookie = g.build_state(mode)
    resp = RedirectResponse(g.authorization_url(request, params), status_code=303)
    resp.set_cookie(g.STATE_COOKIE, cookie, max_age=g.STATE_TTL_SECONDS, **_COOKIE_KW)
    return resp


async def _find_or_create_user(claims: dict) -> dict:
    email = claims["email"].strip()
    sub = str(claims.get("sub", ""))
    name = (claims.get("name") or email.split("@")[0]).strip()
    picture = claims.get("picture")

    user = await db.users.find_one({"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
    if user:
        if user.get("disabled"):
            raise g.GoogleAuthError("account_disabled")
        linked = user.get("google_sub")
        if linked and sub and linked != sub:
            # Stessa email ma un altro account Google: non colleghiamo in silenzio.
            raise g.GoogleAuthError("account_conflict")
        update = {"google_sub": sub}
        if picture:
            update["picture"] = picture
        await db.users.update_one({"user_id": user["user_id"]}, {"$set": update})
        return user

    now = datetime.now(timezone.utc)
    user_id = "user_" + uuid.uuid4().hex[:8]
    org_id = "org_" + uuid.uuid4().hex[:8]
    await db.organizations.insert_one({
        "org_id": org_id, "name": f"Org di {name}", "created_at": now, "owner_id": user_id,
    })
    user = {
        "user_id": user_id, "email": email, "name": name,
        "password_hash": "", "role": "admin", "org_id": org_id,
        "picture": picture, "google_sub": sub, "created_at": now,
    }
    await db.users.insert_one(dict(user))
    await init_leave_balances(user_id, org_id, now.year)
    logger.info("Google OAuth: creato nuovo account amministratore %s", user_id)
    return user


@router.get("/google/callback")
async def google_callback(request: Request, code: Optional[str] = None, state: Optional[str] = None,
                          error: Optional[str] = None):
    mode = "login"
    try:
        if not g.is_configured():
            raise g.GoogleAuthError("not_configured")
        data = g.read_state(request.cookies.get(g.STATE_COOKIE), state)
        mode = data.get("md", "login")
        if error:
            raise g.GoogleAuthError("denied" if error == "access_denied" else "google_error")
        if not code:
            raise g.GoogleAuthError("google_error")
        tokens = await g.exchange_code(request, code, data["cv"])
        claims = await g.verify_id_token(tokens["id_token"], data["nn"], tokens.get("access_token"))
        user = await _find_or_create_user(claims)
    except g.GoogleAuthError as exc:
        # Consenso negato senza state valido (es. cookie scaduto): mostriamo comunque "denied".
        code_ = "denied" if error == "access_denied" else exc.code
        return _to_app("", error=code_, mode=mode)

    resp = _to_app("/dashboard")
    set_session_cookie(resp, user["user_id"])
    return resp
