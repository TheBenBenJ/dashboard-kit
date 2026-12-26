"""Keep only the programme workouts that took place, or are still ahead, on the agenda grid.

The Dashboard writes every planned session into Google Calendar and the grid keeps its past days frozen, so a session
never done, or removed after its day, stayed on the grid. An activity on the watch says that the session took place; a
session removed no longer shows, not even greyed. Pure: the orchestrator in `build/calendar/__init__.py` reads the
stores and passes them in.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from core.weekly_workouts import monday_of, normalize_title, week_key


@dataclass(slots=True, frozen=True)
class WorkoutEvidence:
    """What decides whether a programme workout of the grid is shown.

    `categories`: normalized programme session name -> `'muscu'` or `'cardio'`.
    `recorded`: `(ISO date, category)` of every workout the watch recorded.
    `removed`: `(ISO week key, normalized session name)` of the sessions removed from their week.
    """

    categories: dict[str, str]
    recorded: frozenset[tuple[str, str]]
    removed: frozenset[tuple[str, str]]


def removed_sessions(state: dict[str, dict[str, Any]]) -> frozenset[tuple[str, str]]:
    """`(week, normalized name)` of the sessions `seances-semaine.json` marks `retiree`."""
    return frozenset(
        (week, normalize_title(name))
        for week, sessions in state.items()
        if isinstance(sessions, dict)
        for name, session in sessions.items()
        if isinstance(session, dict) and session.get("retiree")
    )


def _keeps(event: dict[str, Any], day: datetime.date, today: datetime.date, evidence: WorkoutEvidence) -> bool:
    """Whether a grid event stays: not a programme session, or neither removed nor past without a watch activity."""
    name = normalize_title(event.get("titre"))
    category = evidence.categories.get(name)
    if category is None:
        return True
    if (week_key(monday_of(day)), name) in evidence.removed:
        return False
    return day >= today or (day.isoformat(), category) in evidence.recorded


def hide_unconfirmed_workouts(
    by_date: dict[str, list[dict[str, Any]]], today: datetime.date, evidence: WorkoutEvidence
) -> None:
    """Drop, in place, removed programme sessions and past ones the watch did not record on their day."""
    for date_iso, events in by_date.items():
        day = datetime.date.fromisoformat(date_iso)
        events[:] = [event for event in events if _keeps(event, day, today, evidence)]
