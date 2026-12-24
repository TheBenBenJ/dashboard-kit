"""Dates, amounts and skies as the page says them."""

from __future__ import annotations

from datetime import date, datetime

DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MONTHS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
SHORT_MONTHS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
MINUS, NARROW_SPACE, SPACE = "\u2212", "\u202f", "\u00a0"
# The sky of a WMO code, from the first code it covers.
SKIES = (
    (0, "ciel dégagé"),
    (1, "peu nuageux"),
    (2, "nuageux"),
    (3, "couvert"),
    (45, "brouillard"),
    (51, "bruine"),
    (61, "pluie faible"),
    (63, "pluie"),
    (65, "pluie forte"),
    (71, "neige"),
    (80, "averses"),
    (82, "fortes averses"),
    (85, "averses de neige"),
    (95, "orage"),
)


def capital(text: str) -> str:
    """The same text, its first letter in capital."""
    return text[:1].upper() + text[1:]


def long_day(day: date) -> str:
    """« jeudi 24 décembre »."""
    return f"{DAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


def short_day(day: date) -> str:
    """« 24 déc. »."""
    return f"{day.day} {SHORT_MONTHS[day.month - 1]}"


def clock(moment: datetime) -> str:
    """« 9 h 05 », « 18 h »."""
    minutes = f"{SPACE}{moment.minute:02d}" if moment.minute else ""
    return f"{moment.hour}{SPACE}h{minutes}"


def euros(amount: float, *, cents: bool = True, sign: bool = False) -> str:
    """« 1 234,50 € », « −20 € »; a gain takes its sign when it is asked."""
    text = f"{abs(amount):,.{2 if cents else 0}f}".replace(",", NARROW_SPACE).replace(".", ",")
    before = MINUS if round(amount, 2) < 0 else "+" if sign and amount > 0 else ""
    return f"{before}{text}{SPACE}€"


def counted(count: int, one: str, many: str) -> str:
    """« 1 mail », « 3 mails »."""
    return f"{count}{SPACE}{many if count > 1 else one}"


def sky(code: int) -> str:
    """What the sky is like for a WMO weather code."""
    return next((label for first, label in reversed(SKIES) if code >= first), SKIES[0][1])
