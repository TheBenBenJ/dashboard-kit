"""« À traiter »: the unread mails, in three columns by age, and the calendar."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from typing import Any

from kit.page.blocks import Mark, Wire
from kit.page.french import capital, clock, long_day, short_day
from kit.page.today import forecasts
from kit.wording import counted

KEY_CHARS = 16
RECENT_DAYS = 7
Data = dict[str, Any]


def _key(mail: Data) -> str:
    """The same key for the same mail, whatever the reading: a box ticked stays ticked."""
    text = f"{mail['sender']}\n{mail['subject']}\n{mail['received']}"
    return hashlib.sha256(text.encode()).hexdigest()[:KEY_CHARS]


def _priority(received: date | None, today: date) -> str:
    """The column of a mail: today, this week, or before."""
    if received is None:
        return "basse"
    if received >= today:
        return "haute"
    return "moyenne" if received > today - timedelta(RECENT_DAYS) else "basse"


def _when(received: datetime | None, now: datetime) -> str:
    """The hour of a mail of today, else its day; nothing when its date was unreadable."""
    if received is None:
        return ""
    return clock(received) if received.date() == now.date() else short_day(received.date())


def mail_lines(mails: Iterable[Data], muted: Iterable[str], now: datetime) -> list[Wire]:
    """The mails as the page lists them, without the senders set aside."""
    lines, aside = [], set(muted)
    for mail in mails:
        if mail["sender"].lower() in aside:
            continue
        received = datetime.fromisoformat(mail["received"]).astimezone(now.tzinfo) if mail["received"] else None
        when = _when(received, now)
        line = {
            "id": _key(mail),
            "cle": f"mail:{_key(mail)}",
            "titre": mail["subject"] or "(sans objet)",
            "expediteur": mail["sender"],
            "meta": " · ".join(filter(None, (mail["sender"], when))),
            "priorite": _priority(received.date() if received else None, now.date()),
        }
        domain = mail.get("address", "").rpartition("@")[2]
        extra = {"domaine": domain, "lien": mail.get("link", "")}
        lines.append({**line, **{key: value for key, value in extra.items() if value}})
    return lines


def mails_block(lines: list[Wire], unread: int) -> Wire:
    """The list of the mails, sorted in columns by the page."""
    return {"type": "items", "titre": capital(counted(unread, "mail non lu", "mails non lus")), "items": lines}


def calendar_block(marks: dict[date, list[Mark]], weather: Data | None, now: datetime) -> Wire:
    """The calendar, by month or by week."""
    today = now.date()
    days = [{"date": f"{day}", "evenements": [mark.to_calendar() for mark in marks[day]]} for day in sorted(marks)]
    label = f"{capital(long_day(today))} · aujourd’hui"
    line = {"date": f"{today}", "label": "Aujourd’hui", "evenements": [], "libelle": label}
    texts = {"titre": "Agenda", "vide": "Rien de prévu sur les prochains jours."}
    return {"type": "agenda", **texts, "jours": [line], "calendrier": days, "meteo": forecasts(weather)}
