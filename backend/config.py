import os
import sys
from dotenv import load_dotenv

load_dotenv()

MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME")
SECRET_KEY = os.environ.get("SECRET_KEY")

if not MONGO_URL:
    sys.exit("FATAL: MONGO_URL environment variable is not set.")
if not DB_NAME:
    sys.exit("FATAL: DB_NAME environment variable is not set.")
if not SECRET_KEY:
    sys.exit("FATAL: SECRET_KEY environment variable is not set. Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\"")

# Origini ammesse dal CORS: lista separata da virgole (es. l'URL del
# frontend in produzione). Default sicuro: solo il frontend locale.
DEFAULT_CORS_ORIGINS = "http://localhost:3000"


def parse_cors_origins(value):
    origins = [o.strip().rstrip("/") for o in (value or "").split(",")]
    origins = [o for o in origins if o]
    if "*" in origins:
        # Con allow_credentials=True il browser rifiuta "*": meglio fallire subito.
        sys.exit("FATAL: CORS_ORIGINS non puo' contenere '*' (i cookie di sessione richiedono origini esplicite).")
    return origins or [DEFAULT_CORS_ORIGINS]


CORS_ORIGINS = parse_cors_origins(os.environ.get("CORS_ORIGINS", DEFAULT_CORS_ORIGINS))

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_DAYS = 7
