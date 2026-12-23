"""Addebito dei giorni sull'anno dell'assenza, diviso se la richiesta attraversa Capodanno.

Test unitari: route vere, database finto, data simulata.
Mario: 26 giorni di ferie l'anno prima, 20 usati; l'azienda ne da' 30 all'anno.
"""

import asyncio
from datetime import date, datetime

import pytest

import test_leave_types_and_balances as base
from test_carry_over import ferie
from test_leave_types_and_balances import add_request, client, db, review, used  # noqa: F401
from test_new_year_balances import NEW, as_mario, new_balances, new_year, set_today  # noqa: F401

OLD = base.YEAR


@pytest.fixture
def december(new_year, monkeypatch):  # noqa: F811
    """Come new_year, ma oggi e' il 23 dicembre: i saldi dell'anno dopo non esistono."""
    set_today(monkeypatch, datetime(OLD, 12, 23, 9))
    return new_year


def across(db, **extra):  # noqa: F811
    """Dal 30/12 al 3/1: 2 giorni nell'anno vecchio, 3 nel nuovo."""
    add_request(db, start_date=f"{OLD}-12-30", end_date=f"{NEW}-01-03", days=5, **extra)


def recorded(db):  # noqa: F811
    return db.leave_requests.docs[0]["balance_charge"]


# ------------------------------------------------------------- divisione
@pytest.mark.parametrize("hours,old,new", [(8, 2, 3), (4, 1, 1.5)])
def test_request_across_new_year_is_split(december, hours, old, new):
    across(december, hours=hours)
    assert review("approved").status_code == 200
    assert recorded(december) == [{"year": OLD, "days": old}, {"year": NEW, "days": new}]
    assert used(december, OLD) == 20 + old and used(december, NEW) == new


def test_split_does_not_depend_on_when_it_is_approved(new_year):  # noqa: F811
    across(new_year)
    review("approved")
    assert used(new_year, OLD) == 22 and used(new_year, NEW) == 3


def test_split_request_is_given_back_to_both_years(december, monkeypatch):
    across(december)
    review("approved")
    set_today(monkeypatch, datetime(NEW, 1, 2))
    review("rejected")
    assert used(december, OLD) == 20 and used(december, NEW) == 0
    assert recorded(december) is None
    review("rejected")
    assert used(december, OLD) == 20 and used(december, NEW) == 0


def test_approving_a_split_request_twice_charges_once(december):
    across(december)
    review("approved")
    review("approved")
    assert used(december, OLD) == 22 and used(december, NEW) == 3


@pytest.mark.parametrize("start,end,days,charge", [
    ("12-31", None, 1, [{"year": OLD, "days": 1}]),
    (None, "01-01", 1, [{"year": NEW, "days": 1}]),
    ("12-31", "01-01", 2, [{"year": OLD, "days": 1}, {"year": NEW, "days": 1}]),
    ("12-31", "1-5", 6, [{"year": OLD, "days": 1}, {"year": NEW, "days": 5}]),  # accettato alla creazione
])
def test_edges_of_the_year(december, start, end, days, charge):
    start = f"{OLD}-{start}" if start else f"{NEW}-{end}"
    end = f"{NEW}-{end}" if end else start
    add_request(december, start_date=start, end_date=end, days=days)
    assert review("approved").status_code == 200
    assert recorded(december) == charge


def test_request_longer_than_a_year_touches_three_years(december):
    add_request(december, start_date=f"{OLD}-12-31", end_date=f"{NEW + 1}-01-01", days=367)
    review("approved")
    charges = recorded(december)
    in_between = (date(NEW + 1, 1, 1) - date(NEW, 1, 1)).days
    assert [(c["year"], c["days"]) for c in charges] == [(OLD, 1), (NEW, in_between), (NEW + 1, 1)]


# ----------------------------------------------- richieste gia' approvate
@pytest.mark.parametrize("charged_year", [OLD, NEW])
def test_old_format_is_given_back_to_the_year_it_was_taken_from(new_year, charged_year):  # noqa: F811
    """Tutti e 5 i giorni erano su un anno solo: li' devono tornare, senza divisione."""
    ferie()
    new_year.leave_balances._find({"user_id": "u_mario", "leave_type_id": "ferie", "year": NEW})[0]["used_days"] = 10
    across(new_year, status="approved", balance_charge={"year": charged_year, "days": 5})
    review("rejected")
    assert used(new_year, OLD) == (15 if charged_year == OLD else 20)
    assert used(new_year, NEW) == (5 if charged_year == NEW else 10)


