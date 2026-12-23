"""Correzione manuale dei saldi e registro che si puo' solo allungare.

Test unitari: route vere, database finto, data simulata. Oggi e' il 23 dicembre:
Mario ha 26 giorni di ferie, 20 usati, 6 disponibili.
"""

import copy
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import test_leave_types_and_balances as base  # per primo: prepara path e variabili d'ambiente
import auth
import routes.team as team_routes
import server
from test_leave_types_and_balances import db  # noqa: F401
from test_new_year_balances import NEW, new_year, set_today  # noqa: F401

YEAR = base.YEAR
URL = "/api/balance-adjustments"

try:
    import routes.balance_adjustments as adjustments
except ImportError:  # codice precedente: la funzione non esiste e i test falliscono con 404
    adjustments = None


def move_to(monkeypatch, day):
    set_today(monkeypatch, day)
    if adjustments:
        monkeypatch.setattr(adjustments, "datetime", base.leave.datetime)


@pytest.fixture
def december(new_year, monkeypatch):  # noqa: F811
    for module in filter(None, (adjustments, team_routes)):
        monkeypatch.setattr(module, "db", new_year)
    # senza il saldo dell'anno prima ancora, che darebbe un riporto
    balances = new_year.leave_balances
    balances.docs = [b for b in balances.docs if b["year"] == YEAR]
    move_to(monkeypatch, datetime(YEAR, 12, 23, 9))
    return new_year


def app_as(user_id="u_admin", org_id="org_a", role="admin", name="Ada"):
    app = FastAPI()
    for module in (base.leave, base.stats_routes, base.ai_routes, team_routes, adjustments):
        if module:
            app.include_router(module.router)
    app.dependency_overrides[auth.get_current_user] = lambda: {
        "user_id": user_id, "org_id": org_id, "role": role, "name": name}
    return TestClient(app)


def adjust(client=None, **changes):
    return (client or app_as()).post(URL, json={
        "user_id": "u_mario", "leave_type_id": "ferie", "year": YEAR, "days": -5,
        "reason": "Ferie di agosto fatte prima di usare PowerLeave", **changes})


def ferie(client=None):
    rows = (client or app_as()).get("/api/leave-balances").json()
    return next(r for r in rows if r["user_id"] == "u_mario" and r["leave_type_id"] == "ferie")


# ------------------------------------------------------------- correzione
@pytest.mark.parametrize("days,total,remaining", [(-5, 21, 1), (3.5, 29.5, 9.5), (-10, 16, -4)])
def test_adjustment_changes_the_balance(december, days, total, remaining):
    assert ferie()["remaining_days"] == 6
    assert adjust(days=days).status_code == 200
    row = ferie()
    assert (row["total_days"], row["adjusted_days"], row["used_days"], row["remaining_days"]) == (total, days, 20, remaining)
    assert ferie(app_as("u_mario", role="user"))["remaining_days"] == remaining


def test_adjustments_add_up_and_reads_do_not_repeat_them(december):
    adjust(days=-5)
    adjust(days=2, reason="Tolti troppi giorni")
    for url in ("/api/leave-balances", "/api/stats", "/api/ai/team-insights") * 2:
        assert app_as().get(url).status_code == 200
    assert ferie()["adjusted_days"] == -3 and ferie()["remaining_days"] == 3


def test_only_the_chosen_balance_changes(december):
    app_as().get("/api/leave-balances")
    adjust()
    rows = app_as().get("/api/leave-balances").json()
    assert [(r["user_id"], r["leave_type_id"]) for r in rows if r["adjusted_days"]] == [("u_mario", "ferie")]


def test_carry_over_follows_the_adjustment(december, monkeypatch):
    """Il caso per cui serve: senza correzione il 2027 partirebbe con giorni gia' goduti."""
    adjust(days=-4)
    move_to(monkeypatch, datetime(NEW, 1, 1, 9))
    row = ferie()
    assert (row["carried_days"], row["adjusted_days"], row["remaining_days"]) == (2, 0, 32)
    assert adjust(year=NEW, days=1).status_code == 200
    row = ferie()
    assert (row["carried_days"], row["adjusted_days"], row["remaining_days"]) == (2, 1, 33)


def test_balance_not_yet_created_is_created_complete(december):
    december.leave_balances.docs.clear()
    assert adjust().json()["remaining_after"] == 25  # 30 giorni annui dell'azienda, meno 5
    assert ferie()["remaining_days"] == 25


# --------------------------------------------------------------- registro
def test_every_adjustment_is_recorded(december):
    adjust(days=-5, reason="  Ferie di agosto  ")
    adjust(app_as("u_bea", name="Bea"), days=1, reason="Rettifica")
    last, first = app_as().get(URL).json()  # la piu' recente per prima
    assert {k: first[k] for k in ("user_name", "leave_type_name", "year", "days", "remaining_before",
                                  "remaining_after", "reason", "admin_id", "admin_name")} == {
        "user_name": "Mario", "leave_type_name": "Ferie", "year": YEAR, "days": -5, "remaining_before": 6,
        "remaining_after": 1, "reason": "Ferie di agosto", "admin_id": "u_admin", "admin_name": "Ada"}
    assert (last["admin_name"], last["remaining_before"], last["remaining_after"]) == ("Bea", 1, 2)
    assert first["created_at"].startswith(f"{YEAR}-12-23T09:00:00") and first["created_at"][-1] == "Z"


