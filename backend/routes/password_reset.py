"""Recupero della password dimenticata.

POST /api/auth/forgot-password  -> risposta sempre uguale, che l'email esista o no
POST /api/auth/reset-password   -> nuova password con il token ricevuto via email

Il token e' casuale, monouso, dura TOKEN_MINUTES e nel database c'e' solo il suo
hash. Viaggia nel frammento dell'URL (dopo #), che il browser non invia ai server.
"""

import hashlib
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

import email_service
from auth import get_password_hash, validate_password
from database import db
from models import ForgotPasswordRequest, ForgotPasswordResponse, ResetPasswordRequest, SuccessResponse
from rate_limit import limiter

logger = logging.getLogger("powerleave")
router = APIRouter(prefix="/api/auth", tags=["auth"])

TOKEN_MINUTES = 30
MAX_EMAILS_PER_HOUR = 3  # per account, contro chi volesse intasare la casella di qualcuno
INVALID_LINK = "Il link non è valido o è scaduto. Richiedine uno nuovo."


def _hash(token: str) -> str:
    # Il token ha 256 bit casuali: basta SHA-256, non serve un hash lento come per le password
    return hashlib.sha256(token.encode()).hexdigest()


async def _find_user(email: str):
    """Corrispondenza esatta, come nel login; altrimenti senza maiuscole, ma solo se e' unica."""
    user = await db.users.find_one({"email": email})
    if user:
        return user
    similar = await db.users.find(
        {"email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}}
    ).to_list(2)
    return similar[0] if len(similar) == 1 else None


async def _send_reset_link(email: str) -> None:
    """In background: cosi' neanche il tempo di risposta rivela se l'account esiste."""
    try:
        user = await _find_user(email)
        if not user or user.get("disabled") or not email_service.can_email(user["email"]):
            return
        now = datetime.now(timezone.utc)
        recent = await db.password_resets.count_documents(
            {"user_id": user["user_id"], "created_at": {"$gte": now - timedelta(hours=1)}})
        if recent >= MAX_EMAILS_PER_HOUR:
            logger.info("Reset password: limite orario raggiunto per %s", user["user_id"])
            return
        # Vale solo l'ultimo link richiesto
        await db.password_resets.update_many({"user_id": user["user_id"]}, {"$set": {"valid": False}})
        token = secrets.token_urlsafe(32)
        await db.password_resets.insert_one({
            "_id": _hash(token), "user_id": user["user_id"], "valid": True,
            "created_at": now, "expires_at": now + timedelta(minutes=TOKEN_MINUTES),
        })
        await email_service.send_password_reset(user, token, TOKEN_MINUTES)
    except Exception as exc:
        logger.warning("Reset password non inviato: %s", type(exc).__name__)


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
@limiter.limit("5/minute")
async def forgot_password(request: Request, data: ForgotPasswordRequest, background: BackgroundTasks):
    # email_active dipende solo dalla configurazione del servizio, mai dall'indirizzo inserito
    active = email_service.is_configured()
    if active:
        background.add_task(_send_reset_link, data.email.strip())
    return ForgotPasswordResponse(email_active=active, minutes=TOKEN_MINUTES)


@router.post("/reset-password", response_model=SuccessResponse)
@limiter.limit("10/minute")
async def reset_password(request: Request, data: ResetPasswordRequest):
    validate_password(data.new_password)  # prima di consumare il token: un errore qui non lo brucia
    now = datetime.now(timezone.utc)
    used = await db.password_resets.find_one_and_update(
        {"_id": _hash(data.token), "valid": True, "expires_at": {"$gt": now}},
        {"$set": {"valid": False, "used_at": now}},
    )
    if not used:
        raise HTTPException(status_code=400, detail=INVALID_LINK)
    result = await db.users.update_one(
        {"user_id": used["user_id"], "disabled": {"$ne": True}},
        {
            "$set": {"password_hash": get_password_hash(data.new_password), "must_change_password": False},
            "$inc": {"session_version": 1},  # chiude tutte le sessioni aperte
        },
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=400, detail=INVALID_LINK)
    logger.info("Password reimpostata per %s", used["user_id"])
    return SuccessResponse()
