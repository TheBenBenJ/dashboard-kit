"""Sessions the owner plans themselves for the current week, on top of their programme.

« planifier une nouvelle séance (muscu ou cardio ou tout autre que j'ai déjà faite ou tout autre qui est dans le
programme prédéfini) ». An added session lives in the week's state (`seances-semaine.json`, `ajoutee`) beside the
moves and removals, so that moving it, removing it and its Google event follow the path of every other session.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.clock import paris_today
from core.weekly_workouts import (
    DAYS_PER_WEEK,
    CalendarCall,
    SessionState,
    apply_moves,
    call_google_calendar,
    monday_of,
    push_move_to_google,
    read_state,
    state_lock,
    week_key,
    week_plan,
    write_state,
)

FIRST_REPEAT_NUMBER = 2  # the second « Full body » of a week is « Full body 2 »


@dataclass(slots=True, frozen=True)
class WeekFiles:
    """Where the week is kept; every field defaults to the live store."""

    state: Path | None = None
    plan: Path | None = None
    root: Path | None = None


def _free_name(name: str, taken: set[str]) -> str:
    """`name`, or its first free numbered form: the state and Google know a session of the week by its name."""
    if name not in taken:
        return name
    number = FIRST_REPEAT_NUMBER
    while f"{name} {number}" in taken:
        number += 1
    return f"{name} {number}"


def _is_missed(day: int, category: str, *, monday: datetime.date, today: datetime.date, recorded: list[Any]) -> bool:
    """Whether the session planned on weekday `day` is past without a recorded activity of its category."""
    date = monday + datetime.timedelta(days=day)
    return date < today and [date.isoformat(), category] not in recorded


def plan_session(
    name: str,
    target_date: str,
    today: datetime.date | None = None,
    call: CalendarCall | None = None,
    *,
    files: WeekFiles | None = None,
) -> str:
    """Add the session `name` on `target_date` (YYYY-MM-DD) and return the name it goes by this week.

    A session of that name missed earlier in the week is moved rather than doubled: the page no longer shows it, and
    planning it again means catching it up.
    """
    where = files or WeekFiles()
    now = today if today is not None else paris_today()
    monday, target = monday_of(now), datetime.date.fromisoformat(str(target_date))
    if not now <= target < monday + datetime.timedelta(days=DAYS_PER_WEEK):
        raise ValueError("un jour à venir de cette semaine")
    week = week_key(monday)
    plan = week_plan(week, where.plan)
    category = (plan.get("choix") or {}).get(name)
    if category is None:
        raise ValueError("séance inconnue")
    active_call = call if call is not None else (lambda *a, **kw: call_google_calendar(*a, root=where.root, **kw))
    with state_lock(where.state):
        state = read_state(where.state)
        sessions = state.setdefault(week, {})
        days = apply_moves({int(day): planned for day, planned in plan["plan"].items()}, monday, where.state)
        if target.weekday() in days:
            raise ValueError("ce jour a déjà une séance")
        recorded = plan.get("enregistrees") or []
        kept = {
            planned
            for day, planned in days.items()
            if planned != name or not _is_missed(day, category, monday=monday, today=now, recorded=recorded)
        }
        final = _free_name(name, kept)
        session: SessionState = {**(sessions.get(final) or {}), "jour": target.weekday()}
        session.pop("retiree", None)
        if final not in plan["plan"].values():
            session["ajoutee"] = True
            session["cat"] = category
            if final != name:
                session["base"] = name
        push_move_to_google(session, target, final, week, active_call, root=where.root)
        sessions[final] = session
        write_state(state, monday, where.state)
    return final
