"""Rate limiting (slowapi) con storage condiviso opzionale.

- Senza REDIS_URL: contatori in memoria, SEPARATI per ogni worker. Con
  Gunicorn a 4 worker un limite di "10/minute" diventa in pratica fino a
  ~40 tentativi al minuto per IP.
- Con REDIS_URL (es. redis://host:6379/0): contatori condivisi tra worker
  e istanze, il limite e' esatto. Se Redis non risponde si torna
  temporaneamente alla memoria invece di bloccare il login.

Dietro un reverse proxy (Render, Railway, ...) l'IP della connessione e'
quello del proxy: tutti gli utenti finirebbero nello stesso contatore.
RATE_LIMIT_PROXY_HOPS=N indica quanti proxy fidati aggiungono il proprio
hop a X-Forwarded-For: si usa l'N-esimo indirizzo da destra, che il
client non puo' falsificare. Default 0: IP della connessione.
"""

import logging
import os

from slowapi import Limiter
from slowapi.util import get_remote_address

logger = logging.getLogger("powerleave")

REDIS_URL = os.environ.get("REDIS_URL", "").strip()

try:
    PROXY_HOPS = max(0, int(os.environ.get("RATE_LIMIT_PROXY_HOPS", "0") or 0))
except ValueError:
    PROXY_HOPS = 0


def client_ip(request):
    if PROXY_HOPS:
        forwarded = request.headers.get("x-forwarded-for", "")
        hops = [h.strip() for h in forwarded.split(",") if h.strip()]
        if len(hops) >= PROXY_HOPS:
            return hops[-PROXY_HOPS]
    return get_remote_address(request)


if REDIS_URL:
    limiter = Limiter(key_func=client_ip, storage_uri=REDIS_URL, in_memory_fallback_enabled=True)
    logger.info("Rate limit: storage Redis condiviso.")
else:
    limiter = Limiter(key_func=client_ip)
