"""Shared domain and Google Calendar sync helpers for weekly workout overrides.

Extracts pure scheduling, persistent override state, and Google Calendar sync logic out of
`collectors/weekly_workouts.py` without import-time filesystem side effects, so `build/`, `api/`, and
`collectors/` can share one source of truth across layer boundaries.
"""

from __future__ import annotations

import datetime
import fcntl
import http.client
import json
import logging
import re
import unicodedata
import urllib.error
import urllib.parse
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, TypedDict, Unpack

from core.clock import paris_today
from core.owner import owner
from core.paths import ROOT, config_path, store_path
from core.refresh_log import record_incident

logger = logging.getLogger(__name__)

STATE_FILENAME = "seances-semaine.json"
PLAN_FILENAME = "seances-semaine-plan.json"
STRAVA_FILENAME = "seances-strava.json"
PROGRAM_FILENAME = "programme-sport.json"
CALENDAR_API = "https://www.googleapis.com/calendar/v3/calendars/"
EVENT_PROPERTY = "dashboardSeance"
DEFAULT_CALENDAR = owner().calendar
WEEKS_KEPT = 8
DAYS_PER_WEEK = 7
ISO_DATE_CHARS = 10  # YYYY-MM-DD
NEVER_ISO = "9999-12-31"
INCIDENT_TEXT_MAX_CHARS = 120
GONE_HTTP_CODES = (404, 410)
CALENDAR_LIST_MAX_RESULTS = 50
WEEK_LIST_MAX_RESULTS = 250  # a week (plus recent lookback) of the write calendar fits in one page
EVENT_DESCRIPTION = "Séance du programme, suivie par le Dashboard perso."
_STRAVA_STRENGTH_TYPES = frozenset({"Musculation", "Renforcement", "WeightTraining", "Workout", "Crossfit"})
_STRAVA_CARDIO_TYPES = frozenset(
    {"Course", "Foot", "Football", "Cardio", "Vélo", "Marche", "Natation", "Randonnée", "Ski"}
)
GOOGLE_ERRORS = (
    OSError,
    urllib.error.URLError,
    http.client.HTTPException,
    ValueError,
    KeyError,
    TypeError,
    RuntimeError,
)

CalendarCall = Callable[..., dict[str, Any]]


class SessionState(TypedDict, total=False):
    """Per-session weekly override and Google Calendar event reference (French wire keys)."""

    jour: int  # weekday the session was moved to, 0 = Monday
    uid: str  # id of the Google event that mirrors it
    retiree: bool  # removed from this week
    ajoutee: bool  # planned by the owner for this week alone, on top of the programme
    cat: str  # added session: `muscu` or `cardio`
    base: str  # added session: the programme session it repeats, when its own name was already taken


class PlanFacts(TypedDict, total=False):
    """What the build knows of the week beside its plan (see `record_plan`)."""

    done_elsewhere: dict[str, datetime.date] | None
    replaced: set[str] | None
    recorded: set[tuple[str, str]] | None
    choices: dict[str, str] | None


def default_state_file() -> Path:
    """Return the `seances-semaine.json` store path lazily without creating directories."""
    return store_path(STATE_FILENAME)


def default_plan_file() -> Path:
    """Return the `seances-semaine-plan.json` store path lazily without creating directories."""
    return store_path(PLAN_FILENAME)


def week_key(monday: datetime.date) -> str:
    """Return the ISO week key of a Monday, e.g. `'2026-W48'`."""
    return "{}-W{:02d}".format(*monday.isocalendar()[:2])


def monday_of(day: datetime.date) -> datetime.date:
    """Return the Monday of the week containing `day`."""
    return day - datetime.timedelta(days=day.weekday())


def _read_json(path: Path, default: Any) -> Any:
    """Read JSON from `path`, returning `default` when missing or logging a warning if unreadable."""
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        logger.warning("weekly_workouts JSON read failed (%s): %s", path, error)
        return default


