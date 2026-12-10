"""Festivita' nazionali italiane, calcolate per qualsiasi anno.

Dodici festivita': dieci a data fissa piu' Pasqua e Lunedi' dell'Angelo
(Pasquetta), che dipendono dalla data della Pasqua.
"""

from datetime import date, timedelta

# (mese, giorno, nome) — stessi nomi usati finora nel seed
FIXED_HOLIDAYS = [
    (1, 1, "Capodanno"),
    (1, 6, "Epifania"),
    (4, 25, "Festa della Liberazione"),
    (5, 1, "Festa dei Lavoratori"),
    (6, 2, "Festa della Repubblica"),
    (8, 15, "Ferragosto"),
    (11, 1, "Ognissanti"),
    (12, 8, "Immacolata Concezione"),
    (12, 25, "Natale"),
    (12, 26, "Santo Stefano"),
]


def easter_sunday(year: int) -> date:
    """Domenica di Pasqua (calendario gregoriano, algoritmo di Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def italian_holidays(year: int):
    """Lista ordinata di (data, nome) delle 12 festivita' italiane dell'anno."""
    easter = easter_sunday(year)
    holidays = [(date(year, m, d), name) for m, d, name in FIXED_HOLIDAYS]
    holidays.append((easter, "Pasqua"))
    holidays.append((easter + timedelta(days=1), "Lunedì dell'Angelo"))
    return sorted(holidays)
