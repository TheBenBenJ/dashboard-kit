"""Shared constants, formatters, and Garmin/Strava session deduplication helpers."""

from __future__ import annotations

import json
import re
from typing import Any

from build.context import DAY_DATA, INCIDENTS
from build.formatters import (
    HH_MM_HOUR_SLICE,
    HH_MM_MINUTE_SLICE,
    ISO_TIME_HHMM,
    MINUTES_PER_HOUR,
    SECONDS_PER_HOUR,
    SECONDS_PER_MINUTE,
)
from build.store_incidents import report_store_failure
from core.health_models import DayActivity
from core.paths import store_path
from core.weekly_workouts import (
    added_categories,
    normalize_title,
    program_start,
    read_state,
    session_categories,
)

STRAVA_GARMIN_START_TOLERANCE_MIN = 20  # a Garmin activity matches a Strava session within this start gap
GARMIN_DUPLICATE_START_MIN = 5  # same-sport Garmin activities this close are one session
UNKNOWN_START_DISTANCE_MIN = 999  # rank of a match made on category only, without start times
SHORT_WEEKDAYS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
LONG_WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
EFFORT_NAMES = {"1K": "1 km", "5K": "5 km", "10K": "10 km", "1 mile": "1 mile", "Half-Marathon": "Semi"}

GARMIN_TYPE = {
    "Course": "running",
    "Marche": "walking",
    "Randonnée": "hiking",
    "Musculation": "strength_training",
    "Renforcement": "strength_training",
    "Vélo": "cycling",
    "Cardio": "indoor_cardio",
    "Natation": "lap_swimming",
}

SESSION_NAMES = {
    "Course": ("course", "courses"),
    "Marche": ("marche", "marches"),
    "Randonnée": ("randonnée", "randonnées"),
    "Musculation": ("séance de muscu", "séances de muscu"),
    "Renforcement": ("séance de renfo", "séances de renfo"),
    "Vélo": ("sortie à vélo", "sorties à vélo"),
    "Foot": ("foot", "foots"),
}


def format_short_duration(sec: float | None) -> str:
    """Format duration in seconds: 1429 -> '23:49', 3880 -> '1 h 04:40'."""
    sec = int(round(sec or 0))
    hours, rem = divmod(sec, SECONDS_PER_HOUR)
    minutes, seconds = divmod(rem, SECONDS_PER_MINUTE)
    return f"{hours} h {minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def format_pace(sec_per_km: float) -> str:
    """Format pace in seconds/km as 'M:SS/km'."""
    minutes, seconds = divmod(int(round(sec_per_km)), SECONDS_PER_MINUTE)
    return f"{minutes}:{seconds:02d}/km"


def session_detail(session: dict[str, Any]) -> str:
    """Return compact French summary for a completed workout session."""
    if session.get("distance_km") and session.get("duree_min"):
        dist = f"{session['distance_km']:.1f}".replace(".", ",")
        return dist + " km · " + format_pace(session["duree_min"] * SECONDS_PER_MINUTE / session["distance_km"])
    return f"{round(session['duree_min'])} min" if session.get("duree_min") else session["type"]


def _whole(value: Any) -> int | None:
    """A figure rounded to a whole number, or None when the activity did not record it."""
    return round(value) if value else None


def day_activity(session: dict[str, Any]) -> DayActivity:
    """Figures of one completed session for the programme's day recap: why a past day opens on what was done."""
    minutes = session.get("duree_min")
    distance = session.get("distance_km")
    pace = round(minutes * SECONDS_PER_MINUTE / distance) if minutes and distance else None
    return DayActivity(
        name=session.get("nom") or session["type"],
        kind=session["type"],
        minutes=round(minutes, 1) if minutes else None,
        distance_km=round(distance, 2) if distance else None,
        pace_s=pace,
        average_hr=_whole(session.get("fc_moy")),
        max_hr=_whole(session.get("fc_max")),
        elevation_m=_whole(session.get("denivele_m")),
    )


