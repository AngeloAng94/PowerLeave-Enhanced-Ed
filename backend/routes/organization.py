from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Depends

from database import db
from auth import get_current_user, get_admin_user
import email_service
from models import EmailStatusResponse, Organization, OrgSettings, SuccessResponse

router = APIRouter(prefix="/api", tags=["organization"])


@router.get("/organization", response_model=Organization)
async def get_organization(current_user: dict = Depends(get_current_user)):
    org = await db.organizations.find_one(
        {"org_id": current_user["org_id"]},
        {"_id": 0}
    )
    if not org:
        raise HTTPException(status_code=404, detail="Organizzazione non trovata")
    return org


@router.put("/organization", response_model=SuccessResponse)
async def update_organization(data: dict, current_user: dict = Depends(get_admin_user)):
    updates = {}
    if "name" in data:
        updates["name"] = data["name"]
    if "email" in data:
        updates["email"] = data["email"]
    if updates:
        await db.organizations.update_one(
            {"org_id": current_user["org_id"]},
            {"$set": updates}
        )
    return SuccessResponse()


@router.get("/settings/rules", response_model=OrgSettings)
async def get_rules(current_user: dict = Depends(get_current_user)):
    org_id = current_user["org_id"]
    settings = await db.org_settings.find_one(
        {"org_id": org_id},
        {"_id": 0}
    )
    if not settings:
        return OrgSettings(
            org_id=org_id,
            min_notice_days=7,
            max_consecutive_days=15,
            auto_approve_under_days=0,
            blocked_periods=[]
        )
    return settings


@router.put("/settings/rules", response_model=SuccessResponse)
async def update_rules(data: dict, current_user: dict = Depends(get_admin_user)):
    org_id = current_user["org_id"]
    updates = {"org_id": org_id}
    for key in ["min_notice_days", "max_consecutive_days", "auto_approve_under_days", "blocked_periods"]:
        if key in data:
            updates[key] = data[key]

    await db.org_settings.update_one(
        {"org_id": org_id},
        {"$set": updates},
        upsert=True
    )
    return SuccessResponse()


@router.get("/settings/email", response_model=EmailStatusResponse)
async def get_email_status(current_user: dict = Depends(get_admin_user)):
    """Stato dell'invio email per l'admin: mai la chiave, solo cosa manca e gli ultimi esiti."""
    org_id = current_user["org_id"]
    recent = await db.email_log.find({"org_id": org_id}, {"_id": 0}).sort("created_at", -1).to_list(10)
    for entry in recent:
        entry["error"] = email_service.ERROR_MESSAGES.get(entry.get("error"))
    failures = await db.email_log.count_documents({
        "org_id": org_id, "status": "failed",
        "created_at": {"$gte": datetime.now(timezone.utc) - timedelta(hours=24)},
    })
    return {
        "configured": email_service.is_configured(),
        "missing": email_service.missing_config(),
        "sender": email_service.sender()[1] or None,
        "failures_24h": failures,
        "recent": recent,
    }
