import logging
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import DuplicateKeyError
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


async def init_leave_balances(user_id: str, org_id: str, year: int):
    """Centralized helper to initialize leave balances for a new user.
    Used by register, invite, and OAuth flows (resolves D08 duplication).
    Per un'azienda nuova crea anche la sua copia dei tipi di assenza."""
    leave_types = await get_org_leave_types(org_id)
    for lt in leave_types:
        existing = await db.leave_balances.find_one({
            "user_id": user_id, "org_id": org_id,
            "leave_type_id": lt["id"], "year": year
        })
        if not existing:
            await db.leave_balances.insert_one({
                "user_id": user_id, "org_id": org_id,
                "leave_type_id": lt["id"], "year": year,
                "total_days": lt["days_per_year"],
                "used_days": 0
            })
