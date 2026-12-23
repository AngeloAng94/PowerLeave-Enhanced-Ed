"""Riporto dei giorni non goduti nel passaggio d'anno.

Test unitari: route vere, database finto, data portata al 1° gennaio.
Mario: 26 giorni di ferie l'anno prima, 20 usati; l'azienda ne da' 30 all'anno.
"""

from datetime import datetime

import pytest

import test_leave_types_and_balances as base
from test_leave_types_and_balances import add_request, client, db, review  # noqa: F401
from test_new_year_balances import NEW, as_mario, new_year, set_today  # noqa: F401


def ferie(c=None):
    rows = (c or as_mario()).get("/api/leave-balances").json()
    row = next(r for r in rows if r["leave_type_id"] == "ferie" and r["user_id"] == "u_mario")
    return row["carried_days"], row["total_days"], row["remaining_days"]


def last_year(db, **values):  # noqa: F811
    db.leave_balances._find({"user_id": "u_mario", "leave_type_id": "ferie", "year": base.YEAR})[0].update(values)


def set_type(type_id, **values):
    assert client().put(f"/api/leave-types/{type_id}", json=values).status_code == 200


def test_unused_days_are_carried_over(new_year):  # noqa: F811
    assert ferie() == (6, 36, 36)


def test_half_days_are_carried_over(new_year):  # noqa: F811
    last_year(new_year, used_days=20.5)
    assert ferie() == (5.5, 35.5, 35.5)


def test_overused_year_carries_no_debt(new_year):  # noqa: F811
    last_year(new_year, used_days=28)
    assert ferie() == (0, 30, 30)


def test_only_vacation_is_carried_over_by_default(new_year):  # noqa: F811
    for type_id, days in (("permesso", 32), ("malattia", 180)):
        new_year.leave_balances._add({"user_id": "u_mario", "org_id": "org_a", "leave_type_id": type_id,
                                      "year": base.YEAR, "total_days": days, "used_days": 0})
    rows = as_mario().get("/api/leave-balances").json()
    assert {r["leave_type_id"]: r["carried_days"] for r in rows} == {
        "ferie": 6, "permesso": 0, "malattia": 0, "maternita": 0}
    defaults = {t["id"]: t["carry_over"] for t in client().get("/api/leave-types").json()}
    assert defaults == {"ferie": True, "permesso": False, "malattia": False, "maternita": False}


def test_company_can_turn_it_off_and_on(new_year):  # noqa: F811
    assert ferie() == (6, 36, 36)
    set_type("ferie", carry_over=False)
    assert ferie() == (0, 30, 30)
    set_type("ferie", carry_over=True)
    assert ferie() == (6, 36, 36)


def test_setting_of_one_company_does_not_affect_another(new_year):  # noqa: F811
    new_year.leave_balances._add({"user_id": "u_b", "org_id": "org_b", "leave_type_id": "ferie",
                                  "year": base.YEAR, "total_days": 26, "used_days": 25})
    set_type("ferie", carry_over=False)
    rows = client("org_b").get("/api/leave-balances").json()
    assert next(r["carried_days"] for r in rows if r["leave_type_id"] == "ferie") == 1


def test_december_request_rejected_in_january_is_carried_over(new_year):  # noqa: F811
    assert ferie()[0] == 6
    add_request(new_year, status="approved", balance_charge={"year": base.YEAR, "days": 3})
    review("rejected")
    assert ferie() == (9, 39, 39)


def test_balances_already_created_without_carry_over_are_completed(new_year):  # noqa: F811
    # l'anno nuovo e' gia' iniziato con la versione precedente dell'app
    new_year.leave_balances._add({"user_id": "u_mario", "org_id": "org_a", "leave_type_id": "ferie",
                                  "year": NEW, "total_days": 30, "used_days": 4})
    assert ferie() == (6, 36, 32)


def test_repeated_reads_do_not_add_up(new_year):  # noqa: F811
    for url in ("/api/leave-balances", "/api/stats", "/api/ai/team-insights") * 2:
        assert client().get(url).status_code == 200
    assert ferie() == (6, 36, 36) and ferie(client()) == (6, 36, 36)


def test_carry_over_accumulates_year_after_year(new_year, monkeypatch):  # noqa: F811
    assert ferie()[0] == 6
    set_today(monkeypatch, datetime(NEW + 1, 1, 1, 9))
    assert ferie() == (36, 66, 66)


def test_new_custom_type_can_enable_it(new_year):  # noqa: F811
    created = client().post("/api/leave-types", json={"name": "ROL", "days_per_year": 9, "carry_over": True}).json()
    assert created["carry_over"] is True
    assert client().post("/api/leave-types", json={"name": "Studio"}).json()["carry_over"] is False


@pytest.mark.parametrize("used_days,at_risk", [(0, False), (31, True)])
def test_insights_count_carried_days(new_year, used_days, at_risk):  # noqa: F811
    ferie()
    new_year.leave_balances._find({"user_id": "u_mario", "leave_type_id": "ferie", "year": NEW})[0]["used_days"] = used_days
    risk = client().get("/api/ai/team-insights").json()["risk_employees"]
    assert [r["remaining_days"] for r in risk if r["user_name"] == "Mario"] == ([5] if at_risk else [])