def _write_json_atomic(path: Path, value: Any) -> None:
    """Write JSON atomically via a temporary sibling file so concurrent readers never see partial data."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)


def read_state(state_file: Path | None = None) -> dict[str, dict[str, SessionState]]:
    """Read `{ISO week: {session name: SessionState}}` from `state_file` (or `{}` if invalid)."""
    target = state_file if state_file is not None else default_state_file()
    state = _read_json(target, {})
    return state if isinstance(state, dict) else {}


def write_state(
    state: dict[str, dict[str, SessionState]], monday: datetime.date, state_file: Path | None = None
) -> None:
    """Persist override state atomically, pruning weeks older than `WEEKS_KEPT`."""
    target = state_file if state_file is not None else default_state_file()
    oldest = week_key(monday - datetime.timedelta(weeks=WEEKS_KEPT))
    _write_json_atomic(target, {week: value for week, value in state.items() if week >= oldest})


@contextmanager
def state_lock(state_file: Path | None = None) -> Iterator[None]:
    """Hold the week's state for one read-change-write: the page server and the refresh pass are two processes.

    Without it, a sync pass that read the state before the owner planned a session would delete its new event as an
    orphan, then write its older state over the addition.
    """
    target = state_file if state_file is not None else default_state_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.with_suffix(".lock").open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def added_categories(state: dict[str, dict[str, SessionState]]) -> dict[str, str]:
    """`{normalized name: category}` of the sessions the owner added, every kept week included."""
    return {
        normalize_title(name): session["cat"]
        for sessions in state.values()
        if isinstance(sessions, dict)
        for name, session in sessions.items()
        if session.get("ajoutee") and session.get("cat")
    }


def apply_moves(plan: dict[int, str], monday: datetime.date, state_file: Path | None = None) -> dict[int, str]:
    """Apply saved week moves and removals to `plan` (`{weekday: name}`) in place and return it."""
    for name, session in (read_state(state_file=state_file).get(week_key(monday)) or {}).items():
        if not session.get("retiree") and session.get("jour") is None:
            continue  # tracked event, the session stays where it is
        for weekday in [weekday for weekday, planned in plan.items() if planned == name]:
            plan.pop(weekday)
        if not session.get("retiree"):
            plan[int(session["jour"])] = name
    return plan


def record_plan(
    monday: datetime.date,
    plan: dict[int, str],
    plan_file: Path | None = None,
    **facts: Unpack[PlanFacts],
) -> None:
    """Persist the week's planned sessions `{weekday: name}` when it changed, for Google Calendar sync.

    `done_elsewhere` (`faites` on the wire) names the sessions Strava saw done on another day of the week, so the
    sync can bring their Google event to that day instead of leaving a twin on the planned day. `recorded`
    (`enregistrees`) lists the `(date, category)` the watch or Strava recorded over the weeks the sync cleans, so a
    session known to the watch alone keeps its event. `choices` (`choix`) maps each session that can be planned to
    its category: the page server accepts no other name.
    """
    target = plan_file if plan_file is not None else default_plan_file()
    new_plan: dict[str, Any] = {
        "semaine": week_key(monday),
        "plan": {str(day): name for day, name in sorted(plan.items())},
    }
    if done_elsewhere := facts.get("done_elsewhere"):
        new_plan["faites"] = {name: day.isoformat() for name, day in sorted(done_elsewhere.items())}
    if replaced := facts.get("replaced"):
        new_plan["remplacees"] = sorted(replaced)
    since = (monday - datetime.timedelta(weeks=WEEKS_KEPT)).isoformat()
    recent = sorted([day, category] for day, category in facts.get("recorded") or () if day >= since)
    if recent:
        new_plan["enregistrees"] = recent
    if choices := facts.get("choices"):
        new_plan["choix"] = choices
    if _read_json(target, None) != new_plan:
        _write_json_atomic(target, new_plan)


@dataclass(slots=True, frozen=True)
class _PendingSession:
    """A planned session that nothing done on its own day accounts for yet."""

    day: int
    name: str
    category: str


def _pick_pending(pending: list[_PendingSession], category: str, day: int) -> _PendingSession | None:
    """The session an activity of `category` on `day` stands for: the latest missed one, else the next one."""
    same = [session for session in pending if session.category == category]
    earlier = [session for session in same if session.day < day]
    if earlier:
        return max(earlier, key=lambda session: session.day)
    later = [session for session in same if session.day > day]
    return min(later, key=lambda session: session.day) if later else None


def sessions_done_elsewhere(
    plan: dict[int, str],
    *,
    categories: dict[str, str],
    done_by_day: dict[int, set[str]],
    tracked: set[str],
    monday: datetime.date,
) -> dict[str, datetime.date]:
    """Return `{session name: date}` for tracked sessions done (per Strava) on a day other than their planned one.

    An activity counts for the session of its own day when the categories match; otherwise it stands for a session
    of the same category that is still undone: the latest missed one first (a catch-up), else the next one (done
    ahead). Each session is matched once.
    """
    pending = [
        _PendingSession(day, name, categories[name])
        for day, name in sorted(plan.items())
        if name in tracked and name in categories and categories[name] not in done_by_day.get(day, set())
    ]
    found: dict[str, datetime.date] = {}
    for day in sorted(done_by_day):
        for category in sorted(done_by_day[day]):
            if day in plan and categories.get(plan[day]) == category:
                continue  # done where it was planned
            session = _pick_pending(pending, category, day)
            if session is None:
                continue
            found[session.name] = monday + datetime.timedelta(days=day)
            pending = [other for other in pending if other.name != session.name]
    return found


def calendar_id(root: Path | None = None) -> str:
    """Return the configured Google Calendar write id (or `DEFAULT_CALENDAR`)."""
    base_root = root if root is not None else ROOT
    config = _read_json(config_path("routine-config.json", root=base_root), {})
    return (config.get("agenda") or {}).get("calendrier_ecriture") or DEFAULT_CALENDAR


def call_google_calendar(
    path: str = "",
    method: str = "GET",
    body: dict[str, Any] | None = None,
    *,
    root: Path | None = None,
    **params: Any,
) -> Any:
    """Execute one Google Calendar API request against the write calendar via `core.google_api`."""
    from core import google_api

    url = CALENDAR_API + urllib.parse.quote(calendar_id(root=root), safe="") + "/events" + path
    return google_api.call(url, method, body, **params)


def normalize_title(title: str | None) -> str:
    """Normalize a workout title to lowercase ASCII tokens for accent/spacing-insensitive matching."""
    ascii_title = unicodedata.normalize("NFD", title or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", ascii_title).strip()


def _build_event(name: str, date: datetime.date, week: str) -> dict[str, Any]:
    """Build the all-day Google Calendar event payload tagged with `EVENT_PROPERTY`."""
    return {
        "summary": name,
        "start": {"date": date.isoformat()},
        "end": {"date": (date + datetime.timedelta(days=1)).isoformat()},
        "transparency": "transparent",
        "reminders": {"useDefault": False},
        "extendedProperties": {"private": {EVENT_PROPERTY: f"{week}|{name}"}},
        "description": EVENT_DESCRIPTION,
    }


def _is_gone(error: Exception) -> bool:
    """Return True when `error` is an HTTP 404/410 indicating the Google event no longer exists."""
    return isinstance(error, urllib.error.HTTPError) and error.code in GONE_HTTP_CODES


def _read_event(uid: str, call: CalendarCall) -> dict[str, Any] | None:
    """Fetch an event from Google Calendar, returning None when deleted or cancelled."""
    try:
        event = call("/" + urllib.parse.quote(uid, safe=""))
    except urllib.error.HTTPError as error:
        if _is_gone(error):
            return None
        raise
    return None if event.get("status") == "cancelled" else event


def _midnight_iso(date: datetime.date) -> str:
    """Return the local-offset ISO timestamp for midnight at the start of `date`."""
    return datetime.datetime.combine(date, datetime.time()).astimezone().isoformat()


def _create_event(name: str, date: datetime.date, week: str, call: CalendarCall) -> str:
    """Create the session's Google Calendar event, or adopt an existing matching all-day event on `date`."""
    day = call(
        timeMin=_midnight_iso(date),
        singleEvents="true",
        maxResults=CALENDAR_LIST_MAX_RESULTS,
        timeMax=_midnight_iso(date + datetime.timedelta(days=1)),
    )
    for event in day.get("items", []):
        if (
            event.get("status") != "cancelled"
            and normalize_title(event.get("summary")) == normalize_title(name)
            and "date" in event.get("start", {})
        ):
            return str(event["id"])
    return str(call("", "POST", _build_event(name, date, week))["id"])


