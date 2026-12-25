"""Every calendar of a Google account, through the application the person created there."""

import urllib.parse
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

from kit.contract import Context, ProviderError
from kit.google import Content, ask, tell
from kit.http import HttpFailure
from kit.shapes import CalendarData, Event

API = "https://www.googleapis.com/calendar/v3"
API_NAME = "Google Calendar API"
WRITERS = ("owner", "writer")
MISSING = (404, 410)
DAYS_AHEAD = 60
PAGE_SIZE = 250


def _pages(context: Context, url: str, **query: object) -> Iterator[dict[str, Any]]:
    """The items of a list, page after page."""
    token = ""
    while True:
        parameters = {**query, "maxResults": PAGE_SIZE, **({"pageToken": token} if token else {})}
        page = ask(context, url, API_NAME, **parameters)
        yield from page.get("items", [])
        token = page.get("nextPageToken", "")
        if not token:
            return


def _event(item: dict[str, Any], calendar: str) -> Event:
    start, end = item["start"], item.get("end") or item["start"]
    return Event(
        title=item.get("summary") or "Sans titre",
        start=start.get("dateTime") or start["date"],
        end=end.get("dateTime") or end["date"],
        all_day="date" in start,
        place=item.get("location", ""),
        calendar=calendar,
    )


def _read(context: Context, days: int = DAYS_AHEAD) -> tuple[list[str], list[Event]]:
    """The names of the calendars read, and their appointments."""
    ignored = {name.strip().lower() for name in context.text("excluded").splitlines()}
    today = context.now.replace(hour=0, minute=0, second=0, microsecond=0)
    names, events = [], []
    for calendar in _pages(context, f"{API}/users/me/calendarList"):
        name = calendar.get("summaryOverride") or calendar.get("summary") or "Agenda"
        if not calendar.get("selected") or name.lower() in ignored:
            continue
        names.append(name)
        items = _pages(
            context,
            f"{API}/calendars/{urllib.parse.quote(calendar['id'], safe='')}/events",
            singleEvents="true",
            orderBy="startTime",
            timeZone=context.timezone.key,
            timeMin=today.isoformat(),
            timeMax=(today + timedelta(days=days)).isoformat(),
        )
        events += [_event(item, name) for item in items if item.get("status") != "cancelled" and "start" in item]
    return names, sorted(events, key=lambda event: (event.start, event.title))


def collect(context: Context) -> CalendarData:
    """The appointments of the calendars ticked in Google Agenda, from today on."""
    return CalendarData(_read(context)[1])


def agenda(context: Context, days: int) -> list[Event]:
    """The appointments of the coming days."""
    return _read(context, days)[1]


def _events(context: Context, calendar: str) -> str:
    """The address of the events of the calendar of this name, else of the main one."""
    ident = "primary"
    if calendar:
        found = (
            item["id"]
            for item in _pages(context, f"{API}/users/me/calendarList")
            if calendar.strip().lower() == str(item.get("summaryOverride") or item.get("summary")).lower()
            and item.get("accessRole") in WRITERS
        )
        ident = next(found, "")
        if not ident:
            raise ProviderError(f"aucun agenda « {calendar} » ne se laisse modifier : vérifie son nom")
    return f"{API}/calendars/{urllib.parse.quote(ident, safe='')}/events"


def has_event(context: Context, calendar: str, ident: str) -> bool:
    """Whether an event a chore wrote is still there: the person may have deleted it."""
    try:
        return ask(context, f"{_events(context, calendar)}/{ident}", API_NAME).get("status") != "cancelled"
    except HttpFailure as error:
        if error.status not in MISSING:
            raise
        return False


def write_event(context: Context, calendar: str, ident: str, event: Event, notes: str) -> None:
    """Add an event, or correct the one of this name."""
    key = "date" if event.all_day else "dateTime"
    facts = {"id": ident, "status": "confirmed", "summary": event.title, "location": event.place, "description": notes}
    content = Content.facts({**facts, "start": {key: event.start}, "end": {key: event.end}})
    events = _events(context, calendar)
    try:
        tell(context, f"{events}/{ident}", API_NAME, content, "PUT")
    except HttpFailure as error:
        if error.status not in MISSING:
            raise
        tell(context, events, API_NAME, content)


def erase_event(context: Context, calendar: str, ident: str) -> None:
    """Take out an event a chore wrote."""
    tell(context, f"{_events(context, calendar)}/{ident}", API_NAME, Content(b""), "DELETE")


def test(context: Context) -> str:
    """Name the calendars read."""
    names, events = _read(context)
    return (
        f"{len(events)} rendez-vous dans : {', '.join(names)}." if names else "Aucun agenda coché dans Google Agenda."
    )
