import logging
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import BulkWriteError, DuplicateKeyError
from config import MONGO_URL, DB_NAME

logger = logging.getLogger("powerleave")

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]


async def create_indexes():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("user_id", unique=True)
    await db.organizations.create_index("org_id", unique=True)
    await db.leave_requests.create_index([("org_id", 1), ("user_id", 1)])
    await db.leave_requests.create_index([("org_id", 1), ("start_date", 1)])
    await db.leave_types.create_index("org_id")
    # Ogni azienda ha una sola copia di ciascun tipo (stesso id, org_id diverso)
    await db.leave_types.create_index(
        [("org_id", 1), ("id", 1)], unique=True, name="org_type_unique",
        partialFilterExpression={"org_id": {"$type": "string"}},
    )
    await db.leave_balances.create_index([("org_id", 1), ("year", 1)])
    await db.announcements.create_index("org_id")
    await db.closure_exceptions.create_index("org_id")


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
    return types


def balance_id(user_id: str, leave_type_id: str, year: int) -> str:
    """_id fisso: MongoDB garantisce un solo saldo per utente, tipo e anno."""
    return f"{user_id}:{leave_type_id}:{year}"


async def _fill_balances(org_id: str, user_ids: list, year: int) -> None:
    """Crea i saldi mancanti, senza toccare quelli esistenti. Sicura in parallelo."""
    types = await get_org_leave_types(org_id)
    days = {t["id"]: t["days_per_year"] for t in types}
    present = set()
    async for b in db.leave_balances.find({"user_id": {"$in": user_ids}, "year": year}):
        present.add((b["user_id"], b["leave_type_id"]))
        if "org_id" not in b:
            # Creato in passato da un'approvazione senza saldo: aveva solo i giorni usati
            await db.leave_balances.update_one(
                {"_id": b["_id"]},
                {"$set": {"org_id": org_id, "total_days": days.get(b["leave_type_id"], 0)}},
            )
    missing = [
        {"_id": balance_id(user_id, type_id, year), "user_id": user_id, "org_id": org_id,
         "leave_type_id": type_id, "year": year, "total_days": total, "used_days": 0}
        for user_id in user_ids for type_id, total in days.items()
        if (user_id, type_id) not in present
    ]
    if not missing:
        return
    try:
        await db.leave_balances.insert_many(missing, ordered=False)
    except BulkWriteError as exc:
        # 11000: creato nello stesso istante da un'altra richiesta, va bene cosi'
        if any(e["code"] != 11000 for e in exc.details["writeErrors"]):
            raise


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