def _event_date(event: dict[str, Any]) -> datetime.date:
    """Extract the scheduled calendar date from a Google Calendar event."""
    start = event.get("start", {})
    return datetime.date.fromisoformat((start.get("date") or start.get("dateTime", ""))[:ISO_DATE_CHARS])


def week_plan(week: str, plan_file: Path | None = None) -> dict[str, Any]:
    """Load the plan the build wrote for `week`, or raise `ValueError` when it wrote none yet."""
    plan = _read_json(plan_file if plan_file is not None else default_plan_file(), {})
    if plan.get("semaine") != week:
        raise ValueError("séance absente de cette semaine")
    return plan


def _require_planned(
    name: str, week: str, sessions: dict[str, SessionState], plan_file: Path | None = None
) -> dict[str, Any]:
    """Load `week`'s plan and raise `ValueError` if missing or if `name` is not of this week.

    A session the state knows counts too: just added or just removed, the plan file does not hold it, and both must
    still move (a removal is undone by moving the session back).
    """
    plan = week_plan(week, plan_file)
    if name not in plan["plan"].values() and name not in sessions:
        raise ValueError("séance absente de cette semaine")
    return plan


def log_incident(text: str, *, root: Path | None = None) -> None:
    """Record a deduplicated `agenda` incident via `core.refresh_log.record_incident`."""
    record_incident("agenda", text, root=root if root is not None else ROOT)


