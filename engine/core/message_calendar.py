"""Idempotent creation and updates of Google Calendar events found in WhatsApp and Messages conversations.

Uses the Dashboard's existing Google Calendar grant (`google_dashboard`, through `core.google_api`) and the configured
write calendar (`agenda.calendrier_ecriture`, defaulting to `DEFAULT_CALENDAR`). Persistent sync state lives in
`data/stores/messages-agenda.json`, keyed by event (its conversation and its day, `conversation_event_key`), so:
- an unchanged event makes zero Google Calendar API calls;
- an updated event, or one moved to another day under the same title, patches the existing Google event instead of
  creating a twin;
- a manually deleted Google event (HTTP 404/410) is remembered and never recreated for the same reading;
- before creating a new event, the target day is checked to adopt a matching existing event (our private marker or
  the same normalized title on the same day, within 30 minutes when timed).

Raw message texts are never sent to Google Calendar: only the synthesized title, location, action and detail.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
import urllib.error
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from core.clock import PARIS_ZONE_NAME
from core.json_store import write_json_atomic
from core.keychain_secrets import read_json_secret
from core.paths import ROOT, store_path
from core.weekly_workouts import (
    CALENDAR_API,
    DEFAULT_CALENDAR,
    GONE_HTTP_CODES,
    GOOGLE_ERRORS,
    CalendarCall,
    normalize_title,
)

STATE_FILENAME = "messages-agenda.json"
EVENT_PROPERTY = "dashboardMessageEvent"
TIMEZONE = PARIS_ZONE_NAME
DEFAULT_DURATION_MINUTES = 60
TITLE_MAX_CHARS = 120
DESCRIPTION_MAX_CHARS = 800
LOCATION_MAX_CHARS = 200
DAY_LIST_MAX_RESULTS = 50
MATCH_TIME_WINDOW_MINUTES = 30
RETENTION_DAYS = 30
ISO_DATE_CHARS = 10
NO_ACTION_TEXT = "Rien à faire."
CREATED_FOOTER = "Créé par le Dashboard perso."
_CLOCK_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
SYNC_DONE_OUTCOMES = frozenset({"created", "updated", "unchanged", "adopted", "skipped_deleted"})

__all__ = [
    "EVENT_PROPERTY",
    "GOOGLE_ERRORS",
    "STATE_FILENAME",
    "SYNC_DONE_OUTCOMES",
    "CalendarEventSpec",
    "build_event_body",
    "build_event_times",
    "calendar_available",
    "calendar_id_from_config",
    "conversation_event_key",
    "default_calendar_call",
    "find_matching_event",
    "follow_moved_events",
    "load_state",
    "parse_clock_time",
    "save_state",
    "sync_event",
]


@dataclass(slots=True, frozen=True)
class CalendarEventSpec:
    """One synthesized calendar event extracted from a WhatsApp or Messages conversation."""

    key: str
    source_app: str
    conversation_name: str
    date: datetime.date
    title: str
    start_time: str = ""
    end_time: str = ""
    location: str = ""
    action: str = ""
    detail: str = ""

    def body(self) -> dict[str, Any]:
        """Build the Google Calendar event payload for this spec."""
        return build_event_body(self)

    def digest(self) -> str:
        """Stable fingerprint of the event payload sent to Google Calendar."""
        payload = json.dumps(self.body(), ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def parse_clock_time(raw: str) -> datetime.time | None:
    """Parse a strict 24-hour `HH:MM` clock string, returning None when empty or invalid."""
    text = raw.strip()
    match = _CLOCK_PATTERN.match(text)
    if not match:
        return None
    return datetime.time(int(match.group(1)), int(match.group(2)))


def build_event_times(
    day: datetime.date,
    start_time: str = "",
    end_time: str = "",
) -> tuple[dict[str, str], dict[str, str]]:
    """Build Google Calendar `start` and `end` objects: timed when `start_time` is valid, else all-day."""
    start_clock = parse_clock_time(start_time)
    if start_clock is None:
        return {"date": day.isoformat()}, {"date": (day + datetime.timedelta(days=1)).isoformat()}
    start_dt = datetime.datetime.combine(day, start_clock)
    end_clock = parse_clock_time(end_time)
    if end_clock is not None:
        candidate = datetime.datetime.combine(day, end_clock)
        end_dt = candidate if candidate > start_dt else start_dt + datetime.timedelta(minutes=DEFAULT_DURATION_MINUTES)
    else:
        end_dt = start_dt + datetime.timedelta(minutes=DEFAULT_DURATION_MINUTES)
    return (
        {"dateTime": start_dt.isoformat(timespec="seconds"), "timeZone": TIMEZONE},
        {"dateTime": end_dt.isoformat(timespec="seconds"), "timeZone": TIMEZONE},
    )


def _build_description(spec: CalendarEventSpec) -> str:
    """Build the Google Calendar description from the synthesized summary without raw messages."""
    lines = [f"Repéré dans {spec.source_app} ({spec.conversation_name})."]
    action = spec.action.strip()
    if action and action.lower() != NO_ACTION_TEXT.lower():
        lines.append(action)
    detail = spec.detail.strip()
    if detail:
        lines.append(detail)
    lines.append(CREATED_FOOTER)
    return "\n".join(lines)[:DESCRIPTION_MAX_CHARS]


def build_event_body(spec: CalendarEventSpec) -> dict[str, Any]:
    """Build the full Google Calendar event resource payload."""
    start, end = build_event_times(spec.date, spec.start_time, spec.end_time)
    body: dict[str, Any] = {
        "summary": spec.title.strip()[:TITLE_MAX_CHARS],
        "description": _build_description(spec),
        "start": start,
        "end": end,
        "reminders": {"useDefault": True},
        "extendedProperties": {"private": {EVENT_PROPERTY: spec.key}},
    }
    location = spec.location.strip()[:LOCATION_MAX_CHARS]
    if location:
        body["location"] = location
    return body


def calendar_available() -> bool:
    """Return True when the Dashboard's Google Calendar grant is present in the secrets store."""
    return bool(read_json_secret("google_dashboard"))


