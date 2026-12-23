"""IA: provider da configurazione, dati minimizzati, attivazione, tetto, registro, isolamento.

Test unitari: route e servizi veri, provider simulato (nessuna chiamata reale) e database finto.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import test_leave_types_and_balances as base  # per primo: prepara path e variabili d'ambiente
from test_leave_types_and_balances import YEAR, db  # noqa: F401
import auth
from rate_limit import limiter

REPORT = f"/api/ai/monthly-report/{YEAR}/6"
SETTINGS = "/api/ai/settings"
KEYS = {"openai": "sk-finta-openai", "openrouter": "sk-or-finta"}
ENV = ("AI_PROVIDER", "AI_MODEL", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "OPENROUTER_PROVIDERS",
       "OPENROUTER_BASE_URL", "AI_MONTHLY_CALLS_PER_ORG")
TEXT = f"A giugno {YEAR} sono arrivate 3 richieste."


class Collection(base.Collection):
    def _find(self, flt):
        limits = {k: v["$lt"] for k, v in flt.items() if isinstance(v, dict) and "$lt" in v and "$gte" not in v}
        rest = {k: v for k, v in flt.items() if k not in limits}
        return [d for d in super()._find(rest) if all(d.get(k, 0) < n for k, n in limits.items())]


@pytest.fixture
def ai(db, monkeypatch):  # noqa: F811
    """Provider finto: registra le richieste HTTP e risponde con `status` e `body`."""
    import ai_governance
    import ai_provider
    for name in ENV:
        monkeypatch.delenv(name, raising=False)
    db.ai_audit, db.ai_usage = Collection(), Collection()
    monkeypatch.setattr(ai_governance, "db", db)
    fake = SimpleNamespace(calls=[], status=200, body=None, text=TEXT, finish="stop", usage=None, down=False)

    def handler(request):
        fake.calls.append(request)
        if fake.down:
            raise httpx.ConnectTimeout("giu'")
        return httpx.Response(fake.status, json=fake.body or {
            "model": "modello-usato", "choices": [{"message": {"content": fake.text}, "finish_reason": fake.finish}],
            "usage": fake.usage or {"prompt_tokens": 1000, "completion_tokens": 100}})
    monkeypatch.setattr(ai_provider, "HTTP_TRANSPORT", httpx.MockTransport(handler))
    limiter.reset()

    def use(provider="openai", **env):
        monkeypatch.setenv("AI_PROVIDER", provider)
        monkeypatch.setenv(f"{provider.upper()}_API_KEY", KEYS[provider])
        for name, value in env.items():
            monkeypatch.setenv(name, value)
    fake.use = use
    fake.sent = lambda i=-1: json.loads(fake.calls[i].content)
    for org in ("org_a", "org_b"):
        add(db, org, "Mario", "ferie", 5)
        add(db, org, "Anna", "permesso", 1, hours=4)
        add(db, org, "Anna", "ferie", 2, status="pending")
    yield fake
    limiter.reset()


def add(db, org, name, type_id, days, status="approved", **extra):  # noqa: F811
    db.leave_requests._add({
        "id": f"{org}{len(db.leave_requests.docs)}", "org_id": org, "user_id": name.lower(), "user_name": name,
        "leave_type_id": type_id, "leave_type_name": type_id.title(), "start_date": f"{YEAR}-06-10",
        "end_date": f"{YEAR}-06-10", "days": days, "hours": 8, "status": status,
        "notes": "nota riservata", "created_at": datetime.now(timezone.utc), **extra})


def client(org="org_a", role="admin"):
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(base.ai_routes.router)
    app.dependency_overrides[auth.get_current_user] = lambda: {
        "user_id": f"{role}_{org}", "org_id": org, "role": role, "name": f"Capo {org}"}
    return TestClient(app)


def turn_on(org="org_a"):
    assert client(org).put(SETTINGS, json={"enabled": True}).status_code == 200


# --------------------------------------------------------------- provider
def test_default_provider_is_openai_with_current_model(ai):
    ai.use()
    turn_on()
    resp = client().post(REPORT)
    assert resp.status_code == 200 and resp.json()["report"] == TEXT
    assert str(ai.calls[0].url) == "https://api.openai.com/v1/chat/completions"
    assert ai.calls[0].headers["authorization"] == f"Bearer {KEYS['openai']}"
    assert ai.sent()["model"] == "gpt-4o-mini" and "provider" not in ai.sent()


def test_provider_defaults_when_only_key_is_set(ai, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEYS["openai"])  # come su Render oggi: nessuna nuova variabile
    body = client().get(SETTINGS).json()
    assert (body["configured"], body["provider"], body["model"]) == (True, "OpenAI", "gpt-4o-mini")


def test_openrouter_uses_haiku_and_requires_zero_data_retention(ai):
    ai.use("openrouter")
    turn_on()
    assert client().post(REPORT).status_code == 200
    assert str(ai.calls[0].url) == "https://openrouter.ai/api/v1/chat/completions"
    assert ai.calls[0].headers["authorization"] == f"Bearer {KEYS['openrouter']}"
    assert ai.sent()["model"] == "anthropic/claude-haiku-5.5"
    assert ai.sent()["provider"] == {"zdr": True, "data_collection": "deny"}


def test_openrouter_allowlist_model_and_region_from_config(ai):
    ai.use("openrouter", OPENROUTER_PROVIDERS="amazon-bedrock, google-vertex", AI_MODEL="altro/modello",
           OPENROUTER_BASE_URL="https://eu.openrouter.ai/api/v1")
    turn_on()
    client().post(REPORT)
    assert ai.calls[0].url.host == "eu.openrouter.ai" and ai.sent()["model"] == "altro/modello"
    assert ai.sent()["provider"] == {"zdr": True, "data_collection": "deny", "only": ["amazon-bedrock", "google-vertex"]}


@pytest.mark.parametrize("provider,wrong_key", [("openrouter", "OPENAI_API_KEY"), ("openai", "OPENROUTER_API_KEY")])
def test_key_of_other_provider_is_never_used(ai, monkeypatch, provider, wrong_key):
    monkeypatch.setenv("AI_PROVIDER", provider)
    monkeypatch.setenv(wrong_key, "sk-altra")
    assert client().get(SETTINGS).json()["missing"] == [f"{provider.upper()}_API_KEY"]
    assert client().post(REPORT).status_code == 503 and ai.calls == []


def test_unknown_provider_is_not_replaced_silently(ai, monkeypatch):
    ai.use()
    monkeypatch.setenv("AI_PROVIDER", "sconosciuto")
    body = client().get(SETTINGS).json()
    assert body["configured"] is False and body["missing"] == ["AI_PROVIDER"]
    assert client().post(REPORT).status_code == 503


# ------------------------------------------------------------ errori visibili
@pytest.mark.parametrize("provider", ["openai", "openrouter"])
@pytest.mark.parametrize("status,words", [(401, "chiave"), (402, "credito"), (404, "Zero Data Retention"),
                                          (429, "sovraccarico"), (500, "non risponde")])
def test_provider_errors_are_shown_and_logged(ai, db, caplog, provider, status, words):  # noqa: F811
    ai.use(provider)
    turn_on()
    ai.status, ai.body = status, {"error": {"message": "dettaglio interno", "code": status}}
    resp = client().post(REPORT)
    assert resp.status_code == 502 and words in resp.json()["detail"]
    assert db.ai_audit.docs[-1]["outcome"] == "error"
    assert "dettaglio interno" not in resp.text + caplog.text


def test_network_error_empty_and_truncated_text_are_errors(ai):
    ai.use("openrouter")
    turn_on()
    ai.down = True
    assert "non risponde" in client().post(REPORT).json()["detail"]
    ai.down, ai.text = False, ""
    assert client().post(REPORT).status_code == 502
    ai.text, ai.finish = "A giugno sono", "length"
    assert client().post(REPORT).status_code == 502


def test_openrouter_error_inside_http_200(ai):
    ai.use("openrouter")
    turn_on()
    ai.body = {"error": {"code": 402, "message": "x"}}
    assert "credito" in client().post(REPORT).json()["detail"]


# ------------------------------------------------------------- minimizzazione
def test_prompt_has_only_totals_and_no_health_data(ai, db):  # noqa: F811
    db.organizations.docs[0]["name"] = "Rossi Costruzioni"
    add(db, "org_a", "Lucia", "malattia", 37, notes="ricovero")
    add(db, "org_a", "Lucia", "maternita", 41)
    add(db, "org_a", "Lucia", "visite-oncologiche", 43)
    ai.use("openrouter")
    turn_on()
    numbers = client().post(REPORT).json()["numbers"]
    sent = ai.calls[0].content.decode().lower()
    for secret in ("mario", "anna", "lucia", "nota riservata", "ricovero", "malatt", "matern", "oncolog",
                   "rossi", "37", "41", "43", "org_a"):
        assert secret not in sent
    assert numbers == {"richieste": 3, "approvate": 2, "in_attesa": 1, "rifiutate": 0, "giorni_ferie_approvati": 5,
                       "giorni_permesso_approvati": 0.5, "ferie_usate_nell_anno_percentuale": 0}


def test_month_with_only_health_leave_calls_nobody(ai, db):  # noqa: F811
    db.leave_requests.docs.clear()
    add(db, "org_a", "Lucia", "malattia", 3)
    ai.use()
    turn_on()
    assert client().post(REPORT).status_code == 404 and ai.calls == []


def test_text_with_invented_numbers_is_discarded(ai):
    ai.use()
    turn_on()
    ai.text = "Sono arrivate 3 richieste, il 66% approvate."
    resp = client().post(REPORT)
    assert resp.status_code == 502 and "numeri diversi" in resp.json()["detail"]


def test_notes_never_leave_the_server_for_suggestions(ai):
    ai.use()
    turn_on()
    resp = client(role="user").post("/api/ai/suggest-leave-type", json={"notes": "Ho la febbre"})
    assert resp.json()["suggestion"]["suggested_type_id"] == "malattia"
    assert client(role="user").post("/api/ai/suggest-leave-type", json={"notes": "nulla di che"}).json() == {"suggestion": None}
    assert ai.calls == []


# ------------------------------------------------------- attivazione e tetto
def test_off_until_an_admin_turns_it_on(ai):
    ai.use()
    resp = client().post(REPORT)
    assert resp.status_code == 409 and "non è attiva" in resp.json()["detail"] and ai.calls == []
    turn_on()
    assert client().post(REPORT).status_code == 200
    client().put(SETTINGS, json={"enabled": False})
    assert client().post(REPORT).status_code == 409 and len(ai.calls) == 1


def test_reading_pages_never_calls_the_model(ai):
    ai.use()
    turn_on()
    client().get(SETTINGS)
    assert client().get(REPORT).status_code == 405
    client().get("/api/ai/team-insights")
    assert ai.calls == []


def test_employees_cannot_generate_or_configure(ai):
    ai.use()
    turn_on()
    c = client(role="user")
    assert [c.post(REPORT).status_code, c.get(SETTINGS).status_code,
            c.put(SETTINGS, json={"enabled": False}).status_code] == [403, 403, 403]


def test_monthly_cap_stops_calls_with_clear_message(ai, db):  # noqa: F811
    ai.use(AI_MONTHLY_CALLS_PER_ORG="2")
    turn_on()
    assert [client().post(REPORT).status_code for _ in range(2)] == [200, 200]
    resp = client().post(REPORT)
    assert resp.status_code == 409 and "tetto di 2" in resp.json()["detail"]
    assert len(ai.calls) == 2 and db.ai_audit.docs[-1]["outcome"] == "limit"
    db.ai_usage.docs[0]["_id"] = "org_a:2020-01"  # mese nuovo: si riparte
    assert client().post(REPORT).status_code == 200


def test_cap_zero_stops_everything(ai):
    ai.use(AI_MONTHLY_CALLS_PER_ORG="0")
    turn_on()
    assert client().post(REPORT).status_code == 409 and ai.calls == []


def test_failed_calls_without_tokens_do_not_consume_the_cap(ai):
    ai.use()
    turn_on()
    ai.status = 500
    client().post(REPORT)
    assert client().get(SETTINGS).json()["calls_this_month"] == 0
    ai.status, ai.text = 200, "Inventato: 999"  # token consumati: conta
    client().post(REPORT)
    assert client().get(SETTINGS).json()["calls_this_month"] == 1


def test_generation_is_rate_limited(ai):
    ai.use()
    turn_on()
    assert [client().post(REPORT).status_code for _ in range(6)] == [200] * 5 + [429]
    assert len(ai.calls) == 5


# ------------------------------------------------------------------ registro
def test_audit_records_who_what_and_cost_but_no_text(ai, db):  # noqa: F811
    ai.use("openrouter")
    turn_on()
    ai.usage = {"prompt_tokens": 210, "completion_tokens": 90, "cost": 0.000066}
    client().post(REPORT)
    entry = db.ai_audit.docs[-1]
    assert {k: entry[k] for k in ("org_id", "user_id", "user_name", "kind", "outcome", "provider", "model",
                                  "input_tokens", "output_tokens", "cost_usd")} == {
        "org_id": "org_a", "user_id": "admin_org_a", "user_name": "Capo org_a", "kind": "monthly_report",
        "outcome": "ok", "provider": "openrouter", "model": "modello-usato",
        "input_tokens": 210, "output_tokens": 90, "cost_usd": 0.000066}
    assert entry["created_at"].tzinfo and TEXT not in str(db.ai_audit.docs)
    assert db.ai_audit.docs[0]["outcome"] == "on"  # anche l'attivazione ha un responsabile


def test_audit_entries_expire_after_twelve_months(ai, db, monkeypatch):  # noqa: F811
    """La cancellazione la fa MongoDB: serve l'indice a scadenza su un campo che sia una vera data."""
    indexes = []

    class Recorder:
        def __getattr__(self, collection):
            async def create_index(keys, **options):
                indexes.append((collection, keys, options.get("expireAfterSeconds")))
            return SimpleNamespace(create_index=create_index)
    monkeypatch.setattr(base.database, "db", Recorder())
    asyncio.run(base.database.create_indexes())
    assert [(k, ttl) for c, k, ttl in indexes if c == "ai_audit" and ttl] == [("created_at", 365 * 24 * 3600)]

    monkeypatch.setattr(base.database, "db", db)
    ai.use()
    turn_on()
    client().post(REPORT)
    assert len(db.ai_audit.docs) == 2
    assert all(isinstance(e["created_at"], datetime) for e in db.ai_audit.docs)


