import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Depends, Response, Request

from database import db, init_leave_balances
from auth import (
    verify_password, get_password_hash,
    validate_password, get_current_user, set_session_cookie, SESSION_COOKIE
)
from models import UserCreate, UserLogin, AuthResponse, LogoutResponse, ChangePasswordRequest, SuccessResponse
from rate_limit import limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse)
@limiter.limit("10/minute")
async def register(request: Request, user_data: UserCreate, response: Response):
    validate_password(user_data.password)

    existing = await db.users.find_one({"email": user_data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email già registrata")

    org_id = "org_" + uuid.uuid4().hex[:8]
    user_id = "user_" + uuid.uuid4().hex[:8]
    now = datetime.now(timezone.utc)

    await db.organizations.insert_one({
        "org_id": org_id,
        "name": user_data.organization_name or f"Org di {user_data.name}",
        "created_at": now,
        "owner_id": user_id
    })

    user_doc = {
        "user_id": user_id,
        "email": user_data.email,
        "name": user_data.name,
        "password_hash": get_password_hash(user_data.password),
        "role": "admin",
        "org_id": org_id,
        "picture": None,
        "created_at": now,
    }
    await db.users.insert_one(user_doc)
    await init_leave_balances(user_id, org_id, now.year)

    token = set_session_cookie(response, user_doc)

    return {
        "token": token,
        "user_id": user_id,
        "email": user_data.email,
        "name": user_data.name,
        "role": "admin",
        "org_id": org_id,
    }


@router.post("/login", response_model=AuthResponse)
@limiter.limit("10/minute")
async def login(request: Request, credentials: UserLogin, response: Response):
    user = await db.users.find_one({"email": credentials.email})
    if not user or not verify_password(credentials.password, user.get("password_hash")):
        if user and not user.get("password_hash"):
            raise HTTPException(status_code=401, detail="Questo account usa l'accesso con Google")
        raise HTTPException(status_code=401, detail="Credenziali non valide")
    if user.get("disabled"):
        raise HTTPException(status_code=403, detail="Account disabilitato")

    token = set_session_cookie(response, user)

    return {
        "token": token,
        "user_id": user["user_id"],
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
        "org_id": user["org_id"],
        "picture": user.get("picture"),
        "message": "Benvenuto!",
        "must_change_password": user.get("must_change_password", False)
    }


@router.get("/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    return current_user


@router.post("/logout", response_model=LogoutResponse)
async def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE, httponly=True, secure=True, samesite="none")
    return LogoutResponse(message="Logout effettuato")


@router.post("/change-password", response_model=SuccessResponse)
async def change_password(
    data: ChangePasswordRequest, response: Response, current_user: dict = Depends(get_current_user)
):
    """Change password - required for users with must_change_password flag.
    Chiude le altre sessioni e rinnova quella corrente."""
    user = await db.users.find_one({"user_id": current_user["user_id"]})
    if not user:
        raise HTTPException(status_code=404, detail="Utente non trovato")

    # Verify current password
    if not verify_password(data.current_password, user.get("password_hash")):
        raise HTTPException(status_code=401, detail="Password corrente non valida")

    # Validate new password
    validate_password(data.new_password)

    # Update password and clear must_change_password flag
    await db.users.update_one(
        {"user_id": current_user["user_id"]},
        {"$set": {
            "password_hash": get_password_hash(data.new_password),
            "must_change_password": False
        }, "$inc": {"session_version": 1}}
    )
    # Le altre richieste di reset ancora aperte non servono piu'
    await db.password_resets.update_many({"user_id": user["user_id"]}, {"$set": {"valid": False}})
    set_session_cookie(response, {**user, "session_version": user.get("session_version", 0) + 1})

    return SuccessResponse()
