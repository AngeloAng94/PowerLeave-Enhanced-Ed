"""Insight, suggerimenti e riepilogo mensile.

Insight del team e suggerimento del tipo di assenza sono regole e calcoli locali: non
usano l'IA e non inviano nulla. Solo il riepilogo mensile chiede un testo al modello,
passandogli esclusivamente i totali calcolati qui.
"""

import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

MONTHS = ["", "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
          "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]

# Soli tipi ammessi nel riepilogo. Malattia, maternita' e tipi personalizzati (che potrebbero
# rivelare condizioni di salute) restano fuori, anche dai totali da cui si potrebbero dedurre.
REPORT_TYPES = {"ferie": "ferie", "permesso": "permessi"}

SUGGESTION_WORDS = [  # in ordine di priorita': la prima parola trovata decide
    ("maternita", ("maternità", "maternita", "paternità", "paternita", "gravidanza", "parto", "congedo parentale")),
    ("malattia", ("malattia", "malato", "malata", "febbre", "influenza", "ricovero", "infortunio")),
    ("permesso", ("permesso", "visita", "medico", "dentista", "esame", "commissione", "banca", "notaio", "scuola")),
    ("ferie", ("ferie", "vacanza", "vacanze", "viaggio", "mare", "montagna", "weekend", "ponte")),
]


def suggest_leave_type(notes: str, leave_types: List[Dict]) -> Optional[Dict[str, Any]]:
    """Suggerisce un tipo dalle parole delle note. Regole locali: le note non lasciano il server."""
    text = notes.lower()

    def contains(word: str) -> bool:
        return re.search(rf"\b{re.escape(word)}\b", text) is not None

    by_id = {t["id"]: t for t in leave_types}
    for t in leave_types:  # il nome dato dall'azienda vince su tutto
        if contains(t["name"].lower()):
            return {"suggested_type_id": t["id"], "suggested_type_name": t["name"], "word": t["name"].lower()}
    for type_id, words in SUGGESTION_WORDS:
        word = next((w for w in words if contains(w)), None)
        if word and type_id in by_id:
            return {"suggested_type_id": type_id, "suggested_type_name": by_id[type_id]["name"], "word": word}
    return None


def monthly_numbers(requests: List[Dict], balances: List[Dict]) -> Dict[str, Any]:
    """I numeri del riepilogo, calcolati dal codice: solo totali, nessun nome."""
    rows = [r for r in requests if r.get("leave_type_id") in REPORT_TYPES]

    def days(items):
        total = sum(r["days"] * r.get("hours", 8) / 8 for r in items)
        return int(total) if total == int(total) else round(total, 2)

    approved = [r for r in rows if r["status"] == "approved"]
    vacation = [b for b in balances if b["leave_type_id"] == "ferie"]
    available = sum(b["total_days"] for b in vacation)
    numbers = {
        "richieste": len(rows),
        "approvate": len(approved),
        "in_attesa": sum(r["status"] == "pending" for r in rows),
        "rifiutate": sum(r["status"] == "rejected" for r in rows),
        "giorni_ferie_approvati": days([r for r in approved if r["leave_type_id"] == "ferie"]),
        "giorni_permesso_approvati": days([r for r in approved if r["leave_type_id"] == "permesso"]),
    }
    if available > 0:  # senza saldi la percentuale non esiste: meglio tacerla che dire 0
        numbers["ferie_usate_nell_anno_percentuale"] = round(sum(b["used_days"] for b in vacation) / available * 100)
    return numbers


REPORT_SYSTEM = """Scrivi in italiano un paragrafo di 3-4 frasi che riassume ferie e permessi di un mese, per il responsabile di un'azienda.
Usa solo i numeri forniti, scritti in cifre e senza cambiarli: non calcolarne altri, nemmeno somme, differenze o percentuali.
Non fare ipotesi sulle cause e non parlare di altri tipi di assenza o di singole persone.
Tono professionale e semplice. Solo testo: niente titoli, elenchi o formattazione."""


def report_prompt(year: int, month: int, numbers: Dict[str, Any]) -> str:
    prompt = f"""Mese: {MONTHS[month]} {year}
Richieste di ferie e permessi: {numbers['richieste']}
Approvate: {numbers['approvate']}
In attesa: {numbers['in_attesa']}
Rifiutate: {numbers['rifiutate']}
Giorni di ferie approvati: {numbers['giorni_ferie_approvati']}
Giorni di permesso approvati: {numbers['giorni_permesso_approvati']}"""
    if "ferie_usate_nell_anno_percentuale" in numbers:
        prompt += (f"\nFerie approvate nel {year} sul totale disponibile dell'anno: "
                   f"{numbers['ferie_usate_nell_anno_percentuale']}%")
    return prompt


def uses_only_given_numbers(text: str, year: int, numbers: Dict[str, Any]) -> bool:
    """Ogni cifra nel testo deve essere una di quelle calcolate dal codice."""
    allowed = {float(year), *(float(n) for n in numbers.values())}
    text = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", text)  # 1.200 -> 1200
    found = (float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", text))
    return all(n in allowed for n in found)


def analyze_team_insights(
    users: List[Dict],
    requests: List[Dict],
    balances: List[Dict],
    closures: List[Dict]
) -> Dict[str, Any]:
    """
    Analyze team data locally (no LLM) to generate insights.
    Returns conflicts, capacity, and employees at risk.
    """
    insights = {
        "conflicts": [],
        "week_capacity": {"available": 0, "absent": 0, "total": 0},
        "risk_employees": [],
        "recommendations": []
    }
    
    today = datetime.now(timezone.utc).date()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    
    approved_requests = [r for r in requests if r.get("status") == "approved"]
    pending_requests = [r for r in requests if r.get("status") == "pending"]
    
    total_users = len(users)
    absent_this_week = set()
    
    for req in approved_requests:
        try:
            start = datetime.strptime(req.get("start_date", ""), "%Y-%m-%d").date()
            end = datetime.strptime(req.get("end_date", ""), "%Y-%m-%d").date()
            if start <= week_end and end >= week_start:
                absent_this_week.add(req.get("user_id"))
        except:
            pass
    
    insights["week_capacity"] = {
        "available": total_users - len(absent_this_week),
        "absent": len(absent_this_week),
        "total": total_users,
        "percentage": round((total_users - len(absent_this_week)) / max(1, total_users) * 100)
    }
    
    conflicts = []
    date_coverage = {}
    
    for req in approved_requests + pending_requests:
        try:
            start = datetime.strptime(req.get("start_date", ""), "%Y-%m-%d").date()
            end = datetime.strptime(req.get("end_date", ""), "%Y-%m-%d").date()
            current = start
            while current <= end:
                date_str = current.strftime("%Y-%m-%d")
                if date_str not in date_coverage:
                    date_coverage[date_str] = []
                date_coverage[date_str].append({
                    "user_name": req.get("user_name"),
                    "user_id": req.get("user_id"),
                    "type": req.get("leave_type_name"),
                    "status": req.get("status")
                })
                current += timedelta(days=1)
        except:
            pass
    
    for date_str, users_absent in date_coverage.items():
        if len(users_absent) >= max(2, total_users // 2):
            try:
                date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
                if date_obj >= today:
                    conflicts.append({
                        "date": date_str,
                        "count": len(users_absent),
                        "users": [u["user_name"] for u in users_absent][:5],
                        "severity": "high" if len(users_absent) >= total_users * 0.7 else "medium"
                    })
            except:
                pass
    
    conflicts.sort(key=lambda x: x["date"])
    insights["conflicts"] = conflicts[:5]
    
    year = today.year
    for user in users:
        user_id = user.get("user_id")
        user_balances = [b for b in balances if b.get("user_id") == user_id and b.get("year") == year]
        
        for bal in user_balances:
            if bal.get("leave_type_id") == "ferie":
                total = bal.get("total_days", 26)
                used = bal.get("used_days", 0)
                remaining = total - used
                
                pending_days = sum([
                    r.get("days", 0) for r in pending_requests 
                    if r.get("user_id") == user_id and r.get("leave_type_id") == "ferie"
                ])
                
                if remaining <= total * 0.2 or remaining - pending_days <= 0:
                    insights["risk_employees"].append({
                        "user_name": user.get("name"),
                        "remaining_days": remaining,
                        "pending_days": pending_days,
                        "total_days": total,
                        "risk_level": "high" if remaining <= 3 else "medium"
                    })
    
    insights["risk_employees"].sort(key=lambda x: x["remaining_days"])
    insights["risk_employees"] = insights["risk_employees"][:5]
    
    if insights["week_capacity"]["percentage"] < 50:
        insights["recommendations"].append({
            "type": "capacity",
            "message": f"Questa settimana il {100 - insights['week_capacity']['percentage']}% del team è assente. Valuta di posticipare nuove approvazioni."
        })
    
    if len(insights["conflicts"]) > 0:
        insights["recommendations"].append({
            "type": "conflict",
            "message": f"Ci sono {len(insights['conflicts'])} date con alta concentrazione di assenze. Verifica la copertura."
        })
    
    if len(insights["risk_employees"]) > 0:
        insights["recommendations"].append({
            "type": "balance",
            "message": f"{len(insights['risk_employees'])} dipendenti hanno poche ferie residue. Potrebbero aver bisogno di pianificare."
        })
    
    return insights
