import re
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from passlib.context import CryptContext
from jose import JWTError, jwt

from config import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_DAYS
from database import db

logger = logging.getLogger("powerleave")
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer(auto_error=False)


def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


SESSION_COOKIE = "session_token"
SESSION_MAX_AGE = ACCESS_TOKEN_EXPIRE_DAYS * 24 * 3600


def set_session_cookie(response, user: dict) -> str:
    """Sessione unica per tutti i metodi di accesso (email/password e Google):
    stesso JWT, stesso cookie HttpOnly, stessa scadenza.

    "sv" e' la versione delle sessioni dell'utente: cambiando la password aumenta
    e tutti i token emessi prima smettono di valere."""
    token = create_access_token({"sub": user["user_id"], "sv": user.get("session_version", 0)})
    response.set_cookie(
        key=SESSION_COOKIE, value=token,
        httponly=True, secure=True, samesite="none",
        max_age=SESSION_MAX_AGE,
    )
    return token


def verify_password(plain_password, hashed_password):
    # Gli account creati con Google non hanno password: nessun confronto possibile.
    if not hashed_password:
        return False
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password):
    return pwd_context.hash(password)


def validate_password(password: str):
    if len(password) < 8:
        raise HTTPException(status_code=422, detail="La password deve avere almeno 8 caratteri")
    if not re.search(r"\d", password):
        raise HTTPException(status_code=422, detail="La password deve contenere almeno un numero")


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
):
    token = None

    # Try cookie first
    session_token = request.cookies.get("session_token")
    if session_token:
        token = session_token

    # Then try Bearer header
    if not token and credentials:
        token = credentials.credentials

    if not token:
        raise HTTPException(status_code=401, detail="Non autenticato")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Token non valido")
    except JWTError:
        raise HTTPException(status_code=401, detail="Token non valido")

    user = await db.users.find_one({"user_id": user_id}, {"_id": 0, "password_hash": 0})
    if user is None:
        raise HTTPException(status_code=401, detail="Utente non trovato")
    if user.get("disabled"):
        raise HTTPException(status_code=403, detail="Account disabilitato")
    if payload.get("sv", 0) != user.pop("session_version", 0):
        raise HTTPException(status_code=401, detail="Sessione scaduta: accedi di nuovo")

    return user


async def get_admin_user(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Accesso riservato agli amministratori")
    return current_user
