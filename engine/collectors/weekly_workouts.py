#!/usr/bin/env python3
"""Week sessions moved or removed, and their mirror in Google Calendar.

A session moved or removed on the page is moved or removed in the calendar, for the week on screen.

Domain and sync logic live in `core/weekly_workouts.py`. This module keeps the collector CLI entrypoint (`main`)
and backward-compatible forwarding wrappers/aliases until M2/M3 migrate remaining callers directly to `core`.

  python3 collectors/weekly_workouts.py     one sync pass (refresh.py, at every pass)
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path
from typing import Any, Unpack

ROOT = Path(__file__).resolve().parent.parent
# A collector started by its path has only collectors/ on sys.path: the Google calls import `core`.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import weekly_workouts as _core  # noqa: E402
from core import workout_planning  # noqa: E402
from core.paths import store_path  # noqa: E402
from core.weekly_workouts import (  # noqa: E402
    CALENDAR_API,
    DAYS_PER_WEEK,
    DEFAULT_CALENDAR,
    EVENT_DESCRIPTION,
    EVENT_PROPERTY,
    GONE_HTTP_CODES,
    INCIDENT_TEXT_MAX_CHARS,
    PLAN_FILENAME,
    STATE_FILENAME,
    WEEKS_KEPT,
    CalendarCall,
    PlanFacts,
    SessionState,
    monday_of,
    normalize_title,
    week_key,
)
from core.weekly_workouts import GOOGLE_ERRORS as _GOOGLE_ERRORS  # noqa: E402

STATE_FILE = store_path(STATE_FILENAME)
PLAN_FILE = store_path(PLAN_FILENAME)

__all__ = [
    "CALENDAR_API",
    "CalendarCall",
    "DAYS_PER_WEEK",
    "DEFAULT_CALENDAR",
    "EVENT_DESCRIPTION",
    "EVENT_PROPERTY",
    "GONE_HTTP_CODES",
    "INCIDENT_TEXT_MAX_CHARS",
    "PLAN_FILE",
    "PLAN_FILENAME",
    "ROOT",
    "STATE_FILE",
    "STATE_FILENAME",
    "SessionState",
    "WEEKS_KEPT",
    "apply_moves",
    "calendar_id",
    "call_google_calendar",
    "deplacer",
    "log_incident",
    "main",
    "monday_of",
    "move_session",
    "normalize_title",
    "plan_session",
    "read_state",
    "record_plan",
    "remove_session",
    "retirer",
    "sync",
    "week_key",
    "write_state",
]


def _emit(*parts: object) -> None:
    """Write a line on stdout: refresh.py parses it and the journal shows it."""
    sys.stdout.write(" ".join(str(part) for part in parts) + "\n")


def read_state() -> dict[str, dict[str, SessionState]]:
    """Read `{ISO week: {session name: SessionState}}` using this facade's `STATE_FILE`."""
    return _core.read_state(state_file=STATE_FILE)


def write_state(state: dict[str, dict[str, SessionState]], monday: datetime.date) -> None:
    """Persist `state` using this facade's `STATE_FILE`."""
    _core.write_state(state, monday, state_file=STATE_FILE)


def apply_moves(plan: dict[int, str], monday: datetime.date) -> dict[int, str]:
    """Apply saved moves/removals to `plan` using this facade's `STATE_FILE`."""
    return _core.apply_moves(plan, monday, state_file=STATE_FILE)


def record_plan(monday: datetime.date, plan: dict[int, str], **facts: Unpack[PlanFacts]) -> None:
    """Persist the week's plan, and what the build knows beside it, using this facade's `PLAN_FILE`."""
    _core.record_plan(monday, plan, plan_file=PLAN_FILE, **facts)


def calendar_id() -> str:
    """Return the configured Google Calendar write id using this facade's `ROOT`."""
    return _core.calendar_id(root=ROOT)


def call_google_calendar(path: str = "", method: str = "GET", body: dict[str, Any] | None = None, **params: Any) -> Any:
    """Execute one call on the write calendar using this facade's `ROOT`."""
    return _core.call_google_calendar(path, method, body, root=ROOT, **params)


def move_session(
    name: str, target_date: str, today: datetime.date | None = None, call: CalendarCall | None = None
) -> SessionState:
    """Move a session of the week to `target_date` using this facade's state/plan/root."""
    return _core.move_session(name, target_date, today, call, state_file=STATE_FILE, plan_file=PLAN_FILE, root=ROOT)


def plan_session(
    name: str, target_date: str, today: datetime.date | None = None, call: CalendarCall | None = None
) -> str:
    """Plan one more session this week using this facade's state/plan/root; returns the name it got."""
    files = workout_planning.WeekFiles(state=STATE_FILE, plan=PLAN_FILE, root=ROOT)
    return workout_planning.plan_session(name, target_date, today, call, files=files)


def remove_session(name: str, today: datetime.date | None = None, call: CalendarCall | None = None) -> None:
    """Remove a session from this week using this facade's state/plan/root."""
    _core.remove_session(name, today, call, state_file=STATE_FILE, plan_file=PLAN_FILE, root=ROOT)


def log_incident(text: str) -> None:
    """Record a deduplicated `agenda` incident using this facade's `ROOT`."""
    _core.log_incident(text, root=ROOT)


def sync(today: datetime.date | None = None, call: CalendarCall | None = None) -> int:
    """Synchronize current-week workouts using this facade's state/plan/root."""
    return _core.sync(today, call, state_file=STATE_FILE, plan_file=PLAN_FILE, root=ROOT)


def main() -> int:
    """Entry point of the refresh pass: always 0, Google being unreachable is an incident, not a failure."""
    try:
        changes = sync()
    except _GOOGLE_ERRORS as error:
        log_incident(
            f"séances de la semaine non synchronisées avec l'agenda Google : {str(error)[:INCIDENT_TEXT_MAX_CHARS]}"
        )
        _emit("séances de la semaine : agenda Google injoignable")
        return 0
    _emit(f"séances de la semaine : {changes} changement(s)")
    return 0


# Former French names, still called by api/write/__init__.py.
deplacer = move_session
retirer = remove_session


if __name__ == "__main__":
    sys.exit(main())
