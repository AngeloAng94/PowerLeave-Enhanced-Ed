"""Regole d'uso dell'IA: attivazione per azienda, tetto mensile e registro delle chiamate.

Il registro (ai_audit) dice chi, quando, per cosa, con quale modello, con che esito e
costo. Non contiene mai il testo inviato o ricevuto.
"""

import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Callable, Optional

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

import ai_provider
from ai_provider import AIError, Completion
from database import db

logger = logging.getLogger("powerleave")

DEFAULT_MONTHLY_CALLS = 100


def monthly_limit() -> int:
    """Chiamate al mese per azienda (AI_MONTHLY_CALLS_PER_ORG). 0 = IA ferma per tutti."""
    try:
        return max(0, int(os.environ.get("AI_MONTHLY_CALLS_PER_ORG", "").strip() or DEFAULT_MONTHLY_CALLS))
    except ValueError:
        logger.warning("AI_MONTHLY_CALLS_PER_ORG non è un numero: uso %s", DEFAULT_MONTHLY_CALLS)
        return DEFAULT_MONTHLY_CALLS


def _month() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


async def is_enabled_for(org_id: str) -> bool:
    org = await db.organizations.find_one({"org_id": org_id}, {"_id": 0, "ai_enabled": 1})
    return bool(org and org.get("ai_enabled"))


async def audit(user: dict, kind: str, outcome: str, error: Optional[str] = None,
                usage: Optional[Completion] = None) -> None:
    await db.ai_audit.insert_one({
        "id": str(uuid.uuid4()), "org_id": user["org_id"], "user_id": user["user_id"], "user_name": user["name"],
        "created_at": datetime.now(timezone.utc), "kind": kind, "outcome": outcome, "error": error,
        "provider": ai_provider.provider_name(), "model": usage.model if usage else ai_provider.model_name(),
        "input_tokens": usage.input_tokens if usage else 0, "output_tokens": usage.output_tokens if usage else 0,
        "cost_usd": usage.cost_usd if usage else None,
    })


async def calls_this_month(org_id: str) -> int:
    doc = await db.ai_usage.find_one({"_id": f"{org_id}:{_month()}"})
    return doc["calls"] if doc else 0


async def _reserve(org_id: str) -> Optional[str]:
    """Prenota una chiamata in modo atomico: due richieste insieme non superano il tetto."""
    key = f"{org_id}:{_month()}"
    if monthly_limit() == 0:
        return None
    try:
        await db.ai_usage.update_one(
            {"_id": key, "calls": {"$lt": monthly_limit()}},
            {"$inc": {"calls": 1}, "$setOnInsert": {"org_id": org_id}}, upsert=True)
    except DuplicateKeyError:
        # Il documento del mese esiste: al tetto, oppure creato un istante fa da un'altra richiesta
        again = await db.ai_usage.update_one(
            {"_id": key, "calls": {"$lt": monthly_limit()}}, {"$inc": {"calls": 1}})
        if again.matched_count == 0:
            return None
    return key


async def generate(user: dict, kind: str, system: str, prompt: str,
                   is_valid: Callable[[str], bool]) -> Completion:
    """Unico punto da cui parte una chiamata al modello, con controlli e registro."""
    if not ai_provider.is_configured():
        raise HTTPException(status_code=503, detail="L'IA non è configurata su questo servizio")
    if not await is_enabled_for(user["org_id"]):
        raise HTTPException(status_code=409, detail="L'IA non è attiva per la tua azienda. Attivala in Impostazioni → IA")
    key = await _reserve(user["org_id"])
    if not key:
        await audit(user, kind, "limit")
        raise HTTPException(status_code=409, detail=(
            f"Raggiunto il tetto di {monthly_limit()} generazioni IA di questo mese. "
            "L'IA riparte il primo del mese prossimo"))
    try:
        result = await ai_provider.complete(system, prompt)
        if not is_valid(result.text):
            raise AIError("inconsistent", result)
    except AIError as exc:
        if not exc.usage:  # nessun token consumato: la chiamata non conta sul tetto
            await db.ai_usage.update_one({"_id": key}, {"$inc": {"calls": -1}})
        await audit(user, kind, "error", exc.code, exc.usage)
        raise HTTPException(status_code=502, detail=ai_provider.ERROR_MESSAGES[exc.code]) from None
    await audit(user, kind, "ok", usage=result)
    return result