def push_move_to_google(
    session: SessionState,
    target: datetime.date,
    name: str,
    week: str,
    call: CalendarCall,
    *,
    root: Path | None = None,
) -> None:
    """Move or create the session's Google event, falling back to an incident log on Google errors."""
    try:
        if session.get("uid"):
            call(
                "/" + urllib.parse.quote(session["uid"], safe=""),
                "PATCH",
                {
                    "start": {"date": target.isoformat()},
                    "end": {"date": (target + datetime.timedelta(days=1)).isoformat()},
                },
            )
        else:
            session["uid"] = _create_event(name, target, week, call)
    except GOOGLE_ERRORS as error:
        # Google unreachable or no consent: the page keeps the moved session, the next pass recreates the event.
        session.pop("uid", None)
        log_incident(
            f"séance « {name} » déplacée sans l'agenda Google : {str(error)[:INCIDENT_TEXT_MAX_CHARS]}",
            root=root,
        )


def move_session(  # noqa: PLR0913  # preserves backward-compatible positional signature plus path overrides
    name: str,
    target_date: str,
    today: datetime.date | None = None,
    call: CalendarCall | None = None,
    *,
    state_file: Path | None = None,
    plan_file: Path | None = None,
    root: Path | None = None,
) -> SessionState:
    """Move a session of the current week to `target_date` (YYYY-MM-DD), updating Google if reachable."""
    active_today = today if today is not None else paris_today()
    active_call = call if call is not None else (lambda *a, **kw: call_google_calendar(*a, root=root, **kw))
    target = datetime.date.fromisoformat(str(target_date))
    monday = monday_of(active_today)
    if not monday <= target < monday + datetime.timedelta(days=DAYS_PER_WEEK) or target < active_today:
        raise ValueError("un jour à venir de cette semaine")
    week = week_key(monday)
    with state_lock(state_file):
        state = read_state(state_file=state_file)
        sessions = state.setdefault(week, {})
        plan = _require_planned(name, week, sessions, plan_file=plan_file)
        planned = {int(day): planned_name for day, planned_name in plan["plan"].items()}
        days = apply_moves(planned, monday, state_file=state_file)
        if days.get(target.weekday(), name) != name:
            raise ValueError("ce jour a déjà une séance")
        session: SessionState = {**sessions.get(name, {}), "jour": target.weekday()}
        session.pop("retiree", None)
        push_move_to_google(session, target, name, week, active_call, root=root)
        sessions[name] = session
        write_state(state, monday, state_file=state_file)
    return session


def remove_session(
    name: str,
    today: datetime.date | None = None,
    call: CalendarCall | None = None,
    *,
    state_file: Path | None = None,
    plan_file: Path | None = None,
    root: Path | None = None,
) -> None:
    """Remove a session from this week (keeping the fixed plan) and delete its Google event if present."""
    active_today = today if today is not None else paris_today()
    active_call = call if call is not None else (lambda *a, **kw: call_google_calendar(*a, root=root, **kw))
    monday = monday_of(active_today)
    week = week_key(monday)
    with state_lock(state_file):
        state = read_state(state_file=state_file)
        sessions = state.setdefault(week, {})
        _require_planned(name, week, sessions, plan_file=plan_file)
        before = sessions.get(name) or {}
        removed: SessionState = {"retiree": True}
        if before.get("ajoutee"):  # what it is must survive, for the removal to be undone
            removed = {**before, "retiree": True}
            removed.pop("uid", None)
        uid = before.get("uid")
        if uid and not _delete_removed_event(uid, name, active_call, root=root):
            removed["uid"] = uid
        sessions[name] = removed
        write_state(state, monday, state_file=state_file)


def _delete_removed_event(uid: str, name: str, call: CalendarCall, *, root: Path | None) -> bool:
    """Delete the event of a removed session; False (and an incident) when Google must be asked again later."""
    try:
        call("/" + urllib.parse.quote(uid, safe=""), "DELETE")
    except GOOGLE_ERRORS as error:
        if _is_gone(error):
            return True
        log_incident(
            f"séance « {name} » retirée sans l'agenda Google : {str(error)[:INCIDENT_TEXT_MAX_CHARS]}", root=root
        )
        return False
    return True


def _follow_google_event(
    session: SessionState, event: dict[str, Any] | None, date: datetime.date, monday: datetime.date
) -> SessionState | None:
    """Compute the updated `SessionState` from a Google event, or None when nothing changed."""
    if event is None:  # deleted in Google: removed from the week
        return {"retiree": True}
    seen = _event_date(event)
    if seen == date:
        return None
    if monday <= seen < monday + datetime.timedelta(days=DAYS_PER_WEEK):
        return {**session, "jour": seen.weekday()}
    return {"retiree": True}  # moved out of the week: it is no longer in it


def _event_tag(event: dict[str, Any]) -> str:
    """Return the `week|name` mark the Dashboard puts on the events it creates ("" for anyone else's)."""
    private = (event.get("extendedProperties") or {}).get("private") or {}
    return str(private.get(EVENT_PROPERTY) or "")


