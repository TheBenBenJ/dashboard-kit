

from __future__ import annotations

import datetime
import re
import time
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from panels.system.activity_journal import SEARCH_MAX_CHARS, _deployer_unit, merged_activity
from panels.system.shared import load_registry

Event = dict[str, Any]

WEEK_DAYS = 7
SEARCH_MAX_GROUPS = 60
GROUP_MAX_EVENTS = 200
SEARCHED_FIELDS = ("object", "from", "to", "detail", "action")
SIDE_ACTIONS = frozenset({"pièce jointe", "commenté", "modifié", "nettoyé", "worktree retiré"})
_TICKET = re.compile(r"Ticket #?(\d+) : (.+)", re.DOTALL)
_FAILURE = re.compile("échec")


@dataclass(slots=True)
class ActivityGroup:


    day: str
    routine: str
    label: str
    key: str
    title: str
    last: int
    status: str = ""
    count: int = 0
    failed: int = 0
    version: str = ""
    sample: str = ""
    actions: dict[str, int] = field(default_factory=dict)

    def add(self, event: Event) -> None:
        """Count one more event, older than those already counted."""
        action = event["action"]
        self.count += 1
        self.failed += bool(_FAILURE.search(action))
        self.actions[action] = self.actions.get(action, 0) + 1
        self.version = self.version or event.get("to", "")
        self.sample = self.sample or event["object"]
        if not self.status and action not in SIDE_ACTIONS:
            self.status = action

    def to_dict(self) -> dict[str, Any]:
        """The line as the page reads it."""
        return {
            "day": self.day,
            "routine": self.routine,
            "label": self.label,
            "key": self.key,
            "title": self.title,
            "last": self.last,
            "status": self.status,
            "count": self.count,
            "failed": self.failed,
            "version": self.version,
            "sample": self.sample,
            "actions": [{"action": action, "count": count} for action, count in self.actions.items()],
        }


@dataclass(slots=True)
class DayCount:
    """One day of the strip; an unknown count is a day before the journal existed."""

    date: str
    count: int | None
    failed: int = 0

    def to_dict(self) -> dict[str, Any]:
        """The day as the page reads it."""
        return {"date": self.date, "count": self.count, "failed": self.failed}


def _fold(text: str) -> str:
    """Lower case without accents, so that « reglage » finds « réglage »."""
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


def _day(moment: float) -> datetime.date:
    return datetime.date.fromtimestamp(moment)


def _identity(event: Event, deployer: str) -> tuple[str, str]:
    """Key and title of the line an event belongs to; both empty when the routine is one line."""
    ticket = _TICKET.fullmatch(event["object"]) if event["routine"].startswith("ticket") else None
    if ticket:
        return ticket[1], ticket[2]
    if event["routine"] == deployer:
        repo = event["object"].split()[0]
        return repo, repo
    return "", ""


def group_events(events: Iterable[Event], labels: dict[str, str], deployer: str) -> list[ActivityGroup]:
    """The lines of these events (newest first), the latest first."""
    groups: dict[tuple[str, str, str], ActivityGroup] = {}
    for event in events:
        routine: str = event["routine"]
        day = _day(event["t"]).isoformat()
        key, title = _identity(event, deployer)
        group = groups.get((day, routine, key))
        if group is None:
            label = labels.get(routine, routine)
            group = ActivityGroup(day, routine, label, key, title or label, event["t"])
            groups[(day, routine, key)] = group
        group.add(event)
    return list(groups.values())


def count_days(events: list[Event], end: datetime.date) -> list[DayCount]:
    """The week that ends on `end`, oldest first."""
    first = _day(events[-1]["t"]) if events else None
    dates = [end - datetime.timedelta(days=WEEK_DAYS - 1 - index) for index in range(WEEK_DAYS)]
    days = {date: DayCount(date.isoformat(), 0 if first and date >= first else None) for date in dates}
    for event in events:
        date = _day(event["t"])
        if date < dates[0]:
            break
        if date in days:
            day = days[date]
            day.count = (day.count or 0) + 1
            day.failed += bool(_FAILURE.search(event["action"]))
    return list(days.values())


def search_events(events: Iterable[Event], query: str, labels: dict[str, str]) -> list[Event]:
    """The events that hold every word of the query, in what was done or in the name of the routine."""
    words = _fold(query[:SEARCH_MAX_CHARS]).split()

    def text(event: Event) -> str:
        fields = [str(event.get(name, "")) for name in SEARCHED_FIELDS]
        return _fold(" ".join([*fields, labels.get(event["routine"], "")]))

    return [event for event in events if all(word in text(event) for word in words)]


def _is_ticket(event: Event) -> bool:
    return event["routine"].startswith("ticket") and bool(_TICKET.fullmatch(event["object"]))


def _found_lines(events: list[Event], query: str, labels: dict[str, str], deployer: str) -> list[Event]:

    found = search_events(events, query, labels)
    tickets = {(_day(event["t"]), _identity(event, deployer)[0]) for event in found if _is_ticket(event)}
    kept = {id(event) for event in found}
    return [
        event
        for event in events
        if id(event) in kept
        or (tickets and _is_ticket(event) and (_day(event["t"]), _identity(event, deployer)[0]) in tickets)
    ]


def _asked_day(value: str | None, today: datetime.date) -> datetime.date:
    """The day of a parameter, today when it is missing, unreadable or to come."""
    try:
        return min(datetime.date.fromisoformat(value or ""), today)
    except ValueError:
        return today


def _journal() -> tuple[list[Event], dict[str, str], str]:
    """The events, the names of the routines and the unit that deploys."""
    registry = load_registry() or {}
    entries, _, events = merged_activity(registry)
    labels = {entry["id"]: entry.get("label") or entry["id"] for entry in entries}
    return events, labels, _deployer_unit(registry)


def activity_day(params: dict[str, str]) -> dict[str, Any]:
    """GET /systeme/activite/jour: the lines of `jour`, or of every day that answers `q`, and the week ending on `fin` for the strip."""
    events, labels, deployer = _journal()
    today = _day(time.time())
    day = _asked_day(params.get("jour"), today)
    end = _asked_day(params.get("fin"), today)
    query = (params.get("q") or "").strip()
    if query:
        found = _found_lines(events, query, labels, deployer)
    else:
        found = [event for event in events if _day(event["t"]) == day]
    groups = group_events(found, labels, deployer)
    return {
        "today": today.isoformat(),
        "day": day.isoformat(),
        "first": _day(events[-1]["t"]).isoformat() if events else None,
        "days": [count.to_dict() for count in count_days(events, end)],
        "total": len(groups),
        "groups": [group.to_dict() for group in (groups[:SEARCH_MAX_GROUPS] if query else groups)],
    }


def activity_group(params: dict[str, str]) -> dict[str, Any]:

    events, labels, deployer = _journal()
    routine, key = params.get("routine") or "", params.get("cle") or ""
    day = _asked_day(params.get("jour"), _day(time.time()))
    found = [
        event
        for event in events
        if event["routine"] == routine and _day(event["t"]) == day and _identity(event, deployer)[0] == key
    ]
    query = (params.get("q") or "").strip()
    if query and found and not _is_ticket(found[0]):
        found = search_events(found, query, labels)
    return {"total": len(found), "events": found[:GROUP_MAX_EVENTS]}
