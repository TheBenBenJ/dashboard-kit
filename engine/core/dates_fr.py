"""The one date formatter of the Dashboard's Python side, in French."""

from __future__ import annotations

import datetime
import re

from core.clock import PARIS_TZ, paris_today

NBSP = chr(160)
WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS = [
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
]
SHORT_MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
MILLISECOND_TIMESTAMP_FLOOR = 1e11
MILLISECONDS_PER_SECOND = 1000
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
SECONDS_PER_HOUR = 3600
ISO_DATE_CHARS = 10
WEEKDAY_ABBREVIATION_CHARS = 3
DAYS_IN_MONTH = 30.44
DAYS_IN_YEAR = 365.25
RELATIVE_IN_DAYS_BELOW = 45
RELATIVE_IN_MONTHS_BELOW = 730

DateLike = datetime.date | datetime.datetime | str | int | float | None


def _clock(hour: int, minute: int) -> str:
    """« 19 h 51 », « 19 h » on the hour, with no-break spaces."""
    return f"{hour}{NBSP}h" + (f"{NBSP}{minute:02d}" if minute else "")


def duration_fr(seconds: float, *, precise: bool = False) -> str:
    """How long something lasts, as `rkDuration` writes it on the page: « 45 s », « 42 min », « 1 h 05 », « 7 h »."""
    total = max(0, round(seconds))
    if total < SECONDS_PER_MINUTE:
        return f"{total}{NBSP}s"
    if precise and total < SECONDS_PER_HOUR:
        minutes, rest = divmod(total, SECONDS_PER_MINUTE)
        return f"{minutes}{NBSP}min" + (f"{NBSP}{rest:02d}" if rest else "")
    hours, minutes = divmod(int(total / SECONDS_PER_MINUTE + 0.5), MINUTES_PER_HOUR)
    return _clock(hours, minutes) if hours else f"{minutes}{NBSP}min"


def _parse(value: DateLike) -> datetime.date | datetime.datetime | str:
    """A date, a datetime (local time), or the finished text for an « HH:MM » input."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        seconds = value if value < MILLISECOND_TIMESTAMP_FLOOR else value / MILLISECONDS_PER_SECOND
        return datetime.datetime.fromtimestamp(seconds)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value
    if not isinstance(value, str):
        raise TypeError(f"Unsupported date value: {value!r}")
    if re.match(r"^\d{1,2}:\d{2}", value):
        hour, minute = value.split(":")[:2]
        return _clock(int(hour), int(minute[:2]))
    if re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d", value):
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00").replace(" ", "T"))
    return datetime.date.fromisoformat(value[:ISO_DATE_CHARS])


def _relative(day: datetime.date, today: datetime.date) -> str:
    """« aujourd’hui », « demain », « hier », « dans 9 jours », « il y a 3 mois »."""
    offset = (day - today).days
    if offset == 0:
        return "aujourd’hui"
    if offset == 1:
        return "demain"
    if offset == -1:
        return "hier"
    distance = abs(offset)
    if distance < RELATIVE_IN_DAYS_BELOW:
        amount = f"{distance}{NBSP}jours"
    elif distance < RELATIVE_IN_MONTHS_BELOW:
        amount = f"{round(distance / DAYS_IN_MONTH)}{NBSP}mois"
    else:
        amount = f"{round(distance / DAYS_IN_YEAR)}{NBSP}ans"
    return ("dans " if offset > 0 else "il y a ") + amount


def date_fr(value: DateLike, style: str = "", today: datetime.date | None = None) -> str:
    """Format a date for the page in French, in one of the styles listed in the module docstring."""
    if value is None or value == "":
        return ""
    parsed = _parse(value)
    if isinstance(parsed, str):
        return parsed
    if isinstance(parsed, datetime.datetime) and parsed.tzinfo:
        parsed = parsed.astimezone(PARIS_TZ) if PARIS_TZ is not None else parsed.astimezone()
    clock = _clock(parsed.hour, parsed.minute) if isinstance(parsed, datetime.datetime) else ""
    if style == "heure":
        return clock
    day = parsed.date() if isinstance(parsed, datetime.datetime) else parsed
    if style == "axe":
        return f"{day.day:02d}/{day.month:02d}"
    today = today or paris_today()
    year = f"{NBSP}{day.year}" if day.year != today.year else ""
    if style == "mois":
        return MONTHS[day.month - 1] + year
    day_number = "1er" if day.day == 1 else str(day.day)
    if style in ("rel", "date+rel"):
        relative = _relative(day, today)
        return relative if style == "rel" else f"{date_fr(day, today=today)} · {relative}"
    if style == "jour":
        return f"{WEEKDAYS[day.weekday()].capitalize()} {day_number}{NBSP}{MONTHS[day.month - 1]}{year}"
    weekday = WEEKDAYS[day.weekday()][:WEEKDAY_ABBREVIATION_CHARS]
    text = f"{weekday}.{NBSP}{day_number}{NBSP}{SHORT_MONTHS[day.month - 1]}{year}"
    return text + (f", {clock}" if clock and style != "date" else "")