def _event_day(event: dict[str, Any]) -> datetime.date | None:
    """Return the event's date, or None when Google sent no usable start."""
    try:
        return _event_date(event)
    except ValueError:
        return None


def _same_title(event: dict[str, Any], name: str) -> bool:
    """Whether the event carries the session's name (accents, case and spacing ignored)."""
    return normalize_title(event.get("summary")) == normalize_title(name)


@dataclass(slots=True, frozen=True)
class _StravaCoverage:
    """Strava sessions read from `seances-strava.json`, with the date bounds where absence is reliable."""

    since: datetime.date | None
    fetched_on: datetime.date
    categories_by_day: dict[datetime.date, frozenset[str]]

    def covers(self, day: datetime.date, today: datetime.date) -> bool:
        """Whether `day` is strictly past and covered by a Strava fetch made after `day` ended."""
        if day >= today or day >= self.fetched_on:
            return False
        return self.since is None or day >= self.since

    def found(self, day: datetime.date, category: str | None) -> bool:
        """Whether Strava recorded a matching workout on `day` (any workout when `category` is unknown)."""
        recorded = self.categories_by_day.get(day, frozenset())
        return (category in recorded) if category else bool(recorded)


def _with_recorded(strava: _StravaCoverage, recorded: list[list[str]]) -> _StravaCoverage:
    """The Strava coverage completed with the plan file's `enregistrees`: the watch is as good a proof."""
    by_day = {day: set(categories) for day, categories in strava.categories_by_day.items()}
    for raw_day, category in recorded:
        day = _parse_iso_date(raw_day)
        if day is not None:
            by_day.setdefault(day, set()).add(category)
    return replace(strava, categories_by_day={day: frozenset(found) for day, found in by_day.items()})


def _parse_iso_date(raw: Any) -> datetime.date | None:
    """Parse an ISO YYYY-MM-DD prefix, returning None when missing or malformed."""
    if not raw:
        return None
    try:
        return datetime.date.fromisoformat(str(raw)[:ISO_DATE_CHARS])
    except ValueError:
        return None


def _strava_category(activity_type: str | None) -> str | None:
    """Map a Strava session type to `'muscu'`, `'cardio'`, or None."""
    if activity_type in _STRAVA_STRENGTH_TYPES:
        return "muscu"
    if activity_type in _STRAVA_CARDIO_TYPES:
        return "cardio"
    return None


def _load_strava_coverage(strava_file: Path) -> _StravaCoverage | None:
    """Read `seances-strava.json` into `_StravaCoverage`, or None when missing, unreadable, or incomplete."""
    data = _read_json(strava_file, None)
    if not isinstance(data, dict) or not isinstance(data.get("seances"), list):
        return None
    fetched_on = _parse_iso_date(data.get("releve_le"))
    if fetched_on is None:
        return None
    since = _parse_iso_date(data.get("depuis"))
    by_day: dict[datetime.date, set[str]] = {}
    for item in data["seances"]:
        if not isinstance(item, dict):
            continue
        day = _parse_iso_date(item.get("date"))
        category = _strava_category(item.get("type"))
        if day is not None and category is not None:
            by_day.setdefault(day, set()).add(category)
    return _StravaCoverage(
        since=since,
        fetched_on=fetched_on,
        categories_by_day={day: frozenset(cats) for day, cats in by_day.items()},
    )


def session_categories(root: Path | None = None) -> dict[str, str]:
    """Map normalized session names from `programme-sport.json` to `'muscu'` or `'cardio'`."""
    base_root = root if root is not None else ROOT
    path = config_path(PROGRAM_FILENAME, root=base_root)
    if not path.exists() and base_root != ROOT:
        path = config_path(PROGRAM_FILENAME, root=ROOT)
    data = _read_json(path, {})
    if not isinstance(data, dict):
        return {}
    categories: dict[str, str] = {}
    for item in data.get("seances") or []:
        if isinstance(item, dict) and item.get("nom") and item.get("cat"):
            categories[normalize_title(str(item["nom"]))] = str(item["cat"])
    for name in ((data.get("plan_course") or {}).get("noms") or {}).values():
        if name:
            categories[normalize_title(str(name))] = "cardio"
    return categories


def program_start(root: Path | None = None) -> str:
    """ISO date from which the Dashboard plans the sessions (`plan_depuis`), or a date never reached when unset."""
    data = _read_json(config_path(PROGRAM_FILENAME, root=root if root is not None else ROOT), {})
    return str(data.get("plan_depuis") or NEVER_ISO)


