import uuid
from datetime import date, datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, BackgroundTasks, HTTPException, Depends

from pymongo.errors import DuplicateKeyError

from database import (
    balance_id, db, ensure_org_balances, get_org_leave_types, include_carried_days, init_leave_balances
)
from auth import get_current_user, get_admin_user
from email_service import can_email, notify_new_request, notify_review
from models import (
    LeaveRequestCreate, LeaveType, LeaveRequest, LeaveBalanceResponse,
    SuccessResponse, LeaveRequestCreatedResponse, ReviewResponse
)

router = APIRouter(prefix="/api", tags=["leave"])


def _charges_by_year(leave_request: dict) -> List[dict]:
    """Giorni da scalare per ogni anno solare toccato dall'assenza.

    Giorni di calendario, estremi inclusi: dal 30/12 al 3/1 sono 2 giorni
    sull'anno che finisce e 3 su quello nuovo.
    """
    # strptime come alla creazione, che accetta anche "2027-1-5"
    start, end = (datetime.strptime(leave_request[k], "%Y-%m-%d").date() for k in ("start_date", "end_date"))
    per_day = leave_request.get("hours", 8) / 8
    charges = []
    for year in range(start.year, end.year + 1):
        first, last = max(start, date(year, 1, 1)), min(end, date(year, 12, 31))
        charges.append({"year": year, "days": ((last - first).days + 1) * per_day})
    return charges


def _recorded_charges(leave_request: dict) -> List[dict]:
    """Giorni gia' scalati per questa richiesta, da restituire agli stessi anni."""
    if leave_request["status"] != "approved":
        return []
    recorded = leave_request.get("balance_charge")
    if recorded:
        # Prima dell'addebito per anno era un solo {year, days}, sull'anno dell'approvazione
        return recorded if isinstance(recorded, list) else [recorded]
    if leave_request.get("is_closure_leave"):
        return []  # le assenze create dalle chiusure aziendali non scalano il saldo
    # Approvata prima che l'addebito venisse registrato: era sull'anno dell'approvazione
    reviewed_at = leave_request.get("reviewed_at") or datetime.now(timezone.utc)
    return [{"year": reviewed_at.year, "days": leave_request["days"] * (leave_request.get("hours", 8) / 8)}]


async def _change_used_days(leave_request: dict, charge: dict, sign: int) -> None:
    balance = {
        "user_id": leave_request["user_id"],
        "leave_type_id": leave_request["leave_type_id"],
        "year": charge["year"],
    }
    leave_type = await db.leave_types.find_one(
        {"id": leave_request["leave_type_id"], "org_id": leave_request["org_id"]}, {"_id": 0}
    )
    change = {"$inc": {"used_days": sign * charge["days"]}}
    created = {
        **change,
        "$setOnInsert": {
            "_id": balance_id(**balance),
            "org_id": leave_request["org_id"],
            "total_days": (leave_type or {}).get("days_per_year", 0),
        },
    }
    if sign < 0:
        await db.leave_balances.update_one(balance, change)
        return
    try:
        await db.leave_balances.update_one(balance, created, upsert=True)
    except DuplicateKeyError:
        # Saldo creato nello stesso istante da un'altra richiesta: ora esiste
        await db.leave_balances.update_one(balance, change)


@router.get("/leave-types", response_model=List[LeaveType])
async def get_leave_types(current_user: dict = Depends(get_current_user)):
    return await get_org_leave_types(current_user["org_id"])


@router.post("/leave-types", response_model=LeaveType)
async def create_leave_type(data: dict, current_user: dict = Depends(get_admin_user)):
    org_id = current_user["org_id"]
    leave_type = {
        "id": str(uuid.uuid4()),
        "name": data.get("name"),
        "color": data.get("color", "#22C55E"),
        "days_per_year": data.get("days_per_year", 26),
        "org_id": org_id,
        "is_custom": True,
        "carry_over": bool(data.get("carry_over", False)),
    }
    await db.leave_types.insert_one(leave_type)
    leave_type.pop("_id", None)
    return leave_type


