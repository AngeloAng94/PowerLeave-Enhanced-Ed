"""Un admin vede i saldi di tutti i dipendenti, non solo dei primi 12 (50 righe / 4 tipi).

Test unitari: route vere e database finto.
"""

import pytest

from test_leave_types_and_balances import IDS, YEAR, client, db, migrate  # noqa: F401


def company(db, employees):  # noqa: F811
    """Azienda con `employees` dipendenti (Mario compreso); in un'altra azienda c'e' un estraneo."""
    migrate()
    for i in range(1, employees):
        db.users._add({"user_id": f"u_{i:03}", "org_id": "org_a", "name": f"Dipendente {i:03}"})
    db.users._add({"user_id": "u_b", "org_id": "org_b", "name": "Estranea"})
    client("org_b").get("/api/leave-balances")
    client().get("/api/leave-balances")  # crea i saldi
    db.leave_balances.docs = [b for b in db.leave_balances.docs if b["year"] == YEAR]


def pairs(rows):
    return [(r["user_id"], r["leave_type_id"]) for r in rows]


@pytest.mark.parametrize("employees", [12, 13, 100])
def test_admin_sees_every_employee(db, employees):  # noqa: F811
    company(db, employees)
    rows = client().get("/api/leave-balances").json()
    people = {"u_mario"} | {f"u_{i:03}" for i in range(1, employees)}
    assert len(rows) == employees * 4
    assert set(pairs(rows)) == {(u, t) for u in people for t in IDS}
    assert all(r["user_name"] and r["leave_type_name"] for r in rows)


def test_employee_with_many_types_sees_all_of_them(db):  # noqa: F811
    migrate()
    for i in range(60):
        db.leave_types._add({"id": f"t{i}", "org_id": "org_a", "name": f"Tipo {i}", "color": "#111111", "days_per_year": 1})
    c = client(role="user")
    c.app.dependency_overrides[next(iter(c.app.dependency_overrides))] = lambda: {
        "user_id": "u_mario", "org_id": "org_a", "role": "user", "name": "Mario"}
    rows = c.get("/api/leave-balances").json()
    assert len(rows) == 64 and {r["user_id"] for r in rows} == {"u_mario"}


@pytest.mark.parametrize("params,size", [("page_size=30&", 30), ("", 50)])
def test_pages_still_work_and_cover_everything_once(db, params, size):  # noqa: F811
    company(db, 20)
    pages, page = [], 1
    while rows := client().get(f"/api/leave-balances?{params}page={page}").json():
        assert len(rows) <= size
        db.leave_balances.docs.reverse()  # l'ordine nel database non e' garantito
        pages += pairs(rows)
        page += 1
    assert len(pages) == 80 and len(set(pages)) == 80


def test_utilization_counts_every_employee(db):  # noqa: F811
    company(db, 260)  # 1040 saldi: prima si fermava a 1000
    for b in db.leave_balances._find({"org_id": "org_a"}):
        b.update(total_days=10, used_days=0)
    for b in db.leave_balances._find({"org_id": "org_a"})[-40:]:
        b["used_days"] = 260  # 40 x 260 su 10400 giorni totali
    assert client().get("/api/stats").json()["utilization_rate"] == 100


def test_insights_include_employees_beyond_the_first_ones(db):  # noqa: F811
    company(db, 130)  # 520 saldi: prima si fermava a 500
    db.leave_balances._find({"user_id": "u_129", "leave_type_id": "ferie"})[0]["used_days"] = 25
    risk = client().get("/api/ai/team-insights").json()["risk_employees"]
    assert [r["user_name"] for r in risk] == ["Dipendente 129"]
