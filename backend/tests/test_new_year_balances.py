"""Saldi del nuovo anno: nati alla prima lettura, con la data portata al 1° gennaio.

Test unitari: route vere e database finto (condiviso con test_leave_types_and_balances).
"""

import asyncio
from datetime import datetime

import pytest

import test_leave_types_and_balances as base
import ai_service
from test_leave_types_and_balances import add_request, client, db, migrate, review, used  # noqa: F401

NEW = base.YEAR + 1


@pytest.fixture
def new_year(db, monkeypatch):  # noqa: F811
    """Azienda A con tipi propri e saldi dell'anno prima; oggi e' il 1° gennaio."""
    migrate()
    db.users._add({"user_id": "u_anna", "org_id": "org_a", "name": "Anna"})
    db.users._add({"user_id": "u_b", "org_id": "org_b", "name": "Estranea"})
    db.leave_types._find({"org_id": "org_a", "id": "ferie"})[0]["days_per_year"] = 30
    db.leave_balances._find({"year": base.YEAR, "user_id": "u_mario"})[0]["used_days"] = 20
    set_today(monkeypatch, datetime(NEW, 1, 1, 9))
    return db


def set_today(monkeypatch, day):
    class FakeDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return day.replace(tzinfo=tz)
    for module in (base.leave, base.stats_routes, base.ai_routes, ai_service):
        monkeypatch.setattr(module, "datetime", FakeDatetime)


def new_balances(db):  # noqa: F811
    return db.leave_balances._find({"year": NEW})


def as_mario():
    c = client()
    c.app.dependency_overrides[base.auth.get_current_user] = lambda: {
        "user_id": "u_mario", "org_id": "org_a", "role": "user", "name": "Mario"}
    return c


def test_employee_sees_new_year_balance(new_year):
    rows = as_mario().get("/api/leave-balances").json()
    assert len(rows) == 4 and {r["user_id"] for r in rows} == {"u_mario"}
    ferie = next(r for r in rows if r["leave_type_id"] == "ferie")
    # giorni annui scelti dall'azienda (30) piu' i 6 non goduti l'anno prima
    assert (ferie["total_days"], ferie["used_days"], ferie["remaining_days"]) == (36, 0, 36)


def test_admin_sees_everyone_of_own_company_only(new_year):
    rows = client().get("/api/leave-balances").json()
    assert {r["user_id"] for r in rows} == {"u_mario", "u_anna"} and len(rows) == 8
    assert new_year.leave_balances._find({"year": NEW, "org_id": "org_b"}) == []


def test_previous_year_is_untouched(new_year):
    client().get("/api/leave-balances")
    assert used(new_year, base.YEAR) == 20


def test_repeated_and_mixed_reads_do_not_duplicate_or_reset(new_year):
    c = client()
    c.get("/api/leave-balances")
    new_year.leave_balances._find({"year": NEW, "user_id": "u_mario", "leave_type_id": "ferie"})[0]["used_days"] = 5
    for url in ("/api/leave-balances", "/api/stats", "/api/ai/team-insights"):
        assert c.get(url).status_code == 200
    assert len(new_balances(new_year)) == 8 and used(new_year, NEW) == 5


def test_race_with_another_request_is_harmless(new_year, monkeypatch):
    coll = new_year.leave_balances
    real = coll.insert_many

    async def other_request_first(docs, ordered=True):
        monkeypatch.setattr(coll, "insert_many", real)
        await real([dict(d) for d in docs[:3]])
        return await real(docs, ordered)
    monkeypatch.setattr(coll, "insert_many", other_request_first)
    asyncio.run(base.database.ensure_org_balances("org_a", NEW))
    assert len(new_balances(new_year)) == 8


@pytest.mark.parametrize("url", ["/api/stats", "/api/ai/team-insights"])
def test_stats_and_insights_also_create_balances(new_year, url):
    assert client().get(url).status_code == 200
    assert len(new_balances(new_year)) == 8


def test_first_approval_of_the_year_keeps_the_balance_complete(new_year):
    add_request(new_year)
    review("approved")
    row = next(r for r in as_mario().get("/api/leave-balances").json() if r["leave_type_id"] == "ferie")
    assert (row["total_days"], row["used_days"]) == (36, 3)
    assert len([b for b in new_balances(new_year) if b["user_id"] == "u_mario"]) == 4


def test_incomplete_balance_from_old_approvals_is_repaired(new_year):
    # cosi' lo creava il vecchio codice approvando senza saldo: invisibile all'app
    new_year.leave_balances._add({"user_id": "u_mario", "leave_type_id": "ferie", "year": NEW, "used_days": 2})
    row = next(r for r in as_mario().get("/api/leave-balances").json() if r["leave_type_id"] == "ferie")
    assert (row["total_days"], row["used_days"]) == (36, 2)


def test_current_behaviour_next_year_request_uses_year_of_approval(new_year, monkeypatch):
    """Documenta il comportamento attuale: conta quando si approva, non quando si e' assenti."""
    set_today(monkeypatch, datetime(base.YEAR, 12, 23))
    add_request(new_year, start_date=f"{NEW}-02-08", end_date=f"{NEW}-02-10")
    review("approved")
    assert used(new_year, base.YEAR) == 23 and new_balances(new_year) == []
