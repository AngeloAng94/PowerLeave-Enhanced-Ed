import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from database import db, init_leave_balances, add_leave_type_copy
from auth import get_password_hash
from italian_holidays import italian_holidays

logger = logging.getLogger("powerleave")


def _get_demo_password():
    """Password degli utenti demo.

    Viene letta da DEMO_PASSWORD. Se la variabile non e' impostata, viene
    generata una password casuale e stampata UNA sola volta nel log di
    avvio (mai committata in chiaro). In produzione impostare
    DEMO_PASSWORD oppure disabilitare il seed demo con SEED_DEMO_USERS=false.
    """
    password = os.environ.get("DEMO_PASSWORD")
    if password:
        return password, False
    generated = secrets.token_urlsafe(16)
    return generated, True


async def _acquire_seed_lock(name):
    """Lock one-shot per il seed, sicuro con piu' worker in parallelo.

    In produzione Gunicorn avvia N worker e ognuno esegue il lifespan:
    senza lock il seed veniva inserito N volte (tipi assenza e festivita'
    duplicati). L'_id di MongoDB e' sempre unico, quindi solo il primo
    worker riesce a inserire il documento e fa il seed.
    """
    try:
        await db.seed_locks.insert_one({"_id": name, "created_at": datetime.now(timezone.utc)})
        return True
    except DuplicateKeyError:
        return False


async def migrate_global_leave_types():
    """Dai tipi di assenza globali (org_id None) a una copia per ogni azienda.

    Le aziende esistenti ricevono i valori globali attuali, cioe' quello che gia'
    vedono; richieste e saldi restano validi perche' l'id non cambia. I documenti
    globali non vengono cancellati ma archiviati, e solo dopo aver servito tutte le
    aziende: se l'avvio si interrompe, quello successivo riprende da dove serve.
    Idempotente e sicura con piu' worker.
    """
    global_types = await db.leave_types.find({"org_id": None}).to_list(100)
    if not global_types:
        return
    org_ids = await db.organizations.distinct("org_id")
    for leave_type in global_types:
        done = set(await db.leave_types.distinct("org_id", {"id": leave_type["id"]}))
        for org_id in org_ids:
            if org_id not in done:
                await add_leave_type_copy(org_id, leave_type)
    for leave_type in global_types:
        await db.leave_types.update_one(
            {"_id": leave_type["_id"], "org_id": None},
            {"$set": {"org_id": f"_archived:{leave_type['_id']}"}},
        )
    logger.info("Tipi di assenza globali copiati in %d aziende e archiviati.", len(org_ids))


async def seed_default_data():
    # Festivita' nazionali: anno corrente e successivo, calcolate (non piu'
    # scritte a mano per un solo anno). Idempotente per anno: se l'anno ha
    # gia' festivita' globali non si tocca nulla; il lock evita doppioni
    # quando piu' worker partono insieme.
    current_year = datetime.now(timezone.utc).year
    for year in (current_year, current_year + 1):
        await seed_holidays_for_year(year)


async def seed_holidays_for_year(year):
    """Inserisce le 12 festivita' italiane di `year` se non ci sono gia'.

    Ritorna il numero di festivita' inserite (0 se gia' presenti).
    """
    existing = await db.company_closures.count_documents({
        "org_id": None,
        "type": "holiday",
        "start_date": {"$gte": f"{year}-01-01", "$lte": f"{year}-12-31"},
    })
    if existing > 0 or not await _acquire_seed_lock(f"holidays_{year}"):
        return 0
    holidays = [
        {"id": str(uuid.uuid4()), "org_id": None,
         "start_date": d.isoformat(), "end_date": d.isoformat(),
         "reason": name, "type": "holiday"}
        for d, name in italian_holidays(year)
    ]
    await db.company_closures.insert_many(holidays)
    return len(holidays)