def test_nothing_in_the_app_can_change_or_delete_an_entry(december):
    """Vale per tutta l'app, non solo per queste route."""
    routes = {(m, r.path) for r in server.app.routes if "adjustment" in r.path for m in r.methods}
    assert routes == {("GET", URL), ("POST", URL)}
    entry = adjust().json()
    for method in ("put", "patch", "delete"):
        assert app_as().request(method, f"{URL}/{entry['id']}").status_code == 404
        assert app_as().request(method, URL).status_code == 405
    assert app_as().get(URL).json() == [entry]


def test_register_survives_changes_and_removals(december, monkeypatch):
    before = [adjust().json()]
    app_as().put("/api/leave-types/ferie", json={"name": "Vacanze", "days_per_year": 10})
    app_as().put("/api/team/u_mario", json={"name": "Altro nome"})
    assert app_as().get(URL).json() == before

    def delete(coll):
        async def run(flt):
            found = coll._find(flt)
            coll.docs = [d for d in coll.docs if d not in found]
            return base.SimpleNamespace(deleted_count=len(found))
        return run
    monkeypatch.setattr(december.users, "delete_one", delete(december.users), raising=False)
    for coll in (december.leave_balances, december.leave_requests):
        monkeypatch.setattr(coll, "delete_many", delete(coll), raising=False)
    assert app_as().delete("/api/team/u_mario").status_code == 200
    assert app_as().get(URL).json() == before


def test_balance_cannot_drift_from_the_register(december):
    """Se il saldo viene alterato senza passare dal registro, la lettura lo riallinea."""
    adjust()
    ferie()
    december.leave_balances._find({"user_id": "u_mario", "leave_type_id": "ferie", "year": YEAR})[0]["adjusted_days"] = 99
    assert ferie()["adjusted_days"] == -5


# ---------------------------------------------------------------- rifiuti
@pytest.mark.parametrize("changes,status", [
    ({"reason": ""}, 422), ({"reason": "   \n"}, 422), ({"reason": "x" * 501}, 422),
    ({"days": 0}, 422), ({"days": 367}, 422), ({"days": -367}, 422), ({"days": "NaN"}, 422), ({"days": "inf"}, 422),
    ({"year": YEAR - 1}, 422), ({"year": NEW}, 422),
    ({"user_id": "u_b"}, 404), ({"user_id": "nessuno"}, 404), ({"leave_type_id": "nessuno"}, 404),
])
def test_invalid_adjustments_change_nothing(december, changes, status):
    ferie()
    before = copy.deepcopy(december.leave_balances.docs)
    resp = adjust(**changes)
    assert resp.status_code == status and isinstance(resp.json()["detail"], str)
    assert resp.json()["detail"] != "Not Found"
    assert december.balance_adjustments.docs == [] and december.leave_balances.docs == before


def test_missing_reason_is_refused(december):
    resp = app_as().post(URL, json={"user_id": "u_mario", "leave_type_id": "ferie", "year": YEAR, "days": -5})
    assert resp.status_code == 422 and "motivo" in resp.json()["detail"]


def test_employees_can_neither_adjust_nor_read_the_register(december):
    mario = app_as("u_mario", role="user")
    assert adjust(mario).status_code == 403 and mario.get(URL).status_code == 403
    assert december.balance_adjustments.docs == []


def test_companies_do_not_see_each_other(december):
    adjust()
    other = app_as("u_x", org_id="org_b")
    assert adjust(other).status_code == 404
    assert other.get(URL).json() == [] and len(app_as().get(URL).json()) == 1


def test_entries_are_dated_after_the_ones_they_follow(december, monkeypatch):
    """Una correzione iniziata prima ma registrata dopo un'altra non deve comparire prima."""
    real = adjustments.init_leave_balances

    async def another_one_meanwhile(*args):
        monkeypatch.setattr(adjustments, "init_leave_balances", real)
        move_to(monkeypatch, datetime(YEAR, 12, 23, 9, 1))
        assert adjust(days=-1).status_code == 200
        move_to(monkeypatch, datetime(YEAR, 12, 23, 9, 2))
        await real(*args)
    monkeypatch.setattr(adjustments, "init_leave_balances", another_one_meanwhile)
    assert adjust(days=-2).status_code == 200
    entries = app_as().get(URL).json()
    assert [(e["seq"], e["remaining_before"]) for e in entries] == [(2, 5), (1, 6)]
    assert entries[0]["created_at"] > entries[1]["created_at"]


def test_simultaneous_adjustments_do_not_overlap(december, monkeypatch):
    coll = december.balance_adjustments
    real = coll.insert_one

    async def other_admin_first(doc):
        monkeypatch.setattr(coll, "insert_one", real)
        await real({**doc, "admin_name": "Bea"})
        return await real(doc)
    monkeypatch.setattr(coll, "insert_one", other_admin_first)
    assert adjust().status_code == 409
    assert ferie()["adjusted_days"] == -5 and len(app_as().get(URL).json()) == 1
