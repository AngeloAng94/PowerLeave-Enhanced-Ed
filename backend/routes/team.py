import uuid
import logging
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, HTTPException, Depends

from database import db, init_leave_balances
from auth import get_current_user, get_admin_user, get_password_hash, validate_password
from email_service import send_invite
from models import TeamMember, SuccessResponse, InviteResponse

logger = logging.getLogger("powerleave")
router = APIRouter(prefix="/api/team", tags=["team"])


@router.get("", response_model=List[TeamMember])
async def get_team(current_user: dict = Depends(get_current_user)):
    org_id = current_user["org_id"]
    members = await db.users.find(
        {"org_id": org_id},
        {"_id": 0, "password_hash": 0}
    ).to_list(200)
    return members


@router.post("/invite", response_model=InviteResponse)
async def invite_member(data: dict, current_user: dict = Depends(get_admin_user)):
    org_id = current_user["org_id"]
    email = data.get("email")
    name = data.get("name", email.split("@")[0] if email else "Nuovo Membro")
    role = data.get("role", "user")

    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="Email già registrata")

    temp_password = uuid.uuid4().hex[:8] + "1"
    validate_password(temp_password)

    user_id = "user_" + uuid.uuid4().hex[:8]
    now = datetime.now(timezone.utc)

    await db.users.insert_one({
        "user_id": user_id,
        "email": email,
        "name": name,
        "password_hash": get_password_hash(temp_password),
        "role": role,
        "org_id": org_id,
        "picture": None,
        "created_at": now,
        "invited_by": current_user["user_id"],
        "must_change_password": True
    })
    await init_leave_balances(user_id, org_id, now.year)

    org = await db.organizations.find_one({"org_id": org_id}, {"_id": 0, "name": 1})
    result = await send_invite(org_id, name, email, temp_password, (org or {}).get("name") or "La tua azienda")
    logger.info("Invited user %s (email: %s)", user_id, result.status)

    if result.status == "sent":
        message = f"Invito inviato a {email}."
    else:
        message = f"Account di {name} creato, ma l'email di invito non è partita: comunica tu la password temporanea."
    return InviteResponse(
        success=True,
        user_id=user_id,
        message=message,
        temp_password=temp_password,
        email_status=result.status,
        email_error=result.message,
    )


@router.put("/{user_id}", response_model=SuccessResponse)
async def update_team_member(user_id: str, data: dict, current_user: dict = Depends(get_admin_user)):
    updates = {}
    if "role" in data:
        updates["role"] = data["role"]
    if "name" in data:
        updates["name"] = data["name"]
    if updates:
        await db.users.update_one(
            {"user_id": user_id, "org_id": current_user["org_id"]},
            {"$set": updates}
        )
    return SuccessResponse()


@router.delete("/{user_id}", response_model=SuccessResponse)
async def remove_team_member(user_id: str, current_user: dict = Depends(get_admin_user)):
    if user_id == current_user["user_id"]:
        raise HTTPException(status_code=400, detail="Non puoi rimuovere te stesso")

    result = await db.users.delete_one(
        {"user_id": user_id, "org_id": current_user["org_id"]}
    )
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Membro non trovato")

    await db.leave_balances.delete_many({"user_id": user_id})
    await db.leave_requests.delete_many({"user_id": user_id})

    return SuccessResponse()