def calendar_id_from_config(config: dict[str, Any]) -> str:
    """Return the configured Google Calendar write id (or `DEFAULT_CALENDAR`)."""
    agenda = config.get("agenda") if isinstance(config.get("agenda"), dict) else {}
    return str((agenda or {}).get("calendrier_ecriture") or DEFAULT_CALENDAR)


def default_calendar_call(calendar_id: str) -> CalendarCall:
    """Build a Google Calendar API caller bound to `calendar_id` via `core.google_api`."""
    from core import google_api

    base_url = CALENDAR_API + urllib.parse.quote(calendar_id, safe="") + "/events"

    def _call(path: str = "", method: str = "GET", body: dict[str, Any] | None = None, **params: Any) -> dict[str, Any]:
        result = google_api.call(base_url + path, method, body, **params)
        return result if isinstance(result, dict) else {}

    return _call


def _is_gone(error: Exception) -> bool:
    """Return True when Google answered 404 or 410 (the event no longer exists)."""
    return isinstance(error, urllib.error.HTTPError) and error.code in GONE_HTTP_CODES


def _event_day(event: dict[str, Any]) -> datetime.date | None:
    """Extract the local date of a Google Calendar event, or None when missing/invalid."""
    start = event.get("start") or {}
    raw = str(start.get("date") or start.get("dateTime") or "")[:ISO_DATE_CHARS]
    try:
        return datetime.date.fromisoformat(raw)
    except ValueError:
        return None


def _event_minutes(event: dict[str, Any]) -> int | None:
    """Return the local (Europe/Paris) minute-of-day of a timed event, or None for an all-day event."""
    raw = str((event.get("start") or {}).get("dateTime") or "")
    if not raw:
        return None
    try:
        moment = datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is not None:
        moment = moment.astimezone(ZoneInfo(TIMEZONE))
    return moment.hour * 60 + moment.minute


def _is_same_slot(event: dict[str, Any], spec: CalendarEventSpec) -> bool:
    """Whether a same-title event falls on the same slot (within 30 min when both are timed)."""
    if _event_day(event) != spec.date:
        return False
    spec_clock = parse_clock_time(spec.start_time)
    event_min = _event_minutes(event)
    if spec_clock is None or event_min is None:
        return True
    spec_min = spec_clock.hour * 60 + spec_clock.minute
    return abs(event_min - spec_min) <= MATCH_TIME_WINDOW_MINUTES


def find_matching_event(events: list[dict[str, Any]], spec: CalendarEventSpec) -> dict[str, Any] | None:
    """Find an existing live event matching `spec`: first by our private marker, else by same title and slot."""
    wanted_title = normalize_title(spec.title)
    for event in events:
        if event.get("status") == "cancelled":
            continue
        marker = ((event.get("extendedProperties") or {}).get("private") or {}).get(EVENT_PROPERTY)
        if marker == spec.key and _event_day(event) == spec.date:
            return event
    for event in events:
        if event.get("status") == "cancelled":
            continue
        if wanted_title and normalize_title(event.get("summary")) == wanted_title and _is_same_slot(event, spec):
            return event
    return None


def _day_bounds_iso(day: datetime.date) -> tuple[str, str]:
    """Local-offset ISO boundaries covering the full calendar day `day`."""
    start = datetime.datetime.combine(day, datetime.time()).astimezone().isoformat()
    end = datetime.datetime.combine(day + datetime.timedelta(days=1), datetime.time()).astimezone().isoformat()
    return start, end