def test_cost_is_estimated_only_when_price_is_known(ai, db):  # noqa: F811
    ai.use()
    turn_on()
    client().post(REPORT)
    assert db.ai_audit.docs[-1]["cost_usd"] == pytest.approx(1000 * 0.15e-6 + 100 * 0.60e-6)
    ai.use(AI_MODEL="altro-modello")
    client().post(REPORT)
    assert db.ai_audit.docs[-1]["cost_usd"] is None


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_key_never_appears_in_responses_logs_or_database(ai, db, caplog, provider):  # noqa: F811
    caplog.set_level(logging.DEBUG)
    ai.use(provider)
    turn_on()
    seen = client().post(REPORT).text
    ai.status = 401
    seen += client().post(REPORT).text + client().get(SETTINGS).text
    assert KEYS[provider] not in seen + caplog.text + str(vars(db)["ai_audit"].docs)


# --------------------------------------------------------------- isolamento
@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_companies_are_isolated(ai, db, provider):  # noqa: F811
    ai.use(provider, AI_MONTHLY_CALLS_PER_ORG="1")
    turn_on("org_a")
    assert client("org_b").post(REPORT).status_code == 409  # l'attivazione di A non vale per B
    add(db, "org_b", "Segreto", "ferie", 77)
    assert client("org_a").post(REPORT).json()["numbers"]["giorni_ferie_approvati"] == 5
    assert "77" not in ai.sent()["messages"][1]["content"]
    other = client("org_b").get(SETTINGS).json()
    assert (other["enabled"], other["calls_this_month"], other["last_used_at"], other["recent"]) == (False, 0, None, [])
    turn_on("org_b")
    assert client("org_b").post(REPORT).status_code == 200  # il tetto di A non consuma quello di B
    assert client("org_a").post(REPORT).status_code == 409
    assert {e["user_name"] for e in client("org_b").get(SETTINGS).json()["recent"]} == {"Capo org_b"}
