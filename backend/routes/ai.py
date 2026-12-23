"""IA e analisi locali di PowerLeave. Ogni dato letto qui e' filtrato per azienda."""

from datetime import datetime, timezone
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

import ai_governance
import ai_provider
import ai_service
from auth import get_admin_user, get_current_user
from database import db, ensure_org_balances, get_org_leave_types, include_carried_days
from rate_limit import limiter

router = APIRouter(prefix="/api/ai", tags=["AI"])


class SuggestLeaveTypeRequest(BaseModel):
    notes: str = Field(max_length=2000)


class SuggestLeaveTypeResponse(BaseModel):
    suggestion: Optional[dict] = None


class TeamInsightsResponse(BaseModel):
    conflicts: List[dict] = []
    week_capacity: dict = {}
    risk_employees: List[dict] = []
    recommendations: List[dict] = []


class MonthlyReportResponse(BaseModel):
    year: int
    month: int
    report: str
    numbers: dict
    provider: str
    model: str
    generated_at: datetime


class AIAuditEntry(BaseModel):
    created_at: Any
    user_name: str
    kind: str
    outcome: str  # ok | error | limit | on | off
    error: Optional[str] = None
    provider: str
    model: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Optional[float] = None


class AISettingsResponse(BaseModel):
    configured: bool
    missing: List[str] = []
    enabled: bool
    provider: str
    model: Optional[str] = None
    calls_this_month: int
    monthly_limit: int
    last_used_at: Optional[Any] = None
    recent: List[AIAuditEntry] = []


class AISettingsUpdate(BaseModel):
    enabled: bool


@router.get("/settings", response_model=AISettingsResponse)
async def get_ai_settings(current_user: dict = Depends(get_admin_user)):
    """Stato dell'IA per l'azienda: mai la chiave, solo i nomi delle variabili mancanti."""
    org_id = current_user["org_id"]
    recent = await db.ai_audit.find({"org_id": org_id}, {"_id": 0}).sort("created_at", -1).to_list(20)
    last = await db.ai_audit.find({"org_id": org_id, "outcome": "ok"}, {"_id": 0}).sort("created_at", -1).to_list(1)
    for entry in recent:
        entry["error"] = ai_provider.ERROR_MESSAGES.get(entry.get("error"))
    return {
        "configured": ai_provider.is_configured(),
        "missing": ai_provider.missing_config(),
        "enabled": await ai_governance.is_enabled_for(org_id),
        "provider": ai_provider.provider_label(),
        "model": ai_provider.model_name(),
        "calls_this_month": await ai_governance.calls_this_month(org_id),
        "monthly_limit": ai_governance.monthly_limit(),
        "last_used_at": last[0]["created_at"] if last else None,
        "recent": recent,
    }


@router.put("/settings", response_model=AISettingsResponse)
@limiter.limit("10/minute")
async def update_ai_settings(request: Request, data: AISettingsUpdate, current_user: dict = Depends(get_admin_user)):
    if data.enabled and not ai_provider.is_configured():
        raise HTTPException(status_code=503, detail="L'IA non è configurata su questo servizio")
    if data.enabled != await ai_governance.is_enabled_for(current_user["org_id"]):
        await db.organizations.update_one(
            {"org_id": current_user["org_id"]}, {"$set": {"ai_enabled": data.enabled}})
        await ai_governance.audit(current_user, "settings", "on" if data.enabled else "off")
    return await get_ai_settings(current_user)


@router.post("/suggest-leave-type", response_model=SuggestLeaveTypeResponse)
@limiter.limit("60/minute")
async def api_suggest_leave_type(
    request: Request, data: SuggestLeaveTypeRequest, current_user: dict = Depends(get_current_user)
):
    """Regole locali sulle parole delle note: nessuna IA, nessun invio all'esterno."""
    leave_types = await get_org_leave_types(current_user["org_id"])
    return {"suggestion": ai_service.suggest_leave_type(data.notes, leave_types)}


@router.get("/team-insights", response_model=TeamInsightsResponse)
@limiter.limit("60/minute")
async def api_team_insights(request: Request, current_user: dict = Depends(get_admin_user)):
    """
    Local analysis of team leave patterns (no AI involved).
    Returns conflicts, capacity, and at-risk employees.
    Admin only.
    """
    org_id = current_user.get("org_id")
    
    # Fetch data
    users = await db.users.find(
        {"org_id": org_id},
        {"_id": 0, "user_id": 1, "name": 1, "role": 1}
    ).to_list(500)
    
    requests = await db.leave_requests.find(
        {"org_id": org_id},
        {"_id": 0}
    ).to_list(None)
    
    year = datetime.now(timezone.utc).year
    await ensure_org_balances(org_id, year)
    balances = await db.leave_balances.find(
        {"org_id": org_id, "year": year},
        {"_id": 0}
    ).to_list(None)
    
    closures = await db.company_closures.find(
        {"$or": [{"org_id": org_id}, {"org_id": None}]},
        {"_id": 0}
    ).to_list(100)
    
    insights = ai_service.analyze_team_insights(users, requests, include_carried_days(balances), closures)
    
    return TeamInsightsResponse(**insights)


@router.post("/monthly-report/{year}/{month}", response_model=MonthlyReportResponse)
@limiter.limit("5/minute")
async def api_monthly_report(request: Request, year: int, month: int, current_user: dict = Depends(get_admin_user)):
    """Riepilogo del mese, solo su richiesta esplicita. Al modello vanno soltanto totali."""
    if not 1 <= month <= 12 or not 2000 <= year <= 2100:
        raise HTTPException(status_code=400, detail="Mese non valido")
    org_id = current_user["org_id"]
    month_end = f"{year + 1}-01-01" if month == 12 else f"{year}-{month + 1:02d}-01"
    only = {"$in": list(ai_service.REPORT_TYPES)}
    requests = await db.leave_requests.find(
        {"org_id": org_id, "leave_type_id": only, "start_date": {"$gte": f"{year}-{month:02d}-01", "$lt": month_end}},
        {"_id": 0, "leave_type_id": 1, "status": 1, "days": 1, "hours": 1},
    ).to_list(None)
    if not requests:
        raise HTTPException(status_code=404, detail="Nessuna richiesta di ferie o permesso in questo mese: niente da riassumere")
    balances = await db.leave_balances.find({"org_id": org_id, "year": year}, {"_id": 0}).to_list(None)
    numbers = ai_service.monthly_numbers(requests, include_carried_days(balances))
    result = await ai_governance.generate(
        current_user, "monthly_report", ai_service.REPORT_SYSTEM, ai_service.report_prompt(year, month, numbers),
        lambda text: ai_service.uses_only_given_numbers(text, year, numbers))
    return {
        "year": year, "month": month, "report": result.text, "numbers": numbers,
        "provider": ai_provider.provider_label(), "model": result.model, "generated_at": datetime.now(timezone.utc),
    }
