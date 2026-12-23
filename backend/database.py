import logging
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import BulkWriteError, DuplicateKeyError
from config import MONGO_URL, DB_NAME

logger = logging.getLogger("powerleave")

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]


AI_AUDIT_DAYS = 365  # registro IA: 12 mesi, poi MongoDB cancella le voci da solo


async def create_indexes():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("user_id", unique=True)
    await db.organizations.create_index("org_id", unique=True)
    await db.password_resets.create_index("user_id")
    await db.password_resets.create_index("created_at", expireAfterSeconds=24 * 3600)
    await db.leave_requests.create_index([("org_id", 1), ("user_id", 1)])
    await db.leave_requests.create_index([("org_id", 1), ("start_date", 1)])
    await db.leave_types.create_index("org_id")
    # Ogni azienda ha una sola copia di ciascun tipo (stesso id, org_id diverso)
    await db.leave_types.create_index(
        [("org_id", 1), ("id", 1)], unique=True, name="org_type_unique",
        partialFilterExpression={"org_id": {"$type": "string"}},
    )
    await db.leave_balances.create_index([("org_id", 1), ("year", 1)])
    await db.balance_adjustments.create_index([("user_id", 1), ("year", 1)])
    await db.balance_adjustments.create_index([("org_id", 1), ("created_at", -1)])
    await db.announcements.create_index("org_id")
    await db.closure_exceptions.create_index("org_id")
    await db.email_log.create_index([("org_id", 1), ("created_at", -1)])
    await db.ai_audit.create_index([("org_id", 1), ("created_at", -1)])
    await db.ai_audit.create_index("created_at", expireAfterSeconds=AI_AUDIT_DAYS * 24 * 3600)
    await db.email_log.create_index("created_at", expireAfterSeconds=30 * 24 * 3600)


# Tipi di assenza di partenza: ogni azienda ne riceve una copia propria, modificabile.
# L'id e' uguale per tutte ("ferie"), quindi un tipo si cerca sempre con id + org_id.
DEFAULT_LEAVE_TYPES = [
    {"id": "ferie", "name": "Ferie", "color": "#22C55E", "days_per_year": 26},
    {"id": "permesso", "name": "Permesso", "color": "#3B82F6", "days_per_year": 32},
    {"id": "malattia", "name": "Malattia", "color": "#EF4444", "days_per_year": 180},
    {"id": "maternita", "name": "Maternità/Paternità", "color": "#A855F7", "days_per_year": 150},
]


async def add_leave_type_copy(org_id: str, leave_type: dict) -> None:
    """Crea la copia aziendale di un tipo se manca; non tocca mai una copia esistente."""
    copy = {k: leave_type[k] for k in ("name", "color", "days_per_year")}
    try:
        await db.leave_types.update_one(
            {"org_id": org_id, "id": leave_type["id"]},
            {"$setOnInsert": {**copy, "is_custom": False}},
            upsert=True,
        )
    except DuplicateKeyError:
        pass  # creata nello stesso istante da un altro worker


async def get_org_leave_types(org_id: str) -> list:
    """Tipi di assenza dell'azienda. Se non ne ha ancora, riceve ora la sua copia."""
    types = await db.leave_types.find({"org_id": org_id}, {"_id": 0}).to_list(100)
    if not types:
        for leave_type in DEFAULT_LEAVE_TYPES:
            await add_leave_type_copy(org_id, leave_type)
        types = await db.leave_types.find({"org_id": org_id}, {"_id": 0}).to_list(100)
    for leave_type in types:
        # Finche' l'azienda non sceglie: a fine anno si riportano le ferie, non gli altri tipi
        leave_type.setdefault("carry_over", leave_type["id"] == "ferie")
    return types


def balance_id(user_id: str, leave_type_id: str, year: int) -> str:
    """_id fisso: MongoDB garantisce un solo saldo per utente, tipo e anno."""
    return f"{user_id}:{leave_type_id}:{year}"


