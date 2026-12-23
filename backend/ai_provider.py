"""Chiamata al modello linguistico: OpenAI oppure OpenRouter, scelti da configurazione.

Variabili d'ambiente (lette a ogni chiamata):
  AI_PROVIDER             openai (default) | openrouter
  AI_MODEL                modello; se vuoto si usa quello predefinito del provider
  OPENAI_API_KEY          chiave per openai
  OPENROUTER_API_KEY      chiave per openrouter
  OPENROUTER_PROVIDERS    facoltativa: elenco dei soli fornitori ammessi, es. amazon-bedrock,google-vertex
  OPENROUTER_BASE_URL     facoltativa: es. l'indirizzo europeo dei piani che lo prevedono

Con OpenRouter ogni richiesta impone sempre l'instradamento verso fornitori Zero Data
Retention che non raccolgono dati: se nessuno e' disponibile la chiamata fallisce,
non ripiega su altri. Nei log non finiscono mai chiavi, prompt o risposte.
"""

import logging
import os
from dataclasses import dataclass
from typing import List, Optional

import httpx

logger = logging.getLogger("powerleave")

TIMEOUT_SECONDS = 40
MAX_OUTPUT_TOKENS = 2000  # comprende l'eventuale ragionamento interno del modello

# I test sostituiscono il trasporto HTTP con un finto provider.
HTTP_TRANSPORT: Optional[httpx.AsyncBaseTransport] = None

PROVIDERS = {
    "openai": {"label": "OpenAI", "key": "OPENAI_API_KEY", "model": "gpt-4o-mini",
               "base_url": "https://api.openai.com/v1"},
    "openrouter": {"label": "OpenRouter", "key": "OPENROUTER_API_KEY", "model": "anthropic/claude-haiku-5.5",
                   "base_url": "https://openrouter.ai/api/v1"},
}
# Dollari per milione di token (input, output): solo per stimare il costo dove il provider
# non lo comunica. Per altri modelli OpenAI il costo resta "non disponibile".
OPENAI_PRICES = {"gpt-4o-mini": (0.15, 0.60)}

ERROR_MESSAGES = {
    "auth": "Il provider IA ha rifiutato la chiave: va controllata nella configurazione del servizio.",
    "credits": "Il credito del provider IA è esaurito.",
    "forbidden": "Il provider IA ha rifiutato la richiesta per le regole impostate sull'account.",
    "no_provider": "Nessun fornitore disponibile rispetta i requisiti: modello inesistente o senza Zero Data Retention.",
    "busy": "Il provider IA è sovraccarico. Riprova tra qualche minuto.",
    "rejected": "Il provider IA non ha accettato la richiesta: il modello configurato potrebbe non essere compatibile.",
    "unreachable": "Il provider IA non risponde in questo momento. Riprova più tardi.",
    "empty": "Il modello non ha restituito un testo completo. Riprova.",
    "inconsistent": "Il testo generato conteneva numeri diversi da quelli calcolati, quindi è stato scartato. Riprova.",
}


class AIError(Exception):
    def __init__(self, code: str, usage: Optional["Completion"] = None):
        super().__init__(code)
        self.code = code
        self.usage = usage  # presente se i token sono stati comunque consumati


@dataclass
class Completion:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Optional[float] = None


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def provider_name() -> str:
    return _env("AI_PROVIDER").lower() or "openai"


def model_name() -> Optional[str]:
    return _env("AI_MODEL") or PROVIDERS.get(provider_name(), {}).get("model")


def provider_label() -> str:
    return PROVIDERS.get(provider_name(), {}).get("label", "sconosciuto")


def missing_config() -> List[str]:
    """Nomi delle variabili da impostare perche' l'IA possa funzionare."""
    provider = PROVIDERS.get(provider_name())
    if not provider:
        return ["AI_PROVIDER"]
    return [] if _env(provider["key"]) else [provider["key"]]


def is_configured() -> bool:
    return not missing_config()


def build_request(system: str, prompt: str) -> dict:
    body = {
        "model": model_name(),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    if provider_name() == "openrouter":
        body["max_tokens"] = MAX_OUTPUT_TOKENS
        body["provider"] = {"zdr": True, "data_collection": "deny"}
        body["reasoning"] = {"effort": "low"}  # testo breve: ignorato dai modelli che non ragionano
        allowed = [p.strip() for p in _env("OPENROUTER_PROVIDERS").split(",") if p.strip()]
        if allowed:
            body["provider"]["only"] = allowed
    else:
        body["max_completion_tokens"] = MAX_OUTPUT_TOKENS
    return body


def _error_code(status: int) -> str:
    return {401: "auth", 402: "credits", 403: "forbidden", 404: "no_provider", 408: "unreachable",
            429: "busy", 503: "no_provider" if provider_name() == "openrouter" else "busy"
            }.get(status, "unreachable" if status >= 500 else "rejected")


def _cost(usage: dict) -> Optional[float]:
    if usage.get("cost") is not None:  # OpenRouter comunica il costo effettivo
        return float(usage["cost"])
    price = OPENAI_PRICES.get(model_name()) if provider_name() == "openai" else None
    if not price:
        return None
    return (usage.get("prompt_tokens", 0) * price[0] + usage.get("completion_tokens", 0) * price[1]) / 1_000_000


async def complete(system: str, prompt: str) -> Completion:
    """Una sola chiamata, senza ripetizioni automatiche. Solleva solo AIError."""
    if not is_configured():
        raise AIError("auth")
    provider = PROVIDERS[provider_name()]
    base_url = (_env("OPENROUTER_BASE_URL") if provider_name() == "openrouter" else "") or provider["base_url"]
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=HTTP_TRANSPORT) as http:
            resp = await http.post(f"{base_url.rstrip('/')}/chat/completions", json=build_request(system, prompt),
                                   headers={"Authorization": f"Bearer {_env(provider['key'])}"})
        data = resp.json() if resp.status_code == 200 else {}
    except Exception as exc:  # rete, timeout, risposta non JSON
        logger.warning("IA: %s non raggiungibile (%s)", provider_name(), type(exc).__name__)
        raise AIError("unreachable") from None
    if resp.status_code != 200:
        logger.warning("IA: %s ha risposto %s", provider_name(), resp.status_code)
        raise AIError(_error_code(resp.status_code))
    if data.get("error"):  # OpenRouter puo' segnalare un errore anche con HTTP 200
        code = data["error"].get("code") if isinstance(data["error"], dict) else None
        logger.warning("IA: %s ha segnalato l'errore %s", provider_name(), code if isinstance(code, int) else "?")
        raise AIError(_error_code(code) if isinstance(code, int) else "unreachable")

    usage = data.get("usage") or {}
    choice = (data.get("choices") or [{}])[0]
    result = Completion(
        text=((choice.get("message") or {}).get("content") or "").strip(),
        model=data.get("model") or model_name(),
        input_tokens=usage.get("prompt_tokens", 0), output_tokens=usage.get("completion_tokens", 0),
        cost_usd=_cost(usage),
    )
    if not result.text or choice.get("finish_reason") not in ("stop", None):
        raise AIError("empty", result)
    return result
