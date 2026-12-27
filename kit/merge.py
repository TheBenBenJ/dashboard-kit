"""Puts together the data of several connections of the same capability (two calendars, three bank accounts…)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

Data = dict[str, Any]
SAME_SESSION_SECONDS = 600  # two services rarely agree on the second a session began


def _all(parts: list[Data], key: str) -> list[Data]:
    return [item for part in parts for item in part.get(key, [])]


def _calendar(parts: list[Data]) -> Data:
    # A day (« 2026-12-24 ») sorts before its hours (« 2026-12-24T09:00 »): whole days come first.
    return {"events": sorted(_all(parts, "events"), key=lambda event: (event["start"], event["title"]))}


def _mail(parts: list[Data]) -> Data:
    mails = sorted(_all(parts, "mails"), key=lambda mail: mail["received"], reverse=True)
    return {"unread": sum(part.get("unread", 0) for part in parts), "mails": mails}


def _news(parts: list[Data]) -> Data:
    articles = {article["url"]: article for article in _all(parts, "articles")}
    return {"articles": sorted(articles.values(), key=lambda article: article["published"], reverse=True)}


def _bank(parts: list[Data]) -> Data:
    days = [part["balances_day"] for part in parts if part.get("accounts") and part.get("balances_day")]
    return {
        "accounts": _all(parts, "accounts"),
        "transactions": sorted(_all(parts, "transactions"), key=lambda item: item["day"], reverse=True),
        "balances_day": min(days, default=""),
    }


def _music(parts: list[Data]) -> Data:
    return {
        "playing": next((part["playing"] for part in parts if part.get("playing")), None),
        "recent": sorted(_all(parts, "recent"), key=lambda track: track["played"], reverse=True),
        **{key: _all(parts, key) for key in ("top", "artists", "playlists")},
    }


def _completed(known: Data, other: Data) -> None:
    """Take from another service what the first one does not know."""
    known.update({key: value for key, value in other.items() if known.get(key) is None})


def _is_same_session(one: Data, other: Data) -> bool:
    gap = datetime.fromisoformat(other["start"]) - datetime.fromisoformat(one["start"])
    return one["source"] != other["source"] and abs(gap.total_seconds()) < SAME_SESSION_SECONDS


def _health(parts: list[Data]) -> Data:
    """Each day and each session once: a watch often tells the same thing to several services."""
    days: dict[str, Data] = {}
    for day in _all(parts, "days"):
        _completed(days.setdefault(day["day"], {}), day)
    sessions: list[Data] = []
    for session in sorted(_all(parts, "workouts"), key=lambda item: datetime.fromisoformat(item["start"])):
        if sessions and _is_same_session(sessions[-1], session):
            _completed(sessions[-1], session)
        else:
            sessions.append(dict(session))
    return {"days": sorted(days.values(), key=lambda day: day["day"]), "workouts": sessions[::-1]}


def _treatment(parts: list[Data]) -> Data:
    """The lists of several people; the pharmacy is the first one written."""
    phone = next((part for part in parts if part["phone"] or part["pharmacy"]), parts[0])
    return {**phone, "medicines": _all(parts, "medicines")}


def _files(parts: list[Data]) -> Data:
    """Each service apart: the person chooses where to look."""
    return {"sources": parts}


def _notes(parts: list[Data]) -> Data:
    """All the notes; what one that holds a code says is asked for by a touch, never sent with the others."""
    notes = sorted(_all(parts, "notes"), key=lambda note: note["modified"], reverse=True)
    covered: Data = {"text": "", "items": [], "links": [], "typed": None}
    return {
        "notes": [{**note, **covered} if note["secret"] else note for note in notes],
        "writable": any(part["writable"] for part in parts),
    }


def _home(parts: list[Data]) -> Data:
    return {key: _all(parts, key) for key in ("devices", "scenes")}


def _records(parts: list[Data]) -> Data:
    """The records of several lists, and what is said of each; the settings are those of the first one."""
    if not parts:
        return {"records": [], "about": "", "settings": {}}
    about = "\n".join(filter(None, (part["about"] for part in parts)))
    return {"records": _all(parts, "records"), "about": about, "settings": parts[0]["settings"]}


def _car(parts: list[Data]) -> Data:
    """What the services last read of each car, beside what the person wrote or imported about theirs."""
    read, written = _apart(parts)
    return {"read": read, **_records(written)}


def _groceries(parts: list[Data]) -> Data:
    """The mails of the shops, one that arrives in two mailboxes once, beside what the person wrote or imported."""
    read, written = _apart(parts)
    mails = {mail["id"]: mail for mail in _all(read, "mails")}
    return {"mails": sorted(mails.values(), key=lambda mail: mail["received"]), **_records(written)}


def _apart(parts: list[Data]) -> tuple[list[Data], list[Data]]:
    """What services read, and the lists of the person."""
    return [part for part in parts if "records" not in part], [part for part in parts if "records" in part]


def _alone(parts: list[Data]) -> Data:
    """What only one service can fill."""
    return parts[0]


_MERGES: dict[str, Callable[[list[Data]], Data]] = {
    "calendar": _calendar,
    "mail": _mail,
    "news": _news,
    "bank": _bank,
    "music": _music,
    "weather": _alone,
    "health": _health,
    "treatment": _treatment,
    "files": _files,
    "notes": _notes,
    "home": _home,
    "car": _car,
    "wealth": _records,
    "medical": _records,
    "groceries": _groceries,
}


def merge(capability: str, parts: list[Data]) -> Data:
    """One set of data for a screen, whatever the number of services behind it."""
    return _MERGES[capability](parts)
