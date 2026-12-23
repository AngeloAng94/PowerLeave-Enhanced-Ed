"""Correzioni manuali dei saldi e loro registro.

Il registro si puo' solo leggere e allungare: nessuna route modifica o cancella
una voce, e resta anche quando il dipendente viene rimosso. Un errore si rimedia
con una correzione contraria. Il saldo usa la somma del registro (vedi
_fill_balances): scrivere la voce E' la correzione, quindi non puo' riuscire
l'una senza l'altra.
"""

import math
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from auth import get_admin_user
from database import balance_id, db, init_leave_balances
from models import BalanceAdjustment, BalanceAdjustmentCreate

router = APIRouter(prefix="/api/balance-adjustments", tags=["balance-adjustments"])

MAX_DAYS = 366
MAX_REASON = 500


@router.get("", response_model=List[BalanceAdjustment])
async def get_adjustments(current_user: dict = Depends(get_admin_user)):
    entries = await db.balance_adjustments.find(
        {"org_id": current_user["org_id"]}, {"_id": 0}
    ).sort([("created_at", -1), ("seq", -1)]).to_list(None)
    for entry in entries:
        # MongoDB restituisce le date senza fuso: sono UTC, e il browser deve saperlo
        entry["created_at"] = entry["created_at"].replace(tzinfo=timezone.utc)
    return entries


@router.post("", response_model=BalanceAdjustment)
async def adjust_balance(data: BalanceAdjustmentCreate, current_user: dict = Depends(get_admin_user)):
    org_id = current_user["org_id"]
    year = datetime.now(timezone.utc).year
    reason = data.reason.strip()
    if not reason:
        raise HTTPException(status_code=422, detail="Il motivo della correzione è obbligatorio")
    if len(reason) > MAX_REASON:
        raise HTTPException(status_code=422, detail=f"Il motivo può avere al massimo {MAX_REASON} caratteri")
    if not math.isfinite(data.days) or abs(data.days) > MAX_DAYS or data.days == 0:
        raise HTTPException(status_code=422, detail=f"Indica quanti giorni aggiungere o togliere, al massimo {MAX_DAYS}")
    if data.year != year:
        raise HTTPException(status_code=422, detail=f"Si può correggere solo il saldo {year}. Ricarica la pagina")

    # Solo persone e tipi della propria azienda: gli altri e' come se non esistessero
    employee = await db.users.find_one({"user_id": data.user_id, "org_id": org_id}, {"_id": 0, "name": 1})
    if not employee:
        raise HTTPException(status_code=404, detail="Dipendente non trovato")
    leave_type = await db.leave_types.find_one({"id": data.leave_type_id, "org_id": org_id}, {"_id": 0, "name": 1})
    if not leave_type:
        raise HTTPException(status_code=404, detail="Tipo di assenza non trovato")

    key = {"user_id": data.user_id, "leave_type_id": data.leave_type_id, "year": year}
    await init_leave_balances(data.user_id, org_id, year)
    balance = await db.leave_balances.find_one(key)
    previous = await db.balance_adjustments.find(key).to_list(None)
    before = (balance["total_days"] + balance.get("carried_days", 0) + sum(a["days"] for a in previous)
              - balance.get("used_days", 0))
    seq = max((a["seq"] for a in previous), default=0) + 1
    entry = {
        "id": f"{balance_id(**key)}:{seq}", "seq": seq, "org_id": org_id, **key,
        "user_name": employee["name"], "leave_type_name": leave_type["name"],
        "days": data.days, "remaining_before": before, "remaining_after": before + data.days,
        "reason": reason, "admin_id": current_user["user_id"], "admin_name": current_user["name"],
        # preso dopo aver letto le voci precedenti: l'ordine per data e' quello reale
        "created_at": datetime.now(timezone.utc),
    }
    try:
        # _id progressivo: di due correzioni simultanee dello stesso saldo ne passa una sola
        await db.balance_adjustments.insert_one({"_id": entry["id"], **entry})
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Saldo appena corretto da un altro amministratore. Ricarica la pagina")
    return entry
