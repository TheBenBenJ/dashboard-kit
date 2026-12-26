#!/usr/bin/env python3
"""Apply the Google Calendar color code (core/calendar_categories.py) on the Dashboard refresh schedule.

Two passes per refresh: new events get the color of their category once, and a backfill re-colors the past months and
the coming year once per rules version. Neither pass ever overwrites a color chosen by hand: an event is re-colored only
when it has no color or still carries the color the automation gave it.
"""

from __future__ import annotations

import datetime
import json
import logging
import sys
import urllib.error
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.calendar_workouts import Settings, classify_title, normalize_title, read_settings  # noqa: E402
from core import google_api  # noqa: E402
from core.calendar_categories import (  # noqa: E402
    LEGACY_AUTOMATIC_COLORS,
    RULES_VERSION,
    CalendarCategory,
    categorize,
)
from core.clock import utc_now  # noqa: E402
from core.json_store import write_json_atomic  # noqa: E402
from core.paths import store_path  # noqa: E402
from core.refresh_log import record_incident  # noqa: E402

API = "https://www.googleapis.com/calendar/v3"
LOOKBACK = datetime.timedelta(minutes=5)
BACKFILL_PAST = datetime.timedelta(days=183)  # « les mois précédents »: about six months
BACKFILL_AHEAD = datetime.timedelta(days=366)  # events already planned for the coming year
# Google Calendar answers about ten writes a second; a capped pass stays well within the refresh step's 120 s budget
MAX_BACKFILL_PATCHES = 100
TV_WISH_MARK = "📺"
WORKOUT_WORDS = ("tennis", "yoga", "padel", "escalade", "boxe", "squash", "training", "fitness")
# events whose color Google refuses to change or that are not real appointments
SKIPPED_EVENT_TYPES = frozenset({"birthday", "workingLocation", "outOfOffice", "focusTime"})
PERMANENT_HTTP_ERRORS = frozenset({400, 404})
PATCHED, REFUSED, FAILED = "patched", "refused", "failed"
LOG = logging.getLogger(__name__)


@dataclass(slots=True)
class PassResult:
    """What one pass over one calendar did: patched events, failed patches, events left for the next pass."""

    changes: int = 0
    failures: int = 0
    pending: int = 0
    counts: dict[str, int] = field(default_factory=dict)

    def add(self, other: PassResult) -> None:
        """Accumulate another calendar's pass into this total."""
        self.changes += other.changes
        self.failures += other.failures
        self.pending += other.pending
        for label, count in other.counts.items():
            self.counts[label] = self.counts.get(label, 0) + count


def timestamp(value: str) -> datetime.datetime:
    """Normalize Google timestamps before comparing creation and activation dates."""
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(datetime.UTC)


def pages(url: str, **params: str) -> list[dict[str, Any]]:
    """Read every page so a busy calendar cannot silently lose events."""
    items: list[dict[str, Any]] = []
    while True:
        result = google_api.call(url, **params)
        items.extend(result.get("items", []))
        token = result.get("nextPageToken")
        if not token:
            return items
        params["pageToken"] = token


def is_workout(title: str, normalized: str, settings: Settings) -> bool:
    """Recognize personal workouts with the sport page's classification rules plus a few plain sport words."""
    if normalized == " sport " or " seance de sport " in normalized or " entrainement " in normalized:
        return True
    if any(f" {word} " in normalized for word in WORKOUT_WORDS):
        return True
    return bool(classify_title(title, settings))


def event_category(event: dict[str, Any], settings: Settings) -> CalendarCategory:
    """The category of one event, from its title."""
    title = event.get("summary") or ""
    normalized = normalize_title(title)
    workout = is_workout(title, normalized, settings)
    return categorize(normalized, workout=workout, tv_mark=TV_WISH_MARK in title)


def desired_color(event: dict[str, Any], settings: Settings | None = None) -> str:
    """The Google color id the color code gives this event."""
    return event_category(event, settings or read_settings()).color_id


def events_url(calendar_id: str) -> str:
    """Events endpoint of one calendar."""
    return f"{API}/calendars/{urllib.parse.quote(calendar_id, safe='')}/events"


def patch_color(url: str, event_id: str, color: str) -> str:
    """Change only the event's color, without notifying guests.

    Returns `PATCHED`, `REFUSED` when Google rejects this one event for good (400 or 404: kept out of later passes so
    one odd event cannot block the backfill or report an incident every ten minutes) or `FAILED` (retried later).
    """
    try:
        google_api.call(
            f"{url}/{urllib.parse.quote(event_id, safe='')}", "PATCH", {"colorId": color}, sendUpdates="none"
        )
    except urllib.error.HTTPError as error:
        LOG.warning("Google Calendar event color update failed: %s", error)
        return REFUSED if error.code in PERMANENT_HTTP_ERRORS else FAILED
    except (OSError, RuntimeError) as error:
        LOG.warning("Google Calendar event color update failed: %s", error)
        return FAILED
    return PATCHED


def calendar_state(state: dict[str, Any], calendar_id: str) -> dict[str, Any]:
    """The checkpoint, handled event ids and automatic colors of one calendar (older states lack `colors`)."""
    entry = state["calendars"].setdefault(calendar_id, {"checkpoint": state["activated"], "seen": []})
    entry.setdefault("colors", {})
    entry.setdefault("refused", [])
    return entry


def is_colorable(event: dict[str, Any]) -> bool:
    """Real appointments only: cancelled events and Google's special event types are left alone."""
    return (
        bool(event.get("id"))
        and event.get("status") != "cancelled"
        and (event.get("eventType") not in SKIPPED_EVENT_TYPES)
    )


