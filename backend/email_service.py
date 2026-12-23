"""Email transazionali PowerLeave, inviate con l'API HTTPS v3 di SendGrid.

Configurazione (solo variabili d'ambiente, lette a ogni invio):
  SENDGRID_API_KEY  chiave con il solo permesso "Mail Send"
  EMAIL_FROM        mittente verificato su SendGrid: "nome@dominio" o "Nome <nome@dominio>"
  PUBLIC_APP_URL    URL pubblico del frontend, per link e logo

Regole:
  - se manca la chiave o il mittente non si invia nulla e l'esito e' "disabled";
  - nessuna funzione di questo modulo solleva eccezioni verso chi la chiama:
    un errore del provider diventa un EmailResult "failed";
  - nei log e nel registro invii non finiscono mai indirizzi, password o chiave.

"sent" significa che SendGrid ha accettato il messaggio (HTTP 202), non che sia
stato recapitato: l'interfaccia lo dice.
"""

import logging
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parseaddr
from html import escape
from typing import List, Optional, Tuple

import httpx

from config import CORS_ORIGINS
from database import db

logger = logging.getLogger("powerleave")

SENDGRID_URL = "https://api.sendgrid.com/v3/mail/send"
TIMEOUT_SECONDS = 8

# I test sostituiscono il trasporto HTTP con un finto SendGrid.
HTTP_TRANSPORT: Optional[httpx.AsyncBaseTransport] = None

# Utenti creati dal seed demo: demo.it e' un dominio reale di terzi, non scriviamo li'.
DEMO_DOMAIN = "@demo.it"

# Codice errore -> testo per l'amministratore
ERROR_MESSAGES = {
    "auth": "SendGrid ha rifiutato la chiave API (non valida, senza permesso o crediti esauriti).",
    "sender": "SendGrid ha rifiutato l'invio: il mittente EMAIL_FROM non è verificato o l'account è bloccato.",
    "rate_limit": "Limite di invii SendGrid raggiunto.",
    "rejected": "SendGrid ha rifiutato il messaggio: controlla l'indirizzo del destinatario.",
    "unreachable": "SendGrid non è raggiungibile in questo momento.",
}


@dataclass(frozen=True)
class EmailResult:
    status: str  # "sent" | "failed" | "disabled"
    error: Optional[str] = None  # chiave di ERROR_MESSAGES

    @property
    def message(self) -> Optional[str]:
        return ERROR_MESSAGES.get(self.error) if self.error else None


DISABLED = EmailResult("disabled")


# ------------------------------------------------------------ configurazione
def _api_key() -> str:
    return os.environ.get("SENDGRID_API_KEY", "").strip()


def sender() -> Tuple[str, str]:
    """(nome, indirizzo) da EMAIL_FROM; indirizzo vuoto se manca o non e' valido."""
    name, address = parseaddr(os.environ.get("EMAIL_FROM", "").strip())
    if "@" not in address:
        return "", ""
    return name or "PowerLeave", address


def missing_config() -> List[str]:
    missing = []
    if not _api_key():
        missing.append("SENDGRID_API_KEY")
    if not sender()[1]:
        missing.append("EMAIL_FROM")
    return missing


def is_configured() -> bool:
    return not missing_config()


def can_email(address: Optional[str]) -> bool:
    """True se un'email a questo indirizzo verrebbe davvero tentata."""
    return bool(is_configured() and address and not address.lower().endswith(DEMO_DOMAIN))


def app_url() -> str:
    return (os.environ.get("PUBLIC_APP_URL", "").strip() or CORS_ORIGINS[0]).rstrip("/")


# --------------------------------------------------------------------- invio
def _error_code(status: int) -> str:
    if status == 401:
        return "auth"
    if status == 403:
        return "sender"
    if status == 429:
        return "rate_limit"
    return "unreachable" if status >= 500 else "rejected"


async def _send(kind: str, to_email: str, subject: str, html: str, text: str) -> EmailResult:
    if not can_email(to_email):
        return DISABLED
    from_name, from_email = sender()
    payload = {
        "personalizations": [{"to": [{"email": to_email}]}],
        "from": {"email": from_email, "name": from_name},
        "subject": " ".join(subject.split()),
        "content": [{"type": "text/plain", "value": text}, {"type": "text/html", "value": html}],
        # Niente link riscritti ne' pixel: il link di accesso resta quello del nostro dominio.
        "tracking_settings": {
            "click_tracking": {"enable": False, "enable_text": False},
            "open_tracking": {"enable": False},
        },
    }
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=HTTP_TRANSPORT) as http:
            resp = await http.post(SENDGRID_URL, json=payload,
                                   headers={"Authorization": f"Bearer {_api_key()}"})
    except Exception as exc:  # rete, timeout, chiave con caratteri non validi...
        logger.warning("Email %s non inviata: %s", kind, type(exc).__name__)
        return EmailResult("failed", "unreachable")
    if resp.status_code == 202:
        logger.info("Email %s accettata da SendGrid", kind)
        return EmailResult("sent")
    logger.warning("Email %s non inviata: SendGrid ha risposto %s", kind, resp.status_code)
    return EmailResult("failed", _error_code(resp.status_code))