async def seed_demo_users():
    """Crea gli utenti demo solo se non esistono e se il seed demo e' attivo.

    Disattivabile in produzione con SEED_DEMO_USERS=false.
    """
    if os.environ.get("SEED_DEMO_USERS", "true").lower() in ("false", "0", "no"):
        logger.info("Seed utenti demo disabilitato (SEED_DEMO_USERS=false).")
        return

    existing = await db.users.find_one({"email": "admin@demo.it"})
    if existing:
        return

    demo_password, generated = _get_demo_password()
    if generated:
        logger.warning(
            "DEMO_PASSWORD non impostata: generata una password demo casuale. "
            "Viene stampata UNA sola volta qui sotto: conservala in un luogo "
            "sicuro e impostala come DEMO_PASSWORD al prossimo avvio. "
            "Password demo generata: %s",
            demo_password,
        )

    org_id = "org_demo"
    now = datetime.now(timezone.utc)

    try:
        await db.organizations.insert_one({
            "org_id": org_id, "name": "PowerLeave Demo",
            "created_at": now, "owner_id": "user_admin"
        })
    except DuplicateKeyError:
        # Un altro worker sta gia' creando i dati demo.
        return

    users = [
        {"user_id": "user_admin", "email": "admin@demo.it", "name": "Marco Rossi",
         "password_hash": get_password_hash(demo_password), "role": "admin",
         "org_id": org_id, "picture": None, "created_at": now},
        {"user_id": "user_mario", "email": "mario@demo.it", "name": "Mario Bianchi",
         "password_hash": get_password_hash(demo_password), "role": "user",
         "org_id": org_id, "picture": None, "created_at": now},
        {"user_id": "user_anna", "email": "anna@demo.it", "name": "Anna Verdi",
         "password_hash": get_password_hash(demo_password), "role": "user",
         "org_id": org_id, "picture": None, "created_at": now},
        {"user_id": "user_luigi", "email": "luigi@demo.it", "name": "Luigi Neri",
         "password_hash": get_password_hash(demo_password), "role": "user",
         "org_id": org_id, "picture": None, "created_at": now},
    ]
    await db.users.insert_many(users)

    year = now.year
    for u in users:
        await init_leave_balances(u["user_id"], org_id, year)

    # Sample leave requests
    sample_requests = [
        {"id": str(uuid.uuid4()), "user_id": "user_mario", "user_name": "Mario Bianchi",
         "org_id": org_id, "leave_type_id": "ferie", "leave_type_name": "Ferie",
         "start_date": f"{year}-03-15", "end_date": f"{year}-03-20", "days": 6, "hours": 8,
         "notes": "Vacanze di primavera", "status": "approved",
         "reviewed_by": "user_admin", "reviewed_at": now,
         "created_at": now - timedelta(days=5)},
        {"id": str(uuid.uuid4()), "user_id": "user_anna", "user_name": "Anna Verdi",
         "org_id": org_id, "leave_type_id": "permesso", "leave_type_name": "Permesso",
         "start_date": f"{year}-03-10", "end_date": f"{year}-03-10", "days": 1, "hours": 4,
         "notes": "Visita medica", "status": "approved",
         "reviewed_by": "user_admin", "reviewed_at": now,
         "created_at": now - timedelta(days=8)},
        {"id": str(uuid.uuid4()), "user_id": "user_luigi", "user_name": "Luigi Neri",
         "org_id": org_id, "leave_type_id": "ferie", "leave_type_name": "Ferie",
         "start_date": f"{year}-04-01", "end_date": f"{year}-04-05", "days": 5, "hours": 8,
         "notes": "Ponte di Pasqua", "status": "pending",
         "created_at": now - timedelta(days=2)},
    ]
    await db.leave_requests.insert_many(sample_requests)

    # Update balances for approved requests
    await db.leave_balances.update_one(
        {"user_id": "user_mario", "leave_type_id": "ferie", "year": year},
        {"$inc": {"used_days": 6}}
    )
    await db.leave_balances.update_one(
        {"user_id": "user_anna", "leave_type_id": "permesso", "year": year},
        {"$inc": {"used_days": 0.5}}
    )