@dataclass(slots=True)
class _WeekSync:
    """One sync pass over a week: the write calendar's events of that week and the Google writes made on them."""

    monday: datetime.date
    today: datetime.date
    call: CalendarCall
    followed: frozenset[str] = frozenset()  # ids of the events the state follows, every week kept
    events: list[dict[str, Any]] = field(default_factory=list)
    past_events: list[dict[str, Any]] = field(default_factory=list)
    writes: int = 0

    @property
    def week(self) -> str:
        """The ISO week key the Dashboard's marks carry."""
        return week_key(self.monday)

    def in_week(self, day: datetime.date | None) -> bool:
        """Whether `day` falls in the synced week."""
        return day is not None and self.monday <= day < self.monday + datetime.timedelta(days=DAYS_PER_WEEK)

    def is_followed(self, event: dict[str, Any]) -> bool:
        """Whether the Dashboard created this event, or adopted the owner's own as one of its sessions."""
        return bool(_event_tag(event)) or str(event.get("id") or "") in self.followed

    def _record_listed_event(self, event: dict[str, Any], start: datetime.date, *, lookback_weeks: int) -> None:
        """Sort one live Google event into the current week or the past Dashboard-event lookback."""
        if event.get("status") == "cancelled":
            return
        day = _event_day(event)
        if self.in_week(day):
            self.events.append(event)
        elif lookback_weeks and day is not None and start <= day < self.monday and self.is_followed(event):
            self.past_events.append(event)

    def load(self, *, lookback_weeks: int = 0) -> None:
        """List live events of the write calendar (this week, plus `lookback_weeks` of past Dashboard events)."""
        start = self.monday - datetime.timedelta(weeks=lookback_weeks)
        end = self.monday + datetime.timedelta(days=DAYS_PER_WEEK)
        page = None
        while True:
            answer = self.call(
                timeMin=_midnight_iso(start),
                timeMax=_midnight_iso(end),
                singleEvents="true",
                maxResults=WEEK_LIST_MAX_RESULTS,
                **({"pageToken": page} if page else {}),
            )
            for event in answer.get("items", []):
                self._record_listed_event(event, start, lookback_weeks=lookback_weeks)
            page = answer.get("nextPageToken")
            if not page:
                return

    def find(self, uid: str | None) -> dict[str, Any] | None:
        """The listed event with this id, if any."""
        return next((event for event in self.events if uid and event.get("id") == uid), None)

    def twins(self, name: str) -> list[dict[str, Any]]:
        """The week's events the Dashboard created for this session."""
        mark = f"{self.week}|{name}"
        return [event for event in self.events if _event_tag(event) == mark]

    def delete(self, event: dict[str, Any]) -> None:
        """Delete an event (one already gone is fine) and forget it."""
        try:
            self.call("/" + urllib.parse.quote(event["id"], safe=""), "DELETE")
        except urllib.error.HTTPError as error:
            if not _is_gone(error):
                raise
        if event in self.events:
            self.events.remove(event)
        elif event in self.past_events:
            self.past_events.remove(event)
        self.writes += 1

    def move(self, event: dict[str, Any], day: datetime.date) -> None:
        """Move an all-day event to `day`."""
        dates = {"start": {"date": day.isoformat()}, "end": {"date": (day + datetime.timedelta(days=1)).isoformat()}}
        self.call("/" + urllib.parse.quote(event["id"], safe=""), "PATCH", dates)
        event.update(dates)
        self.writes += 1

    def create(self, name: str, day: datetime.date) -> str:
        """Create the session's event on `day` and return its id."""
        body = _build_event(name, day, self.week)
        uid = str(self.call("", "POST", body)["id"])
        self.events.append({"id": uid, **body})
        return uid


def _preferred(events: list[dict[str, Any]], day: datetime.date) -> dict[str, Any]:
    """The event to keep among twins: the one already on `day`, else the first."""
    return next((event for event in events if _event_day(event) == day), events[0])


def _settle_tracked(week: _WeekSync, name: str, session: SessionState, date: datetime.date) -> SessionState | None:
    """Follow the session's Google event (Google wins) and delete the Dashboard's twins of it.

    When the followed event was deleted but a twin is left, the twin takes over rather than the session leaving the
    week: the owner deleting one of two copies must not remove the session.
    """
    uid = session["uid"]
    current = week.find(uid) or _read_event(uid, week.call)
    twins = [event for event in week.twins(name) if event.get("id") != uid]
    adopted: SessionState | None = None
    if current is None and twins:
        current = _preferred(twins, date)
        twins.remove(current)
        adopted = {**session, "uid": str(current["id"])}
    for twin in twins:
        week.delete(twin)
    followed = _follow_google_event(adopted or session, current, date, week.monday)
    return followed or adopted