async def _record(org_id: str, kind: str, recipient: str, result: EmailResult) -> None:
    """Registro degli invii tentati, visibile agli admin (senza indirizzi ne' contenuti)."""
    if result.status == "disabled":
        return
    try:
        await db.email_log.insert_one({
            "id": str(uuid.uuid4()), "org_id": org_id, "kind": kind, "recipient": recipient,
            "status": result.status, "error": result.error, "created_at": datetime.now(timezone.utc),
        })
    except Exception as exc:
        logger.warning("Registro email non aggiornato: %s", type(exc).__name__)


# ------------------------------------------------------------------ template
def _brand_header(title: str, accent: str) -> str:
    """Testata navy PowerLeave by Anthera con logo PNG (i client email non mostrano gli SVG)."""
    return f"""<div style="background:#0E1428;padding:28px 30px 24px;border-radius:12px 12px 0 0;text-align:center;border-bottom:4px solid {accent};">
<img src="{escape(app_url())}/brand/email-logo.png" alt="PowerLeave by Anthera" height="48" style="height:48px;width:auto;display:inline-block;color:#F1F5F9;">
<h1 style="margin:18px 0 0;color:#F1F5F9;font-size:22px;font-weight:600;">{escape(title)}</h1>
</div>"""


def _layout(title: str, body: str, button: Tuple[str, str], accent: str = "#2563EB") -> str:
    label, url = button
    return f"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><title>{escape(title)}</title></head>
<body style="margin:0;background:#EEF2F7;font-family:Inter,-apple-system,'Segoe UI',Roboto,Arial,sans-serif;line-height:1.6;color:#1E293B;">
<div style="max-width:600px;margin:0 auto;padding:24px 16px;">
{_brand_header(title, accent)}
<div style="background:#FFFFFF;padding:30px;border:1px solid #E2E8F0;border-top:none;border-radius:0 0 12px 12px;">
{body}
<p style="text-align:center;margin:28px 0 8px;"><a href="{escape(url)}" style="display:inline-block;background:#2563EB;color:#FFFFFF;padding:14px 28px;text-decoration:none;border-radius:8px;font-weight:600;">{escape(label)}</a></p>
<p style="font-size:12px;color:#64748B;text-align:center;word-break:break-all;">Se il pulsante non funziona, apri: {escape(url)}</p>
</div>
<p style="text-align:center;padding:16px;color:#64748B;font-size:12px;">PowerLeave by Anthera Systems<br>Messaggio automatico: non rispondere a questa email.</p>
</div></body></html>"""


def _details(rows: List[Tuple[str, str]]) -> str:
    cells = "".join(
        f'<tr><td style="padding:8px 0;color:#64748B;border-bottom:1px solid #E2E8F0;">{escape(k)}</td>'
        f'<td style="padding:8px 0;font-weight:600;text-align:right;border-bottom:1px solid #E2E8F0;">{escape(v)}</td></tr>'
        for k, v in rows)
    return f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:20px 0;">{cells}</table>'


def _text(paragraphs: List[str], rows: List[Tuple[str, str]], url: str) -> str:
    parts = list(paragraphs)
    if rows:
        parts.append("\n".join(f"{k}: {v}" for k, v in rows))
    parts += [url, "PowerLeave by Anthera Systems - messaggio automatico, non rispondere."]
    return "\n\n".join(parts)


def _date(iso: str) -> str:
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return iso


def _leave_rows(req: dict) -> List[Tuple[str, str]]:
    start, end = _date(req["start_date"]), _date(req["end_date"])
    days, hours = req.get("days", 1), req.get("hours", 8)
    duration = "1 giorno" if days == 1 else f"{days} giorni"
    if hours < 8:
        duration = f"{hours} ore" if days == 1 else f"{duration}, {hours} ore al giorno"
    return [
        ("Tipo di assenza", req["leave_type_name"]),
        ("Periodo", start if start == end else f"dal {start} al {end}"),
        ("Durata", duration),
    ]


def render_invite(user_name: str, email: str, temp_password: str, org_name: str):
    url = f"{app_url()}/#/login"
    subject = f"{org_name} ti ha invitato su PowerLeave"
    body = f"""<p>Ciao <strong>{escape(user_name)}</strong>,</p>