async def _fill_balances(org_id: str, user_ids: list, year: int) -> None:
    """Crea i saldi mancanti dell'anno e allinea riporto e correzioni manuali.

    Il riporto viene ricalcolato a ogni lettura invece che una volta sola: cosi'
    segue anche cio' che cambia dopo Capodanno (una richiesta di dicembre rifiutata
    a gennaio, l'impostazione modificata). Le correzioni sono sempre la somma del
    registro, quindi un saldo non puo' cambiare senza che resti scritto chi e perche'.
    Sicura in parallelo.
    """
    types = {t["id"]: t for t in await get_org_leave_types(org_id)}
    current, left_over, adjusted = {}, {}, {}
    years = {"user_id": {"$in": user_ids}, "year": {"$in": [year - 1, year]}}
    balances = await db.leave_balances.find(years).to_list(None)
    # Il registro si legge dopo i saldi: una correzione appena fatta non viene annullata
    async for a in db.balance_adjustments.find(years):
        key = (a["user_id"], a["leave_type_id"], a["year"])
        adjusted[key] = adjusted.get(key, 0) + a["days"]
    for b in balances:
        key = (b["user_id"], b["leave_type_id"])
        if "org_id" not in b:
            # Creato in passato da un'approvazione senza saldo: aveva solo i giorni usati
            total = types.get(b["leave_type_id"], {}).get("days_per_year", 0)
            await db.leave_balances.update_one({"_id": b["_id"]}, {"$set": {"org_id": org_id, "total_days": total}})
            b["total_days"] = total
        if b["year"] == year:
            current[key] = b
        else:
            # Si riportano i giorni avanzati, mai un eventuale debito
            available = b["total_days"] + b.get("carried_days", 0) + adjusted.get((*key, year - 1), 0)
            left_over[key] = max(0, available - b.get("used_days", 0))

    missing = []
    for user_id in user_ids:
        for type_id, leave_type in types.items():
            key = (user_id, type_id)
            extra = {
                "carried_days": left_over.get(key, 0) if leave_type["carry_over"] else 0,
                "adjusted_days": adjusted.get((*key, year), 0),
            }
            if key not in current:
                missing.append({
                    "_id": balance_id(user_id, type_id, year), "user_id": user_id, "org_id": org_id,
                    "leave_type_id": type_id, "year": year, "total_days": leave_type["days_per_year"],
                    "used_days": 0, **extra,
                })
            elif any(current[key].get(k, 0) != v for k, v in extra.items()):
                await db.leave_balances.update_one({"_id": current[key]["_id"]}, {"$set": extra})
    if not missing:
        return
    try:
        await db.leave_balances.insert_many(missing, ordered=False)
    except BulkWriteError as exc:
        # 11000: creato nello stesso istante da un'altra richiesta, va bene cosi'
        if any(e["code"] != 11000 for e in exc.details["writeErrors"]):
            raise


def include_carried_days(balances: list) -> list:
    """total_days diventa il totale disponibile: giorni dell'anno, riportati e correzioni manuali."""
    for b in balances:
        b["carried_days"] = b.get("carried_days", 0)
        b["adjusted_days"] = b.get("adjusted_days", 0)
        b["total_days"] += b["carried_days"] + b["adjusted_days"]
    return balances


async def init_leave_balances(user_id: str, org_id: str, year: int):
    """Saldi di un utente per l'anno, creati se mancano. Usata da registrazione,
    invito, Google e lettura del proprio saldo. Per un'azienda nuova crea anche
    la sua copia dei tipi di assenza."""
    await _fill_balances(org_id, [user_id], year)


async def ensure_org_balances(org_id: str, year: int):
    """Come init_leave_balances per tutta l'azienda: a inizio anno i saldi nascono
    alla prima lettura, con i giorni annui dei tipi di assenza dell'azienda."""
    users = await db.users.find({"org_id": org_id}, {"_id": 0, "user_id": 1}).to_list(None)
    await _fill_balances(org_id, [u["user_id"] for u in users], year)