def _settle_untracked(week: _WeekSync, name: str, session: SessionState, date: datetime.date) -> SessionState | None:
    """Adopt the session's event (the owner's own on `date`, else a Dashboard twin), or create it from today on.

    The Dashboard is the authority here (no event followed yet): an adopted twin goes to `date`, the others are deleted.
    The owner's own events are adopted, never deleted.
    """
    own = [
        event
        for event in week.events
        if not _event_tag(event)
        and _same_title(event, name)
        and "date" in event.get("start", {})
        and _event_day(event) == date
    ]
    twins = week.twins(name)
    if not own and not twins:
        return None if date < week.today else {**session, "uid": week.create(name, date)}
    kept = _preferred(own + twins, date)
    for twin in twins:
        if twin is not kept:
            week.delete(twin)
    if _event_day(kept) != date:
        week.move(kept, date)
    return {**session, "uid": str(kept["id"])}


def _settle_done_elsewhere(
    week: _WeekSync, name: str, session: SessionState, done_on: datetime.date, *, day_free: bool
) -> SessionState | None:
    """Strava saw the session done on `done_on`: leave one event for it, on that day.

    The owner's own event of the session on that day wins and the Dashboard's is deleted; otherwise the Dashboard's
    event moves there, or, that day holding another session, is deleted when still ahead (a done session must not stay
    announced). Only the Dashboard's own events are touched.
    """
    kept = week.find(session.get("uid"))
    if kept is None or not _event_tag(kept) or _event_day(kept) == done_on:
        return None
    own = next(
        (
            event
            for event in week.events
            if event is not kept and _same_title(event, name) and _event_day(event) == done_on
        ),
        None,
    )
    if own is not None:
        week.delete(kept)
        return {**session, "jour": done_on.weekday(), "uid": str(own["id"])}
    if day_free:
        week.move(kept, done_on)
        return {**session, "jour": done_on.weekday()}
    if (_event_day(kept) or done_on) >= week.today:
        week.delete(kept)
        return {"retiree": True}
    return None


def _delete_orphans(week: _WeekSync, planned: set[str], sessions: dict[str, SessionState], replaced: set[str]) -> None:
    """Delete marked events that left the plan, including past events explicitly replaced by soccer."""
    for event in list(week.events):
        marked_week, _, name = _event_tag(event).partition("|")
        if marked_week != week.week:
            continue
        if name in planned and not (sessions.get(name) or {}).get("retiree"):
            continue
        if name in replaced or (_event_day(event) or week.today) >= week.today:
            week.delete(event)
            _clear_deleted_uid(sessions, name, str(event.get("id") or ""))


def _effective_days(plan: dict[str, str], sessions: dict[str, SessionState]) -> dict[int, str]:
    """`{weekday: name}` once the week's moves and removals are applied."""
    days: dict[int, str] = {}
    for day, name in plan.items():
        session = sessions.get(name) or {}
        if not session.get("retiree"):
            days[int(session["jour"]) if session.get("jour") is not None else int(day)] = name
    return days


def _with_added(plan: dict[str, str], sessions: dict[str, SessionState]) -> list[tuple[int, str]]:
    """`(weekday, name)` of the plan file, plus the sessions added since the build wrote it."""
    pairs = [(int(day), name) for day, name in plan.items()]
    known = {name for _, name in pairs}
    pairs += [
        (session["jour"], name)
        for name, session in sessions.items()
        if session.get("ajoutee") and not session.get("retiree") and name not in known
    ]
    return sorted(pairs)


def _done_dates(plan: dict[str, Any], week: _WeekSync) -> dict[str, datetime.date]:
    """The plan file's `faites`, kept when they fall in the week and not after today."""
    found: dict[str, datetime.date] = {}
    for name, raw in (plan.get("faites") or {}).items():
        try:
            day = datetime.date.fromisoformat(str(raw))
        except ValueError:
            continue
        if week.in_week(day) and day <= week.today:
            found[name] = day
    return found


def _sync_week(week: _WeekSync, plan: dict[str, Any], sessions: dict[str, SessionState]) -> int:
    """Bring the week's Google events in line with the plan: one event per session, none for a removed one."""
    changes = 0
    for session in sessions.values():
        if not session.get("retiree") or not session.get("uid"):
            continue
        try:
            week.call("/" + urllib.parse.quote(session["uid"], safe=""), "DELETE")
        except GOOGLE_ERRORS as error:
            if not _is_gone(error):
                raise
        session.pop("uid")
        changes += 1
    done = _done_dates(plan, week)
    replaced = set(plan.get("remplacees") or [])
    planned = _with_added(plan["plan"], sessions)
    for day, name in planned:
        if name in replaced:
            continue
        session = sessions.get(name) or {}
        if session.get("retiree"):
            continue
        moved_to = session["jour"] if session.get("jour") is not None else day
        date = week.monday + datetime.timedelta(days=moved_to)
        settle = _settle_tracked if session.get("uid") else _settle_untracked
        update = settle(week, name, session, date)
        if update is not None:
            sessions[name] = session = update
            changes += 1
        if name not in done or session.get("retiree"):
            continue
        holder = _effective_days(plan["plan"], sessions).get(done[name].weekday())
        update = _settle_done_elsewhere(week, name, session, done[name], day_free=holder in (None, name))
        if update is not None:
            sessions[name] = update
            changes += 1
    _delete_orphans(week, {name for _, name in planned} - replaced, sessions, replaced)
    return changes + week.writes