def parse_pace_bounds(text: str | None) -> list[int] | None:
    """Parse pace range string like '6:00 à 6:15 min/km' into [360, 375]."""
    matches = re.findall(r"(\d+):(\d{2})", text or "")
    if not matches:
        return None
    values = [int(a) * SECONDS_PER_MINUTE + int(b) for a, b in matches[:2]]
    return [values[0], values[-1]]


def plan_cards() -> dict[str, Any]:
    """Return cached map tile plans (collecte-cartes.py) indexed by Strava run ID."""
    try:
        return json.loads(store_path("cartes.json").read_text(encoding="utf-8")).get("sorties") or {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "cartes.json", "Cartes des sorties", error)
        return {}


def garmin_fitness_days() -> dict[str, Any]:
    """Return Garmin fitness profile dictionary from garmin.json."""
    try:
        return json.loads(store_path("garmin.json").read_text(encoding="utf-8")).get("forme") or {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "garmin.json", "Forme physique Garmin", error)
        return {}


def garmin_extra_days() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Return Garmin Connect (activities, personal records, fitness profile) from garmin.json."""
    path = store_path("garmin.json")
    if not path.exists():
        return [], [], {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("activites") or [], data.get("records") or [], data.get("forme") or {}


# A session is counted only once across Strava, Garmin watch, and Google Calendar.
# Preference order: Strava (name, route), then Garmin watch, then Calendar (estimated).
def start_minute(session: dict[str, Any]) -> int | None:
    """Return start time in minutes since midnight from Strava 'heure' or Garmin 'debut'."""
    hhmm = session.get("heure") or (session.get("debut") or "")[ISO_TIME_HHMM]
    try:
        return int(hhmm[HH_MM_HOUR_SLICE]) * MINUTES_PER_HOUR + int(hhmm[HH_MM_MINUTE_SLICE])
    except (TypeError, ValueError):
        return None


def broad_category(activity_type: str | None) -> str:
    """Map an activity type to a broad category: 'muscu', 'cardio', or 'autre'."""
    low = (activity_type or "").lower()
    if low in ("musculation", "renforcement", "strength_training"):
        return "muscu"
    if low in ("yoga", "pilates", "breathwork", "meditation"):
        return "autre"
    return "cardio"


def unique_garmin_activities(acts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate Garmin watch activities (same sport, same day, start within 5 min)."""
    out: list[dict[str, Any]] = []
    for act in sorted(acts, key=lambda a: (a.get("date") or "", a.get("debut") or "")):
        start_m = start_minute(act)
        if start_m is not None and any(
            prev.get("date") == act.get("date")
            and prev.get("type") == act.get("type")
            and (prev_m := start_minute(prev)) is not None
            and abs(prev_m - start_m) <= GARMIN_DUPLICATE_START_MIN
            for prev in out
        ):
            continue
        out.append(act)
    return out


def dedupe_sessions(
    strava: list[dict[str, Any]], acts: list[dict[str, Any]]
) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]]]:
    """Match Strava sessions against Garmin watch activities (same day, start within 20 min).

    Returns ({id(strava_session): garmin_activity}, [unmatched_garmin_activities]) after
    deduplicating Garmin activities.
    """
    by_date: dict[Any, list[dict[str, Any]]] = {}
    for act in unique_garmin_activities(acts):
        by_date.setdefault(act.get("date"), []).append(act)
    pairs: dict[int, dict[str, Any]] = {}
    matched_ids: set[int] = set()
    for session in strava:
        start_s = start_minute(session)
        candidates = []
        for act in by_date.get(session.get("date"), []):
            start_g = start_minute(act)
            if id(act) in matched_ids:
                continue
            if start_s is not None and start_g is not None:
                if abs(start_g - start_s) <= STRAVA_GARMIN_START_TOLERANCE_MIN:
                    candidates.append((abs(start_g - start_s), act))
            elif broad_category(act.get("type")) == broad_category(session.get("type")):
                candidates.append((UNKNOWN_START_DISTANCE_MIN, act))
        if candidates:
            best = min(candidates, key=lambda c: c[0])[1]
            matched_ids.add(id(best))
            pairs[id(session)] = best
    unmatched = [act for day_acts in by_date.values() for act in day_acts if id(act) not in matched_ids]
    return pairs, unmatched


