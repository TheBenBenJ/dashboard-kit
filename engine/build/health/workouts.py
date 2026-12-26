"""Latest activity blocks, soccer/ski calendar overrides, and weekly workout program."""

from __future__ import annotations

import datetime
import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from build.calendar import read_agenda
from build.context import CONFIG, DAY_DATA, INCIDENTS, date_fr
from build.formatters import (
    HH_MM_HOUR_SLICE,
    HH_MM_LENGTH,
    HH_MM_MINUTE_SLICE,
    ISO_TIME_HHMM,
    MINUTES_PER_HOUR,
    SECONDS_PER_MINUTE,
)
from build.health import recovery as health_recovery
from build.health.planned_sessions import added_definitions, plannable_sessions, without_added
from build.health.program_models import LatestRunBlock, PastWeekTotals, TodayProgramCard
from build.health.shared import (
    EFFORT_NAMES,
    LONG_WEEKDAYS,
    SHORT_WEEKDAYS,
    day_activity,
    dedupe_sessions,
    garmin_extra_days,
    plan_cards,
    session_detail,
    watch_recorded_days,
)
from build.health.shared import (
    calendar_only_sessions as calendar_only_sessions,
)
from build.health.strength import strength_name, strength_sessions
from build.health.workout_cards import (
    fixed_plan,
    run_plan_week,
    session_sheets,
    weekly_run_plan,
    with_run_plan,
)
from build.store_incidents import report_store_failure
from build.wire_fields import OMITTED
from collectors import weekly_workouts
from core import weekly_workouts as core_weekly_workouts
from core.owner import owner
from core.paths import store_path
from core.training_program import read_program

MAX_EXERCISE_NAMES_SHOWN = 4  # exercises named in a session summary
WEEK_LOOKBACK_COUNT = 4  # weeks of workouts looked back over
NO_TIME_SORT_KEY = -999  # sorts a workout without a time before every timed one

ACTIVITY_GENRES = {
    "Course": ("course", "Course à pied"),
    "Musculation": ("muscu", "Musculation"),
    "Marche": ("marche", "Marche"),
    "Football": ("foot", "Football"),
}

_DEFAULT_SPORT_CALENDARS = [owner().calendar]
_CALENDAR_SESSIONS = ("Soccer", "Ski")  # the owner's own calendar events, shown without waiting for the watch
_SOCCER_SESSION_DEF = {
    "nom": "Soccer",
    "cat": "cardio",
    "detail": "Noté dans ton agenda, à la place d'une course",
    "texte": "à la place d'une course",
    "exercices": [],
}
_SKI_SESSION_DEF = {
    "nom": "Ski",
    "cat": "cardio",
    "detail": "Noté dans ton agenda, à la place du plan",
    "texte": "journée de ski",
    "exercices": [],
}


@dataclass(slots=True)
class _WeekPlanState:
    """Mutable weekly workout plan state shared across calendar override and rendering helpers."""

    plan: dict[int, str]
    by_name: dict[str, dict[str, Any]]
    done_by_day: dict[int, list[dict[str, str]]]
    removed_runs: list[tuple[int, str]]
    removed_on: dict[int, dict[str, str]]
    ski_removed: list[str]
    monday: datetime.date
    today: datetime.date


def _hhmm_to_minutes(hhmm: str | None) -> int:
    return (
        int(hhmm[HH_MM_HOUR_SLICE]) * MINUTES_PER_HOUR + int(hhmm[HH_MM_MINUTE_SLICE])
        if hhmm and len(hhmm) >= HH_MM_LENGTH
        else NO_TIME_SORT_KEY
    )


def _norm_ascii(text: str | None, padded: bool = False) -> str:
    clean = re.sub(
        r"[^a-z0-9]+",
        " ",
        unicodedata.normalize("NFD", text or "").encode("ascii", "ignore").decode().lower(),
    ).strip()
    return f" {clean} " if padded else clean


def _sport_calendars() -> list[str]:
    return ((CONFIG.get("sport") or {}).get("agenda") or {}).get("calendriers") or _DEFAULT_SPORT_CALENDARS


def _read_calendar_days() -> list[dict[str, Any]]:
    try:
        return json.loads(store_path("agenda-calendrier.json").read_text(encoding="utf-8")).get("jours") or []
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "agenda-calendrier.json", "Programme sportif", error)
        return []