@router.put("/leave-types/{type_id}", response_model=SuccessResponse)
async def update_leave_type(type_id: str, data: dict, current_user: dict = Depends(get_admin_user)):
    updates = {}
    if "name" in data:
        updates["name"] = data["name"]
    if "color" in data:
        updates["color"] = data["color"]
    if "days_per_year" in data:
        updates["days_per_year"] = data["days_per_year"]
    if "carry_over" in data:
        updates["carry_over"] = bool(data["carry_over"])
    if updates:
        # Solo la copia della propria azienda: lo stesso id esiste anche nelle altre
        result = await db.leave_types.update_one(
            {"id": type_id, "org_id": current_user["org_id"]},
            {"$set": updates}
        )
        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Tipo di assenza non trovato")
    if "days_per_year" in updates:
        # I saldi degli anni futuri esistono solo per chi ha gia' ferie approvate: senza
        # questo, a Capodanno avrebbero i giorni vecchi e quelli dei colleghi i nuovi
        await db.leave_balances.update_many(
            {"org_id": current_user["org_id"], "leave_type_id": type_id,
             "year": {"$gt": datetime.now(timezone.utc).year}},
            {"$set": {"total_days": updates["days_per_year"]}}
        )
    return SuccessResponse()


@router.delete("/leave-types/{type_id}", response_model=SuccessResponse)
async def delete_leave_type(type_id: str, current_user: dict = Depends(get_admin_user)):
    result = await db.leave_types.delete_one(
        {"id": type_id, "is_custom": True, "org_id": current_user["org_id"]}
    )
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Tipo di assenza non trovato o non eliminabile")
    return SuccessResponse()


@router.get("/leave-requests", response_model=List[LeaveRequest])
async def get_leave_requests(
    filter_status: Optional[str] = None,
    user_id: Optional[str] = None,
    page: Optional[int] = None,
    page_size: Optional[int] = None,
    current_user: dict = Depends(get_current_user)
):
    """Richieste, dalla piu' recente: tutte. A pagine solo se richiesto."""
    org_id = current_user["org_id"]
    query = {"org_id": org_id}

    if current_user.get("role") != "admin":
        query["user_id"] = current_user["user_id"]
    elif user_id:
        query["user_id"] = user_id

    if filter_status:
        query["status"] = filter_status

    # L'id distingue le richieste create nello stesso istante, come quelle di una chiusura
    # aziendale: senza, due pagine potrebbero ripeterne o saltarne una
    cursor = db.leave_requests.find(query, {"_id": 0}).sort([("created_at", -1), ("id", 1)])
    if page is None and page_size is None:
        return await cursor.to_list(None)
    size = page_size or 50
    return await cursor.skip((max(1, page or 1) - 1) * size).to_list(size)


@router.post("/leave-requests", response_model=LeaveRequestCreatedResponse)
async def create_leave_request(
    data: LeaveRequestCreate, background: BackgroundTasks, current_user: dict = Depends(get_current_user)
):
    org_id = current_user["org_id"]
    user_id = current_user["user_id"]

    # Parse and validate dates
    try:
        start = datetime.strptime(data.start_date, "%Y-%m-%d")
        end = datetime.strptime(data.end_date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=422, detail="Formato data non valido. Usa YYYY-MM-DD")

    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    
    # Validation: start date cannot be in the past
    if start < today:
        raise HTTPException(status_code=422, detail="La data di inizio non può essere nel passato")
    
    # Validation: end date must be >= start date
    if end < start:
        raise HTTPException(status_code=422, detail="La data di fine deve essere uguale o successiva alla data di inizio")
    
    # Validation: dates must be within reasonable range (max 2 years in the future)
    max_future_date = today.replace(year=today.year + 2)
    if start > max_future_date or end > max_future_date:
        raise HTTPException(status_code=422, detail="Le date non possono essere oltre 2 anni nel futuro")

    leave_type = await db.leave_types.find_one(
        {"id": data.leave_type_id, "org_id": org_id},
        {"_id": 0}
    )
    if not leave_type:
        raise HTTPException(status_code=404, detail="Tipo di assenza non trovato")

    existing = await db.leave_requests.find_one({
        "user_id": user_id,
        "status": {"$in": ["pending", "approved"]},
        "start_date": {"$lte": data.end_date},
        "end_date": {"$gte": data.start_date}
    })
    if existing:
        raise HTTPException(status_code=400, detail="Hai già una richiesta per questo periodo")

    days = (end - start).days + 1

    request_id = str(uuid.uuid4())
    leave_request = {
        "id": request_id,
        "user_id": user_id,
        "user_name": current_user["name"],
        "org_id": org_id,
        "leave_type_id": data.leave_type_id,
        "leave_type_name": leave_type["name"],
        "start_date": data.start_date,
        "end_date": data.end_date,
        "days": days,
        "hours": data.hours,
        "notes": data.notes or "",
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
    }
    await db.leave_requests.insert_one(leave_request)
    background.add_task(notify_new_request, leave_request)

    return LeaveRequestCreatedResponse(success=True, request_id=request_id)