def _clear_deleted_uid(sessions: dict[str, SessionState], name: str, event_id: str) -> None:
    """Forget the deleted event's uid without marking `retiree`, so the missed session stays in the plan."""
    tracked = sessions.get(name)
    if not tracked or tracked.get("uid") != event_id:
        return
    tracked.pop("uid", None)
    if not tracked:
        sessions.pop(name, None)


def _followed_ids(state: dict[str, dict[str, SessionState]]) -> frozenset[str]:
    """Ids of the Google events the state follows, over the weeks it keeps."""
    return frozenset(session["uid"] for sessions in state.values() for session in sessions.values() if "uid" in session)


def _past_session_category(event: dict[str, Any], categories: dict[str, str]) -> tuple[bool, str | None]:
    """`(is a program session, its category)`; an adopted event renamed since is the owner's again."""
    name = _event_tag(event).partition("|")[2]
    category = categories.get(normalize_title(name or event.get("summary")))
    return bool(_event_tag(event)) or category is not None, category


def _delete_unmatched_past(
    week: _WeekSync,
    strava: _StravaCoverage,
    categories: dict[str, str],
    state: dict[str, dict[str, SessionState]],
) -> None:
    """Delete past program events not matched by a recorded session of the same category on that day.

    Only the events the Dashboard created or follows are deleted; the owner's other events stay untouched.
    """
    candidates = [event for event in week.events if week.is_followed(event)] + list(week.past_events)
    for event in candidates:
        day = _event_day(event)
        if day is None or not strava.covers(day, week.today):
            continue
        is_session, category = _past_session_category(event, categories)
        if not is_session or strava.found(day, category):
            continue
        event_id = str(event.get("id") or "")
        week.delete(event)
        for sessions in state.values():
            for name in list(sessions):
                _clear_deleted_uid(sessions, name, event_id)


def sync(
    today: datetime.date | None = None,
    call: CalendarCall | None = None,
    *,
    state_file: Path | None = None,
    plan_file: Path | None = None,
    strava_file: Path | None = None,
    root: Path | None = None,
) -> int:
    """Synchronize current-week workouts bidirectionally with Google Calendar and return the change count.

    One listing per pass lets the sync see every copy of a session, not only the one it remembers: twins left by
    a failed move, a lost state or two concurrent passes are deleted, events of sessions that left the plan are
    deleted from today on, and past events it created or follows, matched by neither Strava nor the watch, are
    deleted once Strava has refreshed after their day.
    """
    active_today = today if today is not None else paris_today()
    active_call = call if call is not None else (lambda *a, **kw: call_google_calendar(*a, root=root, **kw))
    monday = monday_of(active_today)
    target_plan = plan_file if plan_file is not None else default_plan_file()
    plan = _read_json(target_plan, {})
    if plan.get("semaine") != week_key(monday):
        return 0  # the build has not written this week's plan yet
    base_root = root if root is not None else ROOT
    target_strava = strava_file if strava_file is not None else store_path(STRAVA_FILENAME, root=base_root)
    strava = _load_strava_coverage(target_strava)
    with state_lock(state_file):
        state = read_state(state_file=state_file)
        week = _WeekSync(monday, active_today, active_call, followed=_followed_ids(state))
        changes = _sync_state(week, plan, state, strava=strava, categories=session_categories(root=base_root))
        if changes:
            write_state(state, monday, state_file=state_file)
    return changes


def _sync_state(
    week: _WeekSync,
    plan: dict[str, Any],
    state: dict[str, dict[str, SessionState]],
    *,
    strava: _StravaCoverage | None,
    categories: dict[str, str],
) -> int:
    """One pass over the calendar, changing `state` in place; returns the change count."""
    week.load(lookback_weeks=WEEKS_KEPT if strava is not None else 0)
    changes = _sync_week(week, plan, state.setdefault(week.week, {}))
    if strava is not None:
        writes_before = week.writes
        proof = _with_recorded(strava, plan.get("enregistrees") or [])
        _delete_unmatched_past(week, proof, {**categories, **added_categories(state)}, state)
        changes += week.writes - writes_before
    return changes