<p><strong>{escape(org_name)}</strong> ti ha invitato su PowerLeave, lo strumento per gestire ferie e permessi del team.</p>
{_details([("Email di accesso", email)])}
<div style="border:2px dashed #3B82F6;padding:18px;border-radius:8px;text-align:center;">
<p style="margin:0 0 8px;color:#64748B;font-size:14px;">Password temporanea</p>
<p style="margin:0;font-size:22px;font-weight:700;color:#1E40AF;letter-spacing:1px;font-family:'JetBrains Mono',Consolas,monospace;">{escape(temp_password)}</p>
</div>
<p>Al primo accesso ti chiederemo di sostituirla con una password tua.</p>
<p style="font-size:14px;color:#64748B;">Se non ti aspettavi questo invito, puoi ignorare il messaggio.</p>"""
    text = _text([f"Ciao {user_name},", f"{org_name} ti ha invitato su PowerLeave.",
                  "Al primo accesso ti chiederemo di sostituire la password temporanea."],
                 [("Email di accesso", email), ("Password temporanea", temp_password)], url)
    return subject, _layout("Sei stato invitato su PowerLeave", body, ("Accedi a PowerLeave", url)), text


def render_new_request(admin_name: str, req: dict):
    url = f"{app_url()}/#/dashboard"
    who = req["user_name"]
    subject = f"Nuova richiesta di {who}: {req['leave_type_name']}"
    # Le note non vanno in email: possono contenere dati sanitari. Si leggono in dashboard.
    rows = [("Dipendente", who)] + _leave_rows(req)
    intro = f"{who} ha inviato una richiesta di assenza in attesa di approvazione."
    body = f"<p>Ciao <strong>{escape(admin_name)}</strong>,</p><p>{escape(intro)}</p>{_details(rows)}"
    return (subject, _layout("Nuova richiesta da approvare", body, ("Apri la dashboard", url), "#F97316"),
            _text([f"Ciao {admin_name},", intro], rows, url))


def render_review(req: dict, status: str, reviewer_name: str):
    url = f"{app_url()}/#/requests"
    approved = status == "approved"
    outcome = "approvata" if approved else "rifiutata"
    rows = _leave_rows(req) + [("Approvata da" if approved else "Rifiutata da", reviewer_name)]
    intro = f"La tua richiesta di assenza è stata {outcome}."
    outro = "" if approved else "Per chiarimenti rivolgiti al tuo responsabile."
    body = (f"<p>Ciao <strong>{escape(req['user_name'])}</strong>,</p><p>{escape(intro)}</p>{_details(rows)}"
            + (f"<p>{escape(outro)}</p>" if outro else ""))
    return (f"Richiesta {outcome}: {req['leave_type_name']}",
            _layout(f"Richiesta {outcome}", body, ("Vedi le tue richieste", url), "#22C55E" if approved else "#EF4444"),
            _text([p for p in (f"Ciao {req['user_name']},", intro, outro) if p], rows, url))


def render_password_reset(user_name: str, token: str, minutes: int):
    url = f"{app_url()}/#/reset-password?token={token}"
    intro = "Abbiamo ricevuto una richiesta per reimpostare la tua password di PowerLeave."
    validity = f"Il link vale {minutes} minuti e si può usare una sola volta."
    ignore = "Se non l'hai chiesto tu, ignora questa email: la tua password resta quella di prima."
    body = f"""<p>Ciao <strong>{escape(user_name)}</strong>,</p>
<p>{intro}</p>
<p>{validity}</p>
<p style="font-size:14px;color:#64748B;">{ignore}</p>"""
    return ("Reimposta la password di PowerLeave",
            _layout("Reimposta la password", body, ("Scegli una nuova password", url)),
            _text([f"Ciao {user_name},", intro, validity, ignore], [], url))


# -------------------------------------------------- email inviate dal prodotto
async def send_password_reset(user: dict, token: str, minutes: int) -> EmailResult:
    result = await _send("password_reset", user["email"], *render_password_reset(user["name"], token, minutes))
    await _record(user["org_id"], "password_reset", user["name"], result)
    return result


async def send_invite(org_id: str, user_name: str, email: str, temp_password: str, org_name: str) -> EmailResult:
    """Attesa dalla route di invito, che riporta l'esito all'admin."""
    try:
        result = await _send("invite", email, *render_invite(user_name, email, temp_password, org_name))
    except Exception as exc:
        logger.warning("Email invite non preparata: %s", type(exc).__name__)
        result = EmailResult("failed", "rejected")
    await _record(org_id, "invite", user_name, result)
    return result


async def notify_new_request(req: dict) -> None:
    """In background: avvisa gli altri amministratori dell'azienda."""
    if not is_configured():
        return
    try:
        admins = await db.users.find(
            {"org_id": req["org_id"], "role": "admin", "user_id": {"$ne": req["user_id"]}},
            {"_id": 0, "name": 1, "email": 1, "disabled": 1},
        ).to_list(50)
        for admin in admins:
            if admin.get("disabled"):
                continue
            result = await _send("new_request", admin["email"], *render_new_request(admin["name"], req))
            await _record(req["org_id"], "new_request", admin["name"], result)
    except Exception as exc:
        logger.warning("Notifica nuova richiesta non riuscita: %s", type(exc).__name__)


async def notify_review(req: dict, to_email: str, status: str, reviewer_name: str) -> None:
    """In background: avvisa il dipendente dell'esito."""
    try:
        result = await _send(status, to_email, *render_review(req, status, reviewer_name))
        await _record(req["org_id"], status, req["user_name"], result)
    except Exception as exc:
        logger.warning("Notifica esito non riuscita: %s", type(exc).__name__)
