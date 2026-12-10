"""Festivita' italiane e seed idempotente.

Test unitari: non richiedono MongoDB ne' un backend avviato. Il database e'
sostituito da un finto in memoria che imita gli unici comportamenti usati
dal seed (count_documents, insert_one con _id unico, insert_many).
"""

import asyncio
import os
import sys
from datetime import date

# Il backend legge queste variabili all'import: valori fittizi solo se mancano.
# Nessuna connessione viene aperta (il client Motor e' lazy e db viene sostituito).
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "powerleave_unit_tests")
os.environ.setdefault("SECRET_KEY", "unit-test-secret-not-used")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from pymongo.errors import DuplicateKeyError  # noqa: E402

import seed  # noqa: E402
from italian_holidays import easter_sunday, italian_holidays  # noqa: E402


class FakeCollection:
    def __init__(self):
        self.docs = []

    @staticmethod
    def _match(doc, flt):
        for key, cond in flt.items():
            value = doc.get(key)
            if isinstance(cond, dict):
                if "$gte" in cond and not (value is not None and value >= cond["$gte"]):
                    return False
                if "$lte" in cond and not (value is not None and value <= cond["$lte"]):
                    return False
            elif value != cond:
                return False
        return True

    async def count_documents(self, flt):
        await asyncio.sleep(0)  # lascia interlacciare i "worker" concorrenti
        return sum(1 for d in self.docs if self._match(d, flt))

    async def insert_one(self, doc):
        await asyncio.sleep(0)
        if "_id" in doc and any(d.get("_id") == doc["_id"] for d in self.docs):
            raise DuplicateKeyError("E11000 duplicate key")
        self.docs.append(dict(doc))

    async def insert_many(self, docs):
        await asyncio.sleep(0)
        self.docs.extend(dict(d) for d in docs)


class FakeDB:
    def __init__(self):
        self.company_closures = FakeCollection()
        self.seed_locks = FakeCollection()
        self.leave_types = FakeCollection()


@pytest.fixture
def fake_db(monkeypatch):
    db = FakeDB()
    monkeypatch.setattr(seed, "db", db)
    return db


def holidays_of(db, year):
    return [d for d in db.company_closures.docs
            if d["org_id"] is None and d["type"] == "holiday" and d["start_date"].startswith(f"{year}-")]


def test_easter_known_dates():
    assert easter_sunday(2025) == date(2025, 4, 20)
    assert easter_sunday(2026) == date(2026, 4, 5)
    assert easter_sunday(2027) == date(2027, 3, 28)
    assert easter_sunday(2028) == date(2028, 4, 16)


def test_2027_has_12_holidays():
    hol = italian_holidays(2027)
    assert len(hol) == 12
    assert len({d for d, _ in hol}) == 12
    names = dict((n, d) for d, n in hol)
    assert names["Pasqua"] == date(2027, 3, 28)
    assert names["Lunedì dell'Angelo"] == date(2027, 3, 29)
    assert names["Natale"] == date(2027, 12, 25)


def test_seed_2027_twice_does_not_duplicate(fake_db):
    assert asyncio.run(seed.seed_holidays_for_year(2027)) == 12
    assert asyncio.run(seed.seed_holidays_for_year(2027)) == 0
    assert len(holidays_of(fake_db, 2027)) == 12


def test_seed_concurrent_workers_do_not_duplicate(fake_db):
    async def four_workers():
        return await asyncio.gather(*[seed.seed_holidays_for_year(2027) for _ in range(4)])

    assert sorted(asyncio.run(four_workers())) == [0, 0, 0, 12]
    assert len(holidays_of(fake_db, 2027)) == 12


def test_existing_year_is_left_untouched(fake_db):
    # DB gia' popolato dal vecchio seed (2026 scritto a mano): nessun doppione.
    fake_db.company_closures.docs.append(
        {"id": "x", "org_id": None, "start_date": "2026-12-25", "end_date": "2026-12-25",
         "reason": "Natale", "type": "holiday"})
    assert asyncio.run(seed.seed_holidays_for_year(2026)) == 0
    assert len(holidays_of(fake_db, 2026)) == 1