def update_calendar(
    calendar: dict[str, Any], state: dict[str, Any], started: datetime.datetime, settings: Settings
) -> PassResult:
    """Color only creations since activation, leaving earlier events and later manual changes alone."""
    entry = calendar_state(state, calendar["id"])
    activated = timestamp(state["activated"])
    start = max(activated, timestamp(entry["checkpoint"]) - LOOKBACK)
    url = events_url(calendar["id"])
    events = pages(url, updatedMin=start.isoformat(), showDeleted="false", maxResults="2500")
    seen = set(entry["seen"])
    result = PassResult()
    for event in events:
        created = event.get("created")
        if not is_colorable(event) or not created or event["id"] in seen or timestamp(created) < activated:
            continue
        color = desired_color(event, settings)
        outcome = None if event.get("colorId") == color else patch_color(url, event["id"], color)
        if outcome == FAILED:
            result.failures += 1
            continue
        seen.add(event["id"])
        if outcome == REFUSED:
            continue
        result.changes += outcome == PATCHED
        entry["colors"][event["id"]] = color
    entry["seen"] = sorted(seen)
    if not result.failures:
        entry["checkpoint"] = started.isoformat()
    return result


def is_automatic(event: dict[str, Any], entry: dict[str, Any]) -> bool:
    """Whether the event's color may change: none yet, or still the one the automation gave it."""
    current = event.get("colorId")
    if not current:
        return True
    if entry["colors"].get(event["id"]) == current:
        return True
    return event["id"] in entry["seen"] and current in LEGACY_AUTOMATIC_COLORS


def backfill_calendar(
    calendar: dict[str, Any], state: dict[str, Any], started: datetime.datetime, settings: Settings, budget: int
) -> PassResult:
    """Apply the color code to past and upcoming events, at most `budget` patches; the rest waits for the next pass.

    Recurring series are read unexpanded (`singleEvents` false) so the series itself is colored, not one exception per
    occurrence.
    """
    entry = calendar_state(state, calendar["id"])
    url = events_url(calendar["id"])
    window = {"timeMin": (started - BACKFILL_PAST).isoformat(), "timeMax": (started + BACKFILL_AHEAD).isoformat()}
    events = pages(url, showDeleted="false", singleEvents="false", maxResults="2500", **window)
    result = PassResult()
    for event in events:
        if not is_colorable(event) or event["id"] in entry["refused"] or not is_automatic(event, entry):
            continue
        category = event_category(event, settings)
        result.counts[category.label] = result.counts.get(category.label, 0) + 1
        if event.get("colorId") != category.color_id:
            if result.changes >= budget:
                result.pending += 1
                continue
            outcome = patch_color(url, event["id"], category.color_id)
            if outcome != PATCHED:
                result.failures += outcome == FAILED
                if outcome == REFUSED:
                    entry["refused"].append(event["id"])
                continue
            result.changes += 1
        entry["colors"][event["id"]] = category.color_id
    return result


def load_state(state_file: Path, started: datetime.datetime) -> dict[str, Any]:
    """Read the checkpoint, or save the activation time before any write so older events are never mistaken as new."""
    if state_file.exists():
        state: dict[str, Any] = json.loads(state_file.read_text(encoding="utf-8"))
    else:
        state = {"activated": started.isoformat(), "calendars": {}}
        write_json_atomic(state_file, state, indent=1)
    backfill = state.setdefault("backfill", {"version": RULES_VERSION, "done": []})
    if backfill.get("version") != RULES_VERSION:
        state["backfill"] = {"version": RULES_VERSION, "done": []}
    return state


def run_backfill(
    calendar: dict[str, Any], state: dict[str, Any], started: datetime.datetime, settings: Settings, budget: int
) -> PassResult:
    """Backfill one calendar unless this rules version already did; mark it done once nothing is left."""
    done = state["backfill"]["done"]
    if calendar["id"] in done:
        return PassResult()
    if budget <= 0:
        return PassResult(pending=1)  # nothing patched yet: the whole calendar waits for the next pass
    result = backfill_calendar(calendar, state, started, settings, budget)
    if not result.pending and not result.failures:
        done.append(calendar["id"])
    return result


def sync(state_file: Path, now: datetime.datetime | None = None) -> PassResult:
    """Color new events, then continue the backfill; failed patches are retried at the next refresh."""
    started = now or utc_now()
    state = load_state(state_file, started)
    settings = read_settings()
    total = PassResult()
    for calendar in pages(f"{API}/users/me/calendarList", maxResults="250"):
        if calendar.get("accessRole") not in ("owner", "writer"):
            continue
        total.add(update_calendar(calendar, state, started, settings))
        budget = MAX_BACKFILL_PATCHES - total.changes
        total.add(run_backfill(calendar, state, started, settings, budget))
        write_json_atomic(state_file, state, indent=1)
    if total.failures:
        raise RuntimeError(f"{total.failures} Google Calendar event color update(s) failed")
    return total


def summary(result: PassResult) -> str:
    """One line for the refresh journal: what changed, what is left, and the share of each category."""
    line = f"Couleurs Google Agenda : {result.changes} événement(s) recoloré(s)"
    if result.pending:
        line += f", {result.pending} à reprendre"
    if result.counts:
        line += " — " + ", ".join(f"{label} {count}" for label, count in sorted(result.counts.items()))
    return line


def main() -> int:
    """Record connection failures and retry at the next refresh."""
    try:
        result = sync(store_path("google-calendar-colors.json", ensure=True))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, urllib.error.URLError) as error:
        LOG.exception("Google Calendar colors could not be synchronized")
        record_incident("agenda", f"Couleurs Google Agenda non synchronisées : {error}")
        return 1
    sys.stdout.write(summary(result) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
