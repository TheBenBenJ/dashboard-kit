"""Puts together the data of several connections of the same capability (two calendars, three bank accounts…)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Data = dict[str, Any]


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


def _weather(parts: list[Data]) -> Data:
    return parts[0]


_MERGES: dict[str, Callable[[list[Data]], Data]] = {
    "calendar": _calendar,
    "mail": _mail,
    "news": _news,
    "bank": _bank,
    "music": _music,
    "weather": _weather,
}


def merge(capability: str, parts: list[Data]) -> Data:
    """One set of data for a screen, whatever the number of services behind it."""
    return _MERGES[capability](parts)