@router.put("/leave-requests/{request_id}/review", response_model=ReviewResponse)
async def review_leave_request(
    request_id: str, data: dict, background: BackgroundTasks, current_user: dict = Depends(get_admin_user)
):
    status = data.get("status")
    if status not in ["approved", "rejected"]:
        raise HTTPException(status_code=400, detail="Stato non valido")

    # Solo richieste della propria azienda: per le altre si risponde come se non esistessero
    scope = {"id": request_id, "org_id": current_user["org_id"]}
    leave_request = await db.leave_requests.find_one(scope, {"_id": 0})
    if not leave_request:
        raise HTTPException(status_code=404, detail="Richiesta non trovata")

    previous = leave_request["status"]
    if status != previous:
        now = datetime.now(timezone.utc)
        charges = _charges_by_year(leave_request) if status == "approved" else _recorded_charges(leave_request)
        # Il filtro sullo stato letto fa passare una sola di due approvazioni simultanee
        result = await db.leave_requests.update_one(
            {**scope, "status": previous},
            {"$set": {
                "status": status,
                "reviewed_by": current_user["user_id"],
                "reviewed_at": now,
                "balance_charge": charges if status == "approved" else None
            }}
        )
        if result.matched_count == 0:
            raise HTTPException(status_code=409, detail="Richiesta appena modificata da un altro amministratore. Ricarica la pagina")
        for charge in charges:
            await _change_used_days(leave_request, charge, 1 if status == "approved" else -1)

    # Notifica solo se l'esito cambia e non a chi approva la propria richiesta
    email_queued = False
    if status != leave_request["status"] and leave_request["user_id"] != current_user["user_id"]:
        employee = await db.users.find_one({"user_id": leave_request["user_id"]}, {"_id": 0, "email": 1})
        if employee and can_email(employee["email"]):
            background.add_task(notify_review, leave_request, employee["email"], status, current_user["name"])
            email_queued = True

    return ReviewResponse(email_queued=email_queued)


@router.get("/leave-balances", response_model=List[LeaveBalanceResponse])
async def get_leave_balances(
    page: Optional[int] = None,
    page_size: Optional[int] = None,
    current_user: dict = Depends(get_current_user)
):
    """Saldi dell'anno: per un admin quelli di tutta l'azienda. A pagine solo se richiesto."""
    org_id = current_user["org_id"]
    year = datetime.now(timezone.utc).year
    query = {"org_id": org_id, "year": year}

    if current_user.get("role") == "admin":
        await ensure_org_balances(org_id, year)
    else:
        query["user_id"] = current_user["user_id"]
        await init_leave_balances(current_user["user_id"], org_id, year)

    cursor = db.leave_balances.find(query, {"_id": 0})
    if page is None and page_size is None:
        balances = await cursor.to_list(None)
    else:
        size = page_size or 50
        # Ordine fisso: senza, due pagine potrebbero ripetere o saltare un saldo
        cursor = cursor.sort([("user_id", 1), ("leave_type_id", 1)]).skip((max(1, page or 1) - 1) * size)
        balances = await cursor.to_list(size)

    # Enrich with user and type info
    user_ids = list(set(b["user_id"] for b in balances))
    type_ids = list(set(b["leave_type_id"] for b in balances))

    users = {u["user_id"]: u async for u in db.users.find(
        {"user_id": {"$in": user_ids}}, {"_id": 0, "user_id": 1, "name": 1}
    )}
    types = {t["id"]: t async for t in db.leave_types.find(
        {"id": {"$in": type_ids}, "org_id": org_id}, {"_id": 0, "id": 1, "name": 1, "color": 1}
    )}

    for b in include_carried_days(balances):
        u = users.get(b["user_id"], {})
        t = types.get(b["leave_type_id"], {})
        b["user_name"] = u.get("name", "")
        b["leave_type_name"] = t.get("name", "")
        b["leave_type_color"] = t.get("color", "#666")
        b["remaining_days"] = b["total_days"] - b["used_days"]

    return balances