def _state_record(spec: CalendarEventSpec, uid: str, digest: str) -> dict[str, Any]:
    """Persistent state entry written for a synced Google Calendar event."""
    return {
        "uid": uid,
        "date": spec.date.isoformat(),
        "heure": spec.start_time.strip(),
        "titre": spec.title.strip()[:TITLE_MAX_CHARS],
        "empreinte": digest,
    }


def _patch_body(body: dict[str, Any]) -> dict[str, Any]:
    """The payload that also clears what the event no longer has: Google merges a patch into the stored event, so an
    event losing its hour would keep `dateTime` next to `date` and be refused."""
    cleared = {"date": None, "dateTime": None, "timeZone": None}
    return {"location": "", **body, "start": {**cleared, **body["start"]}, "end": {**cleared, **body["end"]}}


def conversation_event_key(conversation_key: str, day: str) -> str:
    """The key of a conversation's event on `day` (ISO); the conversation's own key for an undated one."""
    return f"{conversation_key}#{day}" if day else conversation_key


def follow_moved_events(
    conversation_key: str, titles: dict[str, str], state: dict[str, dict[str, Any]], *, today: datetime.date
) -> None:
    """Give the upcoming entries of a conversation their event's current key, in place (`titles`: title by event key).

    An entry follows its event when the event changed day under the same title; an entry kept under the conversation's
    own key (the former way, one event per conversation) also follows by its day.
    """
    left_behind = {
        old_key: entry
        for old_key, entry in state.items()
        if old_key not in titles
        and old_key.split("#")[0] == conversation_key
        and str(entry.get("date") or "") >= today.isoformat()
    }
    for key, title in titles.items():
        if key in state:
            continue
        for old_key, entry in left_behind.items():
            is_same_day = old_key == conversation_key and key == conversation_event_key(old_key, entry["date"])
            if is_same_day or normalize_title(entry.get("titre")) == normalize_title(title):
                state[key] = state.pop(old_key)
                del left_behind[old_key]
                break


def _patch_existing(
    entry: dict[str, Any], spec: CalendarEventSpec, digest: str, body: dict[str, Any], call: CalendarCall
) -> str:
    """Patch a tracked event; if Google reports it deleted, remember that and stop recreating it."""
    uid = str(entry["uid"])
    try:
        call("/" + urllib.parse.quote(uid, safe=""), "PATCH", _patch_body(body))
    except urllib.error.HTTPError as error:
        if not _is_gone(error):
            raise
        entry.update(supprime=True, empreinte=digest)
        return "skipped_deleted"
    entry.clear()
    entry.update(_state_record(spec, uid, digest))
    return "updated"


def sync_event(
    spec: CalendarEventSpec,
    state: dict[str, dict[str, Any]],
    *,
    today: datetime.date,
    call: CalendarCall,
) -> str:
    """Ensure `spec` exists in Google Calendar without duplicates. Updates `state` in place.

    Returns one of: `"unchanged"`, `"skipped_deleted"`, `"updated"`, `"adopted"`, `"created"`.
    """
    digest = spec.digest()
    existing_entry = state.get(spec.key)
    active = isinstance(existing_entry, dict) and str(existing_entry.get("date") or "") >= today.isoformat()
    if active:
        assert existing_entry is not None
        if existing_entry.get("empreinte") == digest:
            return "unchanged"
        if existing_entry.get("supprime"):
            return "skipped_deleted"
        if existing_entry.get("uid"):
            return _patch_existing(existing_entry, spec, digest, spec.body(), call)

    time_min, time_max = _day_bounds_iso(spec.date)
    listed = call(timeMin=time_min, timeMax=time_max, singleEvents="true", maxResults=DAY_LIST_MAX_RESULTS)
    matched = find_matching_event(list(listed.get("items") or []), spec)
    if matched and matched.get("id"):
        state[spec.key] = _state_record(spec, str(matched["id"]), digest)
        return "adopted"

    created = call("", "POST", spec.body())
    uid = str(created.get("id") or "")
    state[spec.key] = _state_record(spec, uid, digest)
    return "created"


def load_state(path: Path | None = None, *, root: Path = ROOT) -> dict[str, dict[str, Any]]:
    """Read `messages-agenda.json`, returning `{}` when absent or unreadable."""
    target = path if path is not None else store_path("messages-agenda.json", root=root)
    if not target.exists():
        return {}
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def save_state(
    state: dict[str, dict[str, Any]],
    today: datetime.date,
    path: Path | None = None,
    *,
    root: Path = ROOT,
) -> None:
    """Persist `messages-agenda.json` atomically, pruning entries older than `RETENTION_DAYS`."""
    cutoff = (today - datetime.timedelta(days=RETENTION_DAYS)).isoformat()
    kept = {
        key: entry for key, entry in state.items() if isinstance(entry, dict) and str(entry.get("date") or "") >= cutoff
    }
    target = path if path is not None else store_path("messages-agenda.json", root=root, ensure=True)
    write_json_atomic(target, kept, indent=1)
