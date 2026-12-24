"""Every calendar of a Google account, through the application the person created there."""

import urllib.parse
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, with_query
from kit.shapes import CalendarData, Event

API = "https://www.googleapis.com/calendar/v3"
DAYS_AHEAD = 60
PAGE_SIZE = 250


def _pages(context: Context, url: str, **query: object) -> Iterator[dict[str, Any]]:
    """The items of a list, page after page."""
    if context.access_token is None:
        raise ProviderError("appuie d'abord sur « Autoriser »")
    headers = {"Authorization": f"Bearer {context.access_token()}"}
    token = ""
    while True:
        parameters = {**query, "maxResults": PAGE_SIZE, **({"pageToken": token} if token else {})}
        try:
            page = send_json(Request(with_query(url, **parameters), headers=headers))
        except HttpFailure as error:
            if error.status == 403 and "accessNotConfigured" in error.body:
                raise ProviderError("il reste à activer « Google Calendar API » dans ton projet Google") from error
            raise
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


def _read(context: Context) -> tuple[list[str], list[Event]]:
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
            timeMax=(today + timedelta(days=DAYS_AHEAD)).isoformat(),
        )
        events += [_event(item, name) for item in items if item.get("status") != "cancelled" and "start" in item]
    return names, sorted(events, key=lambda event: (event.start, event.title))


def collect(context: Context) -> CalendarData:
    """The appointments of the calendars ticked in Google Agenda, from today on."""
    return CalendarData(_read(context)[1])


def test(context: Context) -> str:
    """Name the calendars read."""
    names, events = _read(context)
    return (
        f"{len(events)} rendez-vous dans : {', '.join(names)}." if names else "Aucun agenda coché dans Google Agenda."
    )
