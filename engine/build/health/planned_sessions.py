"""What the owner can plan on top of their programme, and the sessions they already added this week.

Pure: `build/health/workouts.py` reads the stores and passes them in.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from build.health.shared import GARMIN_TYPE, broad_category
from build.health.strength import strength_name
from core.weekly_workouts import SessionState, monday_of, normalize_title, week_key

MAX_PAST_CHOICES = 12  # activities offered beside the programme, latest first
STRENGTH_TYPE = "Musculation"
ACTIVITY_TYPES = frozenset(GARMIN_TYPE) | {"Football"}  # the French types; Strava's raw ones are not offered
PLANNED_CATEGORIES = ("muscu", "cardio")


@dataclass(slots=True, frozen=True)
class PlannableSession:
    """One session the page offers to plan. Wire keys in order: nom, cat, programme."""

    name: str
    category: str
    in_program: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"nom": self.name, "cat": self.category, "programme": self.in_program}


def _activity_name(activity: dict[str, Any]) -> str:
    """What a recorded activity is called when it is planned again: its muscles, else its sport."""
    if activity["type"] in (STRENGTH_TYPE, "Renforcement"):
        return strength_name(activity.get("nom"))
    return str(activity["type"])


def plannable_sessions(
    program: list[dict[str, Any]], activities: list[dict[str, Any]], strength: list[dict[str, Any]]
) -> list[PlannableSession]:
    """Every session of the programme, then the other activities already done, the latest first.

    `strength` is the merged strength history (`strength_sessions`), whose sessions carry no `type`.
    """
    activities = activities + [{**session, "type": STRENGTH_TYPE} for session in strength]
    choices = [PlannableSession(session["nom"], session["cat"], True) for session in program]
    seen = {normalize_title(choice.name) for choice in choices}
    past: list[PlannableSession] = []
    for activity in sorted(activities, key=lambda done: done["date"], reverse=True):
        category = broad_category(activity["type"])
        if activity["type"] not in ACTIVITY_TYPES or category not in PLANNED_CATEGORIES:
            continue
        name = _activity_name(activity)
        if normalize_title(name) not in seen:
            seen.add(normalize_title(name))
            past.append(PlannableSession(name, category, False))
    return choices + past[:MAX_PAST_CHOICES]


def added_definitions(program: list[dict[str, Any]], week: dict[str, SessionState]) -> list[dict[str, Any]]:
    """Programme-like definitions of the week's added sessions that the programme does not know by name.

    A repeat (« Full body 2 ») copies the session it repeats, so its card shows the same exercises.
    """
    by_name = {session["nom"]: session for session in program}
    out: list[dict[str, Any]] = []
    for name, session in week.items():
        if not session.get("ajoutee") or name in by_name:
            continue
        base = by_name.get(session.get("base", ""), {"detail": "", "exercices": []})
        out.append({**base, "nom": name, "cat": session["cat"]})
    return out


def without_added(
    days: list[dict[str, Any]], state: dict[str, dict[str, SessionState]], monday: datetime.date
) -> list[dict[str, Any]]:
    """The calendar days of the week from `monday` without the copies of the sessions the Dashboard added.

    A planned « Football » would otherwise be read back as the owner's own soccer evening and take the place of a run.
    Other weeks are left as they are.
    """
    added = {
        normalize_title(name) for name, session in (state.get(week_key(monday)) or {}).items() if session.get("ajoutee")
    }
    if not added:
        return days
    return [
        {**day, "evenements": [e for e in day["evenements"] if normalize_title(e.get("titre")) not in added]}
        if day.get("evenements") and monday_of(datetime.date.fromisoformat(day["date"])) == monday
        else day
        for day in days
    ]