DAYS_PER_WEEK = 7
PROGRAM_NOTE_MAX_CHARS = 60
SIMILAR_RUN_RATIO_MIN = 0.8  # previous run counts as similar within this distance ratio band
SIMILAR_RUN_RATIO_MAX = 1.25
GARMIN_MATCH_TOLERANCE_MIN = 12
MIN_SUMMARY_RUN_KM = 2


def _when_text(day_iso: str, hhmm: str | None) -> str:
    """French 'when' label of a session, capitalised, with the time when it is a valid HH:MM."""
    day = datetime.date.fromisoformat(day_iso)
    when_arg: str | datetime.date = (
        f"{day.isoformat()}T{(hhmm or '').zfill(HH_MM_LENGTH)}" if re.match(r"^\d{1,2}:\d{2}$", hhmm or "") else day
    )
    text = date_fr(when_arg)
    return text[:1].upper() + text[1:]


def _match_garmin_activity(latest: dict[str, Any], *, running_only: bool) -> dict[str, Any] | None:
    """Garmin activity of the same day starting within 12 minutes of the Strava session."""
    gacts, _, _ = garmin_extra_days()
    return next(
        (
            a
            for a in gacts
            if a.get("date") == latest["date"]
            and (not running_only or a.get("type") == "running")
            and abs(_hhmm_to_minutes(a.get("debut", "")[ISO_TIME_HHMM]) - _hhmm_to_minutes(latest.get("heure") or ""))
            <= GARMIN_MATCH_TOLERANCE_MIN
        ),
        None,
    )


def _run_map_card(latest: dict[str, Any]) -> dict[str, Any] | None:
    """Static-map tiles of the run when the plan is complete."""
    tile_plan = plan_cards().get(str(latest.get("id")))
    if tile_plan and tile_plan.get("complet"):
        return {k: tile_plan[k] for k in ("z", "tuiles", "centre", "couches", "attribution") if k in tile_plan}
    return None


def _run_block_base(
    latest: dict[str, Any], matched: dict[str, Any] | None, pace: float, when_txt: str, location: str | None
) -> dict[str, Any]:
    """Core fields of the latest-run block (Strava data first, Garmin match as fallback)."""
    return LatestRunBlock(
        subtitle=when_txt + (f", {location}" if location else ""),
        place=location,
        name=latest.get("nom"),
        date=latest["date"],
        time=latest.get("heure"),
        distance_km=latest["distance_km"],
        duration_min=latest["duree_min"],
        pace_s=round(pace),
        avg_hr=latest.get("fc_moy") or (matched or {}).get("fc_moy"),
        max_hr=latest.get("fc_max") or (matched or {}).get("fc_max"),
        elevation_m=latest.get("denivele_m"),
        kcal=(matched or {}).get("kcal") or latest.get("energie_kcal"),
        trace=latest.get("trace"),
        splits=latest.get("splits") or [],
        efforts=[{"nom": EFFORT_NAMES.get(e["nom"], e["nom"]), "s": e["s"]} for e in latest.get("efforts") or []],
        url=latest.get("lien"),
        records=latest.get("records"),
        series=latest.get("serie") or [],
        note="Strava pour le tracé, la courbe et les meilleurs efforts"
        + (" ; Garmin Connect pour l'effet d'entraînement, les zones cardiaques et la cadence." if matched else "."),
    ).to_dict()


