"""Nessuna richiesta sparisce, anche oltre le ultime 50.

Schermate, grafici ed esportazione CSV usano /api/leave-requests senza parametri:
quello che manca li' non si vede da nessuna parte.
Test unitari: route vere e database finto.
"""

from datetime import datetime, timedelta

import pytest

import test_leave_types_and_balances as base  # per primo: prepara path e variabili d'ambiente
import auth
import routes.calendar as calendar_routes
from test_leave_types_and_balances import YEAR, client, db, migrate  # noqa: F401

URL = "/api/leave-requests"
FIRST = datetime(YEAR, 1, 1)


def add(db, n, user_id="u_mario", org_id="org_a", prefix="r", **extra):  # noqa: F811
    """n richieste, una al minuto: r0000 e' la piu' vecchia."""
    for i in range(n):
        db.leave_requests._add({
            "id": f"{prefix}{i:04}", "user_id": user_id, "user_name": "Mario", "org_id": org_id,
            "leave_type_id": "ferie", "leave_type_name": "Ferie", "start_date": f"{YEAR}-06-10",
            "end_date": f"{YEAR}-06-10", "days": 1, "hours": 8, "status": "approved",
            "created_at": FIRST + timedelta(minutes=i), **extra})


def ids(rows):
    return [r["id"] for r in rows]


def mario():
    c = client()
    c.app.dependency_overrides[auth.get_current_user] = lambda: {
        "user_id": "u_mario", "org_id": "org_a", "role": "user", "name": "Mario"}
    return c


# ------------------------------------------------------------------ elenco
@pytest.mark.parametrize("n", [50, 51, 1200])
def test_admin_gets_every_request_newest_first(db, n):  # noqa: F811
    add(db, n)
    assert ids(client().get(URL).json()) == [f"r{i:04}" for i in reversed(range(n))]


def test_oldest_pending_request_is_still_there_to_approve(db):  # noqa: F811
    add(db, 60)
    db.leave_requests.docs[0]["status"] = "pending"
    assert [r["id"] for r in client().get(URL).json() if r["status"] == "pending"] == ["r0000"]


def test_filters_are_not_cut_either(db):  # noqa: F811
    add(db, 70, status="pending")
    add(db, 80, prefix="a", user_id="u_anna")
    assert len(client().get(f"{URL}?filter_status=pending").json()) == 70
    assert len(client().get(f"{URL}?user_id=u_anna").json()) == 80


def test_everyone_sees_only_what_they_should(db):  # noqa: F811
    add(db, 60)
    add(db, 60, prefix="a", user_id="u_anna")
    add(db, 60, prefix="b", user_id="u_b", org_id="org_b")
    own = mario().get(f"{URL}?user_id=u_anna").json()
    assert len(own) == 60 and {r["user_id"] for r in own} == {"u_mario"}
    assert {r["org_id"] for r in client().get(URL).json()} == {"org_a"} and len(client().get(URL).json()) == 120


# ------------------------------------------------------------------ pagine
@pytest.mark.parametrize("params,size", [("page_size=30&", 30), ("", 50)])
def test_pages_cover_everything_once_even_with_equal_dates(db, params, size):  # noqa: F811
    add(db, 120, created_at=FIRST)  # come le assenze create insieme da una chiusura
    seen, page = [], 1
    while rows := client().get(f"{URL}?{params}page={page}").json():
        assert len(rows) <= size
        db.leave_requests.docs.reverse()  # l'ordine nel database non e' garantito
        seen += ids(rows)
        page += 1
    assert len(seen) == 120 and len(set(seen)) == 120


def test_page_size_alone_returns_the_newest(db):  # noqa: F811
    add(db, 60)
    assert ids(client().get(f"{URL}?page_size=2").json()) == ["r0059", "r0058"]


# ------------------------------------------------- insight, report, calendario
def test_insights_see_requests_beyond_the_first_thousand(db):  # noqa: F811
    migrate()
    add(db, 1000, start_date=f"{YEAR}-01-10", end_date=f"{YEAR}-01-10")
    day = (datetime.now() + timedelta(days=20)).strftime("%Y-%m-%d")
    add(db, 2, prefix="new", start_date=day, end_date=day)
    assert day in [c["date"] for c in client().get("/api/ai/team-insights").json()["conflicts"]]


def test_monthly_report_counts_every_request(db, monkeypatch):  # noqa: F811
    add(db, 620)
    db.stats = base.Collection()
    seen = []

    async def fake_report(_year, _month, _stats, requests, _org):
        seen.append(len(requests))
        return "ok"
    monkeypatch.setattr(base.ai_routes, "is_ai_enabled", lambda: True)
    monkeypatch.setattr(base.ai_routes, "generate_monthly_report", fake_report)
    assert client().get(f"/api/ai/monthly-report/{YEAR}/6").status_code == 200
    assert seen == [620]


def test_calendar_shows_every_absence_of_the_month(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(calendar_routes, "db", db)
    add(db, 230)
    c = client()
    c.app.include_router(calendar_routes.router)
    assert len(c.get(f"/api/calendar/monthly?year={YEAR}&month=6").json()) == 230