def merge_session_pieces(sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge imported sessions without start time on the same day and sport into a single entry."""
    out, seen = [], {}
    for session in sessions:
        key = (session["date"], session["type"])
        if session.get("heure") or key not in seen:
            out.append(dict(session))
            if not session.get("heure"):
                seen[key] = out[-1]
            continue
        merged = seen[key]
        for field in ("distance_km", "duree_min"):
            merged[field] = round((merged.get(field) or 0) + (session.get(field) or 0), 2) or None
        merged["morceaux"] = merged.get("morceaux", 1) + 1
    return out


def load_strava_sessions() -> list[dict[str, Any]]:
    """Return Strava sessions from seances-strava.json, or [] if unavailable."""
    try:
        return json.loads(store_path("seances-strava.json").read_text(encoding="utf-8")).get("seances") or []
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "seances-strava.json", "Séances Strava", error)
        return []


def is_partial_watch(day_entry: dict[str, Any], typical_resting: float | None) -> bool:
    """Return True if the watch only tracked part of the day (resting energy below half normal)."""
    resting = day_entry.get("energie_repos_kcal")
    return bool(
        day_entry.get("energie_kcal") is not None
        and resting is not None
        and typical_resting
        and resting < typical_resting / 2
    )


def _recorded_categories(
    health_sessions: list[dict[str, Any]], strength: list[dict[str, Any]]
) -> set[tuple[str | None, str]]:
    """(date, broad category) of every workout a device recorded: Health, Strava, Garmin and strength logs."""
    recorded = {
        (x.get("date"), broad_category(x.get("type")))
        for x in list(health_sessions) + load_strava_sessions() + garmin_extra_days()[0]
    }
    return recorded | {(s["date"], "muscu") for s in strength}


def watch_recorded_days() -> set[tuple[str | None, str]]:
    """(date, broad category) of the workouts the watch recorded, the proof that a planned session took place.

    A calendar event alone is no proof: the Dashboard writes every planned session into Google Calendar itself.
    """
    from build.health.strength import strength_sessions

    try:
        health = json.loads(store_path("sante.json").read_text(encoding="utf-8")).get("seances") or []
    except FileNotFoundError:
        health = []
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "sante.json", "Séances de la montre", error)
        health = []
    return _recorded_categories(health, strength_sessions())


def _is_unrecorded_program_copy(item: dict[str, Any], names: set[str], since: str) -> bool:
    """Whether a calendar workout is only the program's own copy: one of its sessions, since the program started."""
    return item["date"] >= since and normalize_title(item.get("titre")) in names


def calendar_only_sessions(strava: list[dict[str, Any]] | None = None) -> dict[str, list[dict[str, Any]]]:
    """Return past/today calendar workouts with no recorded Strava or Garmin session of the same category.

    The sessions of the current program are left out: the Dashboard wrote them in the calendar, which proves nothing.
    What was noted by hand before the program started stays.
    """
    from build.health.strength import strength_sessions

    try:
        agenda_sessions = json.loads(store_path("seances-agenda.json").read_text(encoding="utf-8")).get("seances") or []
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "seances-agenda.json", "Séances de l'agenda", error)
        return {}
    if strava is None:
        try:
            strava = json.loads(store_path("sante.json").read_text(encoding="utf-8")).get("seances") or []
        except FileNotFoundError:
            strava = []
        except (OSError, ValueError) as error:
            report_store_failure(INCIDENTS, "forme", "sante.json", "Séances de l'agenda", error)
            strava = []
    recorded = _recorded_categories(strava, strength_sessions())
    names, since = {*session_categories(), *added_categories(read_state())}, program_start()
    out: dict[str, list[dict[str, Any]]] = {}
    for item in agenda_sessions:
        if _is_unrecorded_program_copy(item, names, since):
            continue
        if item["date"] <= DAY_DATA["date"] and (item["date"], item["cat"]) not in recorded:
            out.setdefault(item["date"], []).append(item)
    return out