def run_summary_block(sessions: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Build 'Ta dernière sortie' block for the latest Strava run >= 2 km enriched with Garmin data."""
    runs = [
        x
        for x in sessions
        if x["type"] == "Course" and (x.get("distance_km") or 0) >= MIN_SUMMARY_RUN_KM and x.get("duree_min")
    ]
    if not runs:
        return None
    latest = runs[-1]
    matched = _match_garmin_activity(latest, running_only=True)
    pace = latest["duree_min"] * SECONDS_PER_MINUTE / latest["distance_km"]
    prev_similar = next(
        (
            x
            for x in reversed(runs[:-1])
            if SIMILAR_RUN_RATIO_MIN <= x["distance_km"] / latest["distance_km"] <= SIMILAR_RUN_RATIO_MAX
        ),
        None,
    )
    when_txt = _when_text(latest["date"], latest.get("heure"))
    location = latest.get("lieu") or (matched.get("lieu") if matched else None)
    block = _run_block_base(latest, matched, pace, when_txt, location)
    map_card = _run_map_card(latest)
    if map_card:
        block["carte"] = map_card
    if matched:
        block.update(
            {
                "te_aerobie": matched.get("te_aerobie"),
                "te_anaerobie": matched.get("te_anaerobie"),
                "te_libelle": matched.get("te_libelle"),
                "zones_fc_s": matched.get("zones_fc_s"),
                "cadence": matched.get("cadence"),
                "vo2max": matched.get("vo2max"),
                "pr": matched.get("pr"),
            }
        )
    if prev_similar:
        block["precedente"] = {
            "date": prev_similar["date"],
            "distance_km": prev_similar["distance_km"],
            "allure_s": round(prev_similar["duree_min"] * SECONDS_PER_MINUTE / prev_similar["distance_km"]),
            "fc_moy": prev_similar.get("fc_moy"),
        }
    return block


def _agenda_activity_type(item: dict[str, Any]) -> str:
    """Activity type guessed from a calendar-only session."""
    if item.get("cat") == "muscu":
        return "Musculation"
    title = item["titre"].lower()
    return "Football" if "soccer" in title or "foot" in title else "Activité"


def _activity_candidates(sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Recorded Strava and unmatched Garmin sessions, each tagged with its source."""
    candidates = [dict(x, source="strava") for x in sessions if x.get("date") and x.get("duree_min")]
    activities, _, _ = garmin_extra_days()
    _, unmatched = dedupe_sessions(candidates, activities)
    names = {"running": "Course", "strength_training": "Musculation", "walking": "Marche", "soccer": "Football"}
    for activity in unmatched:
        if activity.get("date") and activity.get("duree_min"):
            candidates.append(
                {
                    **activity,
                    "heure": (activity.get("debut") or "")[11:16],
                    "type": names.get(activity.get("type") or "", "Activité"),
                    "source": "garmin",
                }
            )
    return candidates


def _apply_strength_details(block: dict[str, Any], latest: dict[str, Any], name: str | None) -> str | None:
    """Merge the matching Strava strength session into `block`; return the display name."""
    strength_match = (
        next(
            (
                x
                for x in strength_sessions()
                if str(x["id"]) == str(latest.get("id"))
                or (
                    x["date"] == latest["date"]
                    and abs(_hhmm_to_minutes(x.get("heure")) - _hhmm_to_minutes(latest.get("heure")))
                    <= GARMIN_MATCH_TOLERANCE_MIN
                )
            ),
            None,
        )
        if latest["source"] == "strava"
        else None
    )
    if not strength_match:
        return strength_name(name)
    block.update(
        {
            "exos": strength_match["exos"],
            "series": strength_match["series"],
            "reps": strength_match["reps"],
            "tonnage": strength_match["tonnage"],
            "kcal": block["kcal"] or strength_match.get("kcal"),
            "fc_moy": block["fc_moy"] or strength_match.get("fc_moy"),
        }
    )
    if re.match(r"^(Morning|Afternoon|Evening|Lunch|Night|Entra[iî]nement aux poids)", name or "") or not name:
        return strength_match["nom"]
    return strength_name(name)


_NON_RUNNING_TITLE_WORDS = frozenset(
    {"soccer", "football", "foot", "basket", "handball", "tennis", "padel", "badminton"}
)


def _run_summary_title(run_summary: dict[str, Any]) -> str:
    """Use the activity's actual sport label when a team/court sport was logged as a run on Strava."""
    name = str(run_summary.get("nom") or "").strip()
    if name and any(word in name.lower().split() for word in _NON_RUNNING_TITLE_WORDS):
        return f"Ta dernière activité · {name}"
    return "Ta dernière activité · Course à pied"


def activity_summary_block(sessions: list[dict[str, Any]], run_summary: dict[str, Any] | None) -> dict[str, Any] | None:
    """Build 'Ta dernière activité' block for the most recent activity of any type (run, strength, etc.)."""
    candidates = _activity_candidates(sessions)
    if not candidates:
        return run_summary and dict(run_summary, titre=_run_summary_title(run_summary))
    latest = max(candidates, key=lambda x: (x["date"], x.get("heure") or ""))
    if (
        run_summary
        and latest["source"] == "strava"
        and latest["type"] == "Course"
        and latest["date"] == run_summary["date"]
        and latest.get("heure") == run_summary.get("heure")
    ):
        return dict(run_summary, titre=_run_summary_title(run_summary))

    kind, label = ACTIVITY_GENRES.get(latest["type"], ("autre", latest.get("type") or "Activité"))
    when_txt = _when_text(latest["date"], latest.get("heure"))
    matched = _match_garmin_activity(latest, running_only=False) if latest["source"] == "strava" else latest
    name = latest.get("nom") or label
    block: dict[str, Any] = {
        "type": "activite",
        "genre": kind,
        "date": latest["date"],
        "heure": latest.get("heure") or None,
        "duree_min": latest.get("duree_min"),
        "agenda": False,
        "fc_moy": latest.get("fc_moy") or (matched or {}).get("fc_moy"),
        "fc_max": latest.get("fc_max") or (matched or {}).get("fc_max"),
        "kcal": (matched or {}).get("kcal") or latest.get("energie_kcal"),
        "distance_km": latest.get("distance_km"),
        "denivele_m": latest.get("denivele_m"),
        "trace": latest.get("trace"),
        "lien": latest.get("lien"),
        "zones_fc_s": (matched or {}).get("zones_fc_s"),
        "te_libelle": (matched or {}).get("te_libelle"),
        "exos": [],
    }
    if kind == "muscu":
        name = _apply_strength_details(block, latest, name)
        block["nom"] = name
        block["titre"] = "Ta dernière activité · Musculation" + (f" {name}" if name and name != "Musculation" else "")
    else:
        block["nom"] = name
        block["titre"] = f"Ta dernière activité · {label}" + (
            f" {name}" if kind == "autre" and name and name != label else ""
        )
    block["sous_titre"] = when_txt
    block["note"] = (
        ("Strava" + (" ; Garmin Connect pour les zones cardiaques." if matched else "."))
        if latest["source"] == "strava"
        else "Garmin Connect."
    )
    return block


def _calendar_days_of(monday: datetime.date) -> list[dict[str, Any]]:
    """The calendar's days, without the copies of the sessions added to the week of `monday`."""
    return without_added(_read_calendar_days(), weekly_workouts.read_state(), monday)


def soccer_week(monday: datetime.date) -> list[int]:
    """Return weekday indices (0..6) in the week of `monday` with a personal soccer event in calendar."""
    cfg = CONFIG.get("sport") or {}
    keywords = cfg.get("soccer") or ["soccer", "foot", "football", "futsal", "five"]
    cals = _sport_calendars()
    days = _calendar_days_of(monday) or (read_agenda() or {}).get("jours") or []
    out: set[int] = set()
    for day_block in days:
        d = datetime.date.fromisoformat(day_block["date"])
        if monday <= d < monday + datetime.timedelta(days=DAYS_PER_WEEK) and any(
            e.get("calendrier") in cals and any(f" {m} " in _norm_ascii(e.get("titre"), padded=True) for m in keywords)
            for e in day_block["evenements"]
        ):
            out.add(d.weekday())
    return sorted(out)


def noted_week_sessions(monday: datetime.date, names: Any) -> list[tuple[int, str]]:
    """Return [(weekday, session_name)] for program workouts explicitly scheduled in the sports calendar."""
    cals = _sport_calendars()
    days = _calendar_days_of(monday)
    by_norm = {_norm_ascii(n): n for n in names}
    out: list[tuple[int, str]] = []
    for day_block in days:
        d = datetime.date.fromisoformat(day_block["date"])
        if monday <= d < monday + datetime.timedelta(days=DAYS_PER_WEEK):
            out += [
                (d.weekday(), by_norm[_norm_ascii(e.get("titre"))])
                for e in day_block.get("evenements") or []
                if e.get("calendrier") in cals and _norm_ascii(e.get("titre")) in by_norm
            ]
    return out


def load_ski_days() -> list[datetime.date]:
    """Return sorted dates where the sports calendar has a 'Ski' day."""
    cals = _sport_calendars()
    days = _read_calendar_days()
    return sorted(
        {
            datetime.date.fromisoformat(day_block["date"])
            for day_block in days
            if any(
                e.get("calendrier") in cals and " ski " in _norm_ascii(e.get("titre"), padded=True)
                for e in day_block.get("evenements") or []
            )
        }
    )


def _done_sessions_by_weekday(
    sessions: list[dict[str, Any]],
    monday: datetime.date,
    category_of: Callable[[str], str],
) -> dict[int, list[dict[str, str]]]:
    """Group completed strength/cardio sessions in the current week by weekday index."""
    done_by_day: dict[int, list[dict[str, str]]] = {}
    week_end = monday + datetime.timedelta(days=DAYS_PER_WEEK)
    for session in sessions:
        d = datetime.date.fromisoformat(session["date"])
        cat = category_of(session["type"])
        if monday <= d < week_end and cat in ("muscu", "cardio"):
            label = (
                session["nom"]
                if session["type"] == "Musculation" and session["nom"]
                else session["type"] + (f" {session['distance_km']:.0f} km" if session.get("distance_km") else "")
            )
            done_by_day.setdefault(d.weekday(), []).append({"cat": cat, "libelle": label})
    return done_by_day


def _done_elsewhere(state: _WeekPlanState, recorded: dict[int, str]) -> dict[str, datetime.date]:
    """Program sessions Strava saw done on another day this week, for the Google Calendar sync."""
    return core_weekly_workouts.sessions_done_elsewhere(
        state.plan,
        categories={name: session["cat"] for name, session in state.by_name.items()},
        done_by_day={day: {done["cat"] for done in items} for day, items in state.done_by_day.items()},
        tracked=set(recorded.values()),
        monday=state.monday,
    )


def _apply_soccer_overrides(state: _WeekPlanState) -> None:
    """Replace nearest uncompleted cardio day with personal soccer events from calendar."""
    for soccer_day in soccer_week(state.monday):
        free_cardio = [
            j
            for j in state.plan
            if state.by_name.get(state.plan[j], {}).get("cat") == "cardio"
            and not any(f["cat"] == "cardio" for f in state.done_by_day.get(j, []))
        ]
        if free_cardio:
            picked = min(free_cardio, key=lambda j: (abs(j - soccer_day), j < soccer_day))
            removed_name = state.plan.pop(picked)
            state.removed_runs.append((soccer_day, removed_name))
            state.removed_on[picked] = {"nom": removed_name, "soccer": LONG_WEEKDAYS[soccer_day]}
        if soccer_day not in state.plan:
            state.plan[soccer_day] = "Soccer"
    if any(v == "Soccer" for v in state.plan.values()):
        state.by_name["Soccer"] = dict(_SOCCER_SESSION_DEF)


def _sessions_out_of_week(state: _WeekPlanState) -> set[str]:
    """Sessions removed by hand, or replaced by soccer or ski: a calendar copy must not bring them back.

    The calendar grid keeps its past days frozen, so the copy the Dashboard wrote outlives its deletion in Google.
    """
    saved = weekly_workouts.read_state().get(core_weekly_workouts.week_key(state.monday)) or {}
    removed = {name for name, session in saved.items() if session.get("retiree")}
    return removed | {name for _, name in state.removed_runs} | set(state.ski_removed)


def _apply_ski_and_noted_overrides(state: _WeekPlanState) -> None:
    """Apply ski & travel-day overrides, then explicit calendar-noted workouts."""
    ski_days = load_ski_days()
    travel_days = {
        d - datetime.timedelta(days=1) for d in ski_days if d - datetime.timedelta(days=1) not in ski_days
    } | {d + datetime.timedelta(days=1) for d in ski_days if d + datetime.timedelta(days=1) not in ski_days}
    for i in range(DAYS_PER_WEEK):
        d = state.monday + datetime.timedelta(days=i)
        if d in ski_days:
            if state.plan.get(i) and state.plan[i] != "Ski":
                state.ski_removed.append(state.plan[i])
            state.plan[i] = "Ski"
        elif d in travel_days and state.plan.get(i):
            state.ski_removed.append(state.plan.pop(i))

    out_of_week = _sessions_out_of_week(state)
    for i, name in noted_week_sessions(state.monday, state.by_name):
        if name in out_of_week:
            continue
        prev_day = next((j for j, n in state.plan.items() if n == name), None)
        already_done = prev_day is not None and any(
            f["cat"] == state.by_name[name]["cat"] for f in state.done_by_day.get(prev_day, [])
        )
        if i in state.plan or already_done:
            continue
        if prev_day is not None and prev_day < i:
            state.plan.pop(prev_day)
        state.plan[i] = name
    if any(v == "Ski" for v in state.plan.values()):
        state.by_name["Ski"] = dict(_SKI_SESSION_DEF)


def _drop_unrecorded_past(state: _WeekPlanState, recorded: set[tuple[str, str]]) -> None:
    """Take out of the week the past program sessions without a Strava or watch activity of their category.

    Soccer and ski stay: they are the owner's own calendar events, not sessions the Dashboard planned.
    """
    for weekday, name in list(state.plan.items()):
        day = state.monday + datetime.timedelta(days=weekday)
        if day >= state.today or name in _CALENDAR_SESSIONS:
            continue
        category = state.by_name[name]["cat"]
        done = state.done_by_day.setdefault(weekday, [])
        if any(session["cat"] == category for session in done):
            continue
        if (day.isoformat(), category) in recorded:  # on the watch only: done, though Strava does not know it
            done.append({"cat": category, "libelle": name})
        else:
            state.plan.pop(weekday)


def _week_day_item(state: _WeekPlanState, i: int) -> dict[str, Any]:
    """Entry of weekday `i` of the program: planned session, done sessions, today/past flags."""
    d = state.monday + datetime.timedelta(days=i)
    name = state.plan.get(i)
    cat = state.by_name[name]["cat"] if name else None
    done = state.done_by_day.get(i, [])
    day_item: dict[str, Any] = {
        "date": d.isoformat(),
        "jour": SHORT_WEEKDAYS[i],
        "num": d.day,
        "seance": name,
        "cat": cat or (done[0]["cat"] if done else None),
        "fait": any(f["cat"] == cat for f in done) if cat else bool(done),
        "faits": [f["libelle"] for f in done],
        "auj": d == state.today,
        "passe": d < state.today,
    }
    if name and state.by_name[name].get("teinte"):
        day_item["teinte"] = state.by_name[name]["teinte"]
    if name in _CALENDAR_SESSIONS:
        day_item.update(agenda=True, fait=day_item["fait"] or d < state.today)
    if i in state.removed_on:
        day_item["retiree"] = state.removed_on[i]
    return day_item


def _build_week_days(
    state: _WeekPlanState,
    sessions: list[dict[str, Any]],
    category_of: Callable[[str], str],
) -> list[dict[str, Any]]:
    """Build the 7 day entries for the weekly program with adaptation and detail annotations."""
    week_days = [_week_day_item(state, i) for i in range(DAYS_PER_WEEK)]

    today_run = next(
        (
            j
            for j in week_days
            if j["auj"]
            and not j["fait"]
            and j["seance"]
            and j["seance"] not in _CALENDAR_SESSIONS
            and state.by_name[j["seance"]]["cat"] == "cardio"
        ),
        None,
    )
    adapted = (
        health_recovery.day_adaptation((health_recovery.RECOVERY_DAY or {}).get("conclusion"), today_run["seance"])
        if today_run
        else None
    )
    if adapted and today_run is not None:
        today_run["adapte"] = adapted

    for day_item in week_days:
        done_that_day = [
            x for x in sessions if x["date"] == day_item["date"] and category_of(x["type"]) in ("muscu", "cardio")
        ]
        day_item["details"] = [session_detail(x) for x in done_that_day]
        day_item["activites"] = [day_activity(x).to_dict() for x in done_that_day]
    return week_days


def _summarize_exercises(session_def: dict[str, Any]) -> str:
    """Return a concise one-line summary of a session's exercises or cardio focus."""
    if session_def["cat"] == "cardio":
        return session_def.get("texte") or " : ".join(
            filter(None, [session_def.get("detail", ""), ", ".join(e["nom"] for e in session_def["exercices"][:2])])
        )
    return ", ".join(e["nom"] for e in session_def["exercices"][:MAX_EXERCISE_NAMES_SHOWN])


def _build_today_card(
    week_days: list[dict[str, Any]],
    by_name: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build the 'aujourdhui' status card for the weekly workout program."""
    today_item = next(j for j in week_days if j["auj"])
    next_item = next((j for j in week_days if not j["passe"] and not j["auj"] and j["seance"] and not j["fait"]), None)
    next_label = f"Prochaine : {next_item['seance']} {LONG_WEEKDAYS[week_days.index(next_item)]}" if next_item else None

    if today_item["seance"] and today_item["fait"]:
        return TodayProgramCard(
            label=today_item["seance"],
            category=today_item["cat"],
            state="fait",
            text="Faite, vue sur Strava. " + (f"{next_label}." if next_label else "Semaine terminée."),
        ).to_dict()
    if today_item["seance"]:
        return TodayProgramCard(
            label=today_item["seance"],
            category=today_item["cat"],
            state="a_faire",
            text=_summarize_exercises(by_name[today_item["seance"]]) + ".",
            adapted=today_item["adapte"] if today_item.get("adapte") else OMITTED,
        ).to_dict()
    if next_item is not None and next_label is not None:
        text = f"{next_label}, {_summarize_exercises(by_name[next_item['seance']])}."
    else:
        text = "Semaine terminée."
    return TodayProgramCard(label="Repos", category=None, state="repos", text=text).to_dict()


def _build_past_weeks(
    sessions: list[dict[str, Any]],
    monday: datetime.date,
    category_of: Callable[[str], str],
) -> list[dict[str, Any]]:
    """Summarize strength/cardio counts, running distance, and duration for the past 4 weeks."""
    past_weeks: list[dict[str, Any]] = []
    for k in range(WEEK_LOOKBACK_COUNT - 1, -1, -1):
        wk_mon = monday - datetime.timedelta(weeks=k)
        wk_end = (wk_mon + datetime.timedelta(days=DAYS_PER_WEEK)).isoformat()
        batch = [
            x
            for x in sessions
            if wk_mon.isoformat() <= x["date"] < wk_end and category_of(x["type"]) in ("muscu", "cardio")
        ]
        past_weeks.append(
            PastWeekTotals(
                monday=wk_mon.isoformat(),
                strength=sum(1 for x in batch if category_of(x["type"]) == "muscu"),
                cardio=sum(1 for x in batch if category_of(x["type"]) == "cardio"),
                km=round(sum(x.get("distance_km") or 0 for x in batch if x["type"] == "Course"), 1),
                minutes=round(sum(x.get("duree_min") or 0 for x in batch)),
            ).to_dict()
        )
    return past_weeks


def _build_program_note(
    prog: dict[str, Any],
    state: _WeekPlanState,
    is_fixed: bool,
) -> str:
    """Build the explanatory footer note for the weekly program block."""
    plan_wk, plan_since = run_plan_week(prog, state.today), (prog.get("plan_course") or {}).get("depuis", "")
    if plan_wk is not None:
        total_wks = len(prog["plan_course"]["semaines"])
        plan_note = f"Plan 10 km, semaine {plan_wk + 1} sur {total_wks}, à la place des courses du plan fixe. "
    elif plan_since > state.today.isoformat():
        plan_note = f"Plan 10 km à partir du {date_fr(datetime.date.fromisoformat(plan_since))}. "
    else:
        plan_note = ""

    mode_note = (
        "Plan fixe, jour par jour : à régler depuis le menu ⋯ de la rubrique (une séance ou repos par jour). "
        if is_fixed
        else (
            f"Séances reprises de ton agenda ({prog['source']}), rotation automatique d'une semaine à l'autre, "
            "jours modifiables dans programme-sport.json. "
        )
    )
    soccer_notes = "".join(
        f" Soccer {LONG_WEEKDAYS[s]} : {run_name} retirée cette semaine." for s, run_name in state.removed_runs
    )
    ski_plural = "s" if len(set(state.ski_removed)) > 1 else ""
    ski_note = (
        f" Séjour au ski : {', '.join(dict.fromkeys(state.ski_removed))} "
        f"retirée{ski_plural} cette semaine (ski et voyage)."
        if state.ski_removed
        else ""
    )
    return (
        plan_note
        + mode_note
        + "Une séance est cochée quand Strava en montre une du même type le même jour."
        + soccer_notes
        + ski_note
    )


def _build_program_kpi(today_card: dict[str, Any]) -> dict[str, Any]:
    """Build the 'Séance du jour' KPI item from today's program card."""
    text = today_card["texte"]
    kpi: dict[str, Any] = {
        "libelle": "Séance du jour",
        "valeur": today_card["libelle"],
        "note": text if len(text) <= PROGRAM_NOTE_MAX_CHARS else text[:PROGRAM_NOTE_MAX_CHARS].rsplit(" ", 1)[0] + "…",
    }
    if today_card.get("adapte"):
        ad = today_card["adapte"]
        kpi.update(valeur=ad["valeur"], note=ad["sous"] + " · " + ad["raison"])
    return kpi


def _cardio_word(plan: dict[int, str]) -> str:
    """'cardio' when the week has soccer or ski, else 'course'."""
    return "cardio" if {"Soccer", "Ski"} & set(plan.values()) else "course"


def _schedule_summary(plan: dict[int, str], is_fixed: bool, strength_week: list[str], run_week: list[str]) -> str:
    """One-line description of the week: fixed days, or the strength rotation plus the run."""
    if is_fixed:
        return " · ".join(f"{LONG_WEEKDAYS[j].capitalize()} {plan[j].replace('Séance ', '')}" for j in sorted(plan))
    return f"Rotation {' · '.join(strength_week)}" + (f", {run_week[0]}" if run_week else "")


def sport_program(
    sessions: list[dict[str, Any]],
    category_of: Callable[[str], str],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Build the weekly workout program block and 'Séance du jour' KPI from the programme (`read_program`)."""
    followed = read_program()
    if followed is None:
        return None, None
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    prog = with_run_plan(followed, today)
    monday = today - datetime.timedelta(days=today.weekday())
    choices = plannable_sessions(prog["seances"], sessions, strength_sessions())
    week_state = weekly_workouts.read_state().get(core_weekly_workouts.week_key(monday)) or {}
    planned = weekly_run_plan(prog, today)
    prog["seances"] = prog["seances"] + added_definitions(prog["seances"], week_state)
    by_name = {x["nom"]: x for x in prog["seances"]}
    plan = weekly_workouts.apply_moves(planned, monday)
    is_fixed = bool(fixed_plan(prog)) and today.isoformat() >= (prog.get("plan_depuis") or "2000-01-01")
    strength_week = [plan[j] for j in sorted(plan) if by_name[plan[j]]["cat"] == "muscu"]
    run_week = [plan[j] for j in sorted(plan) if by_name[plan[j]]["cat"] == "cardio"]
    initial_plan = dict(plan)

    state = _WeekPlanState(
        plan=plan,
        by_name=by_name,
        done_by_day=_done_sessions_by_weekday(sessions, monday, category_of),
        removed_runs=[],
        removed_on={},
        ski_removed=[],
        monday=monday,
        today=today,
    )
    _apply_soccer_overrides(state)
    _apply_ski_and_noted_overrides(state)
    recorded = {(day, category) for day, category in watch_recorded_days() if day}
    weekly_workouts.record_plan(
        monday,
        initial_plan,
        done_elsewhere=_done_elsewhere(state, initial_plan),
        replaced={name for _, name in state.removed_runs},
        recorded=recorded,
        choices={choice.name: choice.category for choice in choices},
    )
    _drop_unrecorded_past(state, recorded)

    week_days = _build_week_days(state, sessions, category_of)
    scheduled = [j for j in week_days if j["seance"]]
    done_count = sum(1 for j in scheduled if j["fait"])

    session_cards, recent_runs = session_sheets(prog, sessions, category_of, today)
    if is_fixed:
        order = [plan[j] for j in sorted(plan)]
        session_cards = sorted([s for s in session_cards if s["nom"] in order], key=lambda s: order.index(s["nom"]))

    today_card = _build_today_card(week_days, by_name)
    n_cardio = len([j for j in scheduled if j["cat"] == "cardio"])
    schedule_summary = _schedule_summary(plan, is_fixed, strength_week, run_week)
    block = {
        "type": "programme",
        "titre": "Ton programme de la semaine",
        "sous_titre": (
            f"{len(scheduled) - n_cardio} musculation + {n_cardio} {_cardio_word(plan)} prévues, "
            f"{done_count} {'faites' if done_count > 1 else 'faite'}. {schedule_summary}."
        ),
        "aujourdhui": today_card,
        "semaine": week_days,
        "seances": session_cards,
        "choix": [choice.to_dict() for choice in choices],
        "sorties": recent_runs,
        "semaines_passees": _build_past_weeks(sessions, monday, category_of),
        "note": _build_program_note(prog, state, is_fixed),
    }
    return block, _build_program_kpi(today_card)