def test_oldest_requests_without_charge_go_back_to_year_of_approval(new_year):  # noqa: F811
    ferie()
    across(new_year, status="approved", reviewed_at=datetime(OLD, 12, 20))
    review("rejected")
    assert used(new_year, OLD) == 15 and used(new_year, NEW) == 0


def test_old_format_reapproved_uses_the_new_rule(december):
    across(december, status="approved", balance_charge={"year": OLD, "days": 5})
    review("rejected")
    review("approved")
    assert used(december, OLD) == 17 and used(december, NEW) == 3  # 20 - 5 + 2


def test_reading_does_not_recalculate_already_approved_requests(new_year):  # noqa: F811
    across(new_year, status="approved", balance_charge={"year": OLD, "days": 5})
    ferie()
    review("approved")
    assert used(new_year, OLD) == 20 and used(new_year, NEW) == 0
    assert recorded(new_year) == {"year": OLD, "days": 5}


def test_closure_leave_approved_again_is_given_back(december):
    """Riapprovare un'assenza da chiusura la addebita: rifiutandola i giorni devono tornare."""
    across(december, status="rejected", is_closure_leave=True)
    review("approved")
    review("rejected")
    assert used(december, OLD) == 20 and used(december, NEW) == 0


# --------------------------------------------------- saldo dell'anno futuro
def test_future_balance_is_created_complete_and_once(december, monkeypatch):
    across(december)
    review("approved")
    (created,) = new_balances(december)
    assert created["_id"] == base.database.balance_id("u_mario", "ferie", NEW)
    assert (created["org_id"], created["total_days"], created["used_days"]) == ("org_a", 30, 3)
    # a gennaio la lettura aggiunge gli altri tipi e il riporto (26 - 22), senza doppioni
    set_today(monkeypatch, datetime(NEW, 1, 1, 9))
    assert ferie() == (4, 34, 31)
    assert len([b for b in new_balances(december) if b["user_id"] == "u_mario"]) == 4


def test_future_balance_created_meanwhile_is_not_duplicated(december, monkeypatch):
    coll = december.leave_balances
    real = coll.update_one

    async def created_meanwhile(flt, update, upsert=False):
        if upsert and flt["year"] == NEW:
            monkeypatch.setattr(coll, "update_one", real)
            await base.database._fill_balances("org_a", ["u_mario"], NEW)
            raise base.DuplicateKeyError("E11000")
        return await real(flt, update, upsert)
    monkeypatch.setattr(coll, "update_one", created_meanwhile)
    across(december)
    assert review("approved").status_code == 200
    assert used(december, NEW) == 3
    assert len(december.leave_balances._find({"user_id": "u_mario", "leave_type_id": "ferie", "year": NEW})) == 1


def test_days_changed_in_december_apply_to_early_created_balances(december, monkeypatch):
    """Chi ha gia' ferie approvate per l'anno dopo non resta con i giorni vecchi."""
    across(december)
    review("approved")
    december.leave_balances._add({"user_id": "u_b", "org_id": "org_b", "leave_type_id": "ferie",
                                  "year": NEW, "total_days": 26, "used_days": 1})
    assert client().put("/api/leave-types/ferie", json={"days_per_year": 28}).status_code == 200
    set_today(monkeypatch, datetime(NEW, 1, 1, 9))
    asyncio.run(base.database.ensure_org_balances("org_a", NEW))
    totals = {b["user_id"]: b["total_days"] for b in new_balances(december) if b["leave_type_id"] == "ferie"}
    assert totals == {"u_mario": 28, "u_anna": 28, "u_b": 26}
    # l'anno gia' iniziato non cambia, come prima
    assert december.leave_balances._find({"user_id": "u_mario", "year": OLD})[0]["total_days"] == 26


# ---------------------------------------------------------------- riporto
def test_december_request_approved_in_january_reduces_carry_over(new_year):  # noqa: F811
    assert ferie() == (6, 36, 36)
    add_request(new_year, start_date=f"{OLD}-12-28", end_date=f"{OLD}-12-30")
    review("approved")
    assert used(new_year, OLD) == 23 and used(new_year, NEW) == 0
    assert ferie() == (3, 33, 33)
    review("rejected")
    assert ferie() == (6, 36, 36)


def test_split_request_approved_in_january_changes_both(new_year):  # noqa: F811
    assert ferie() == (6, 36, 36)
    across(new_year)
    review("approved")
    assert ferie() == (4, 34, 31)
