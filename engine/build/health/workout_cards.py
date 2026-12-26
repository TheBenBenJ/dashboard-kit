"""10 km running plan, fixed weekly schedule, workout timelines, and exercise cards."""

from __future__ import annotations

import datetime
import json
import logging
from collections.abc import Callable
from typing import Any

from build.context import CONFIG
from build.formatters import DAYS_PER_WEEK, SECONDS_PER_MINUTE
from build.health.program_models import SessionSummary, SessionTimeline, StrengthMeta, TimelineSegment
from build.health.shared import dedupe_sessions, garmin_extra_days, garmin_fitness_days, parse_pace_bounds
from core.dates_fr import duration_fr
from core.paths import store_path

PLAN_SESSIONS_PER_WEEK_HIGH = 3  # a plan week with three sessions keeps the middle one optional
# With two runs a week, odd plan weeks take the fourth session of the plan week instead of the second one.
ODD_WEEK_SECOND_SESSION_INDEX = 3

logger = logging.getLogger(__name__)

WEEKDAY_KEYS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]

DEFAULT_PLAN_SINCE = "2000-01-01"
DEFAULT_EASY_PACE_SEC = 390
DEFAULT_BLOCK_PACE_SEC = 330
EASY_HR_MARGIN_BPM = 5
DEFAULT_BLOCK_HR_RANGE = (160, 170)
BLOCK_HR_CEILING_OFFSETS = (20, 30)
RUN_TYPE = "Course"
MIN_RUN_DISTANCE_KM = 2
RECENT_HISTORY_LIMIT = 10
PACE_ZONE_TOLERANCE_SEC = 15
POST_BLOCK_CARRYOVER_MIN = 1
SEGMENT_FIXED_LABELS = {"echauffement": "Échauffement", "calme": "Retour au calme"}


def fixed_plan(prog: dict[str, Any]) -> dict[int, str]:
    """Return fixed day-by-day workout schedule {0..6: session_name} from config or programme-sport.json."""
    valid_names = {session["nom"] for session in prog["seances"]}
    cfg = (CONFIG.get("sport") or {}).get("plan") or {}
    plan = {idx: cfg[key] for idx, key in enumerate(WEEKDAY_KEYS) if cfg.get(key) in valid_names}
    if not plan:
        plan = {int(key): val for key, val in (prog.get("plan") or {}).items() if key.isdigit() and val in valid_names}
    return plan


def run_plan_week(prog: dict[str, Any], day_date: datetime.date) -> int | None:
    """Return 0-based week index of `day_date` inside the 10 km running plan, or None outside."""
    plan_cfg = prog.get("plan_course") or {}
    if not plan_cfg.get("semaines") or not plan_cfg.get("depuis"):
        return None
    week_idx = (day_date - datetime.date.fromisoformat(plan_cfg["depuis"])).days // DAYS_PER_WEEK
    return week_idx if 0 <= week_idx < len(plan_cfg["semaines"]) else None


def run_plan_sessions(prog: dict[str, Any], day_date: datetime.date) -> list[dict[str, Any]]:
    """Return 10 km plan running sessions selected for the week of `day_date`."""
    week_idx = run_plan_week(prog, day_date)
    if week_idx is None:
        return []
    week = prog["plan_course"]["semaines"][week_idx]
    per_week = prog["plan_course"].get("par_semaine", 2)
    if per_week <= 2:
        chosen = [week[0], week[1] if week_idx % 2 == 0 else week[ODD_WEEK_SECOND_SESSION_INDEX]]
    elif per_week == PLAN_SESSIONS_PER_WEEK_HIGH:
        chosen = [session for session in week if not session.get("facultative")]
    else:
        chosen = list(week)
    return chosen[:per_week]


def with_run_plan(prog: dict[str, Any], day_date: datetime.date) -> dict[str, Any]:
    """Merge the 10 km plan sessions for `day_date`'s week into prog['seances'] and return prog."""
    plan_cfg = prog.get("plan_course") or {}
    if not plan_cfg.get("semaines"):
        return prog
    week_idx = run_plan_week(prog, day_date)
    if week_idx is None:
        week_idx = 0 if day_date.isoformat() < plan_cfg["depuis"] else len(plan_cfg["semaines"]) - 1
    names = plan_cfg.get("noms") or {}
    seen: dict[str, dict[str, Any]] = {}
    all_sessions = prog["plan_course"]["semaines"][week_idx] + [
        session for week in plan_cfg["semaines"] for session in week
    ]
    for session in all_sessions:
        if session["type"] in seen:
            continue
        pace, _, marker = (session.get("allure") or "").partition(" (")
        exercises = [{"groupe": "Allure", "nom": pace}] if pace else []
        exercises += [{"groupe": "Repère", "nom": marker.rstrip(")")}] if marker else []
        exercises += [{"groupe": "Récupération", "nom": session["recup"]}] if session.get("recup") else []
        exercises += [{"groupe": "But", "nom": session["but"]}] if session.get("but") else []
        seen[session["type"]] = {
            "nom": names.get(session["type"], session["type"]),
            "cat": "cardio",
            "detail": session["titre"] + (", facultative" if session.get("facultative") else ""),
            "periode": f"plan 10 km, semaine {week_idx + 1} sur {len(plan_cfg['semaines'])}",
            "exercices": exercises,
            "teinte": (plan_cfg.get("couleurs") or {}).get(session["type"]),
            "plan": {
                "etape": 0,
                "bpm_bloc": list(DEFAULT_BLOCK_HR_RANGE),
                "etapes": [{"nom": session["titre"], "segments": session["segments"]}],
            }
            if session.get("segments")
            else None,
        }
    existing = {val["nom"] for val in seen.values()}
    prog["seances"] = [session for session in prog["seances"] if session["nom"] not in existing] + [
        {key: val for key, val in entry.items() if val is not None} for entry in seen.values()
    ]
    return prog


def weekly_run_plan(prog: dict[str, Any], day_date: datetime.date) -> dict[int, str]:
    """Return {weekday 0..6: session_name} for `day_date`'s week (fixed plan or ISO rotation)."""
    fixed = fixed_plan(prog)
    since = prog.get("plan_depuis") or DEFAULT_PLAN_SINCE
    if fixed and day_date.isoformat() >= since:
        plan: dict[int, str] = dict(fixed)
        names = (prog.get("plan_course") or {}).get("noms") or {}
        cats = {session["nom"]: session["cat"] for session in prog["seances"]}
        cardio_days = [day_idx for day_idx in sorted(plan) if cats.get(plan[day_idx]) == "cardio"]
        for day_idx, session in zip(cardio_days, run_plan_sessions(prog, day_date)):
            plan[day_idx] = names.get(session["type"], session["type"])
        return plan
    strength_rotation, run_rotation = prog["rotation"]["muscu"], prog["rotation"]["course"]
    n_m = prog["rythme"].get("muscu_par_semaine", 2)
    iso_week = day_date.isocalendar()[1]
    strength_list = (
        [strength_rotation[(iso_week * n_m + idx) % len(strength_rotation)] for idx in range(n_m)]
        if strength_rotation
        else []
    )
    run_list = (
        [run_rotation[iso_week % len(run_rotation)]]
        if run_rotation and prog["rythme"].get("course_par_semaine", 1)
        else []
    )
    plan = {}
    for idx, day_idx in enumerate(prog["jours"]["muscu"][: len(strength_list)]):
        plan[day_idx] = strength_list[idx]
    for idx, day_idx in enumerate(prog["jours"]["course"][: len(run_list)]):
        plan[day_idx] = run_list[idx]
    return plan


def _format_segment_entry(
    seg: dict[str, Any],
    easy_pace: float,
    block_pace: float,
    ceiling: int,
    bpm_block: list[int],
) -> tuple[dict[str, Any], float]:
    seg_type = seg.get("t")
    mins = (
        seg["km"] * (block_pace if seg_type == "bloc" else easy_pace) / SECONDS_PER_MINUTE
        if seg.get("km")
        else float(seg.get("min") or 0)
    )
    label = SEGMENT_FIXED_LABELS.get(seg_type or "") or (
        f"{seg['km']:g} km".replace(".", ",") if seg.get("km") else f"{seg.get('min'):g} min".replace(".", ",")
    )
    if seg_type == "pause":
        label = duration_fr(seg["min"] * SECONDS_PER_MINUTE, precise=True)
    entry = TimelineSegment(
        segment_type=seg_type,
        minutes=round(mins, 1),
        label=label,
        bpm=bpm_block if seg_type == "bloc" else [None, ceiling],
    ).to_dict()
    return entry, mins


def session_plan(
    session: dict[str, Any],
    runs: list[dict[str, Any]],
    pace_bounds: list[int] | None,
) -> dict[str, Any] | None:
    """Build minute-by-minute timeline and target HR zones for a running workout."""
    from build.pacing import pacing_cfg

    plan_data = session.get("plan") or {}
    steps = plan_data.get("etapes") or []
    if not steps:
        return None
    step_idx = min(max(int(plan_data.get("etape") or 0), 0), len(steps) - 1)
    cfg = pacing_cfg()
    ceiling = cfg["plafond_fc"]
    easy_paces = sorted(run["allure_s"] for run in runs if run.get("fc") and run["fc"] <= ceiling + EASY_HR_MARGIN_BPM)
    easy_pace = easy_paces[len(easy_paces) // 2] if easy_paces else DEFAULT_EASY_PACE_SEC
    block_pace = (pace_bounds[0] + pace_bounds[1]) / 2 if pace_bounds else DEFAULT_BLOCK_PACE_SEC
    bpm_block = plan_data.get("bpm_bloc") or [
        ceiling + BLOCK_HR_CEILING_OFFSETS[0],
        ceiling + BLOCK_HR_CEILING_OFFSETS[1],
    ]
    segments: list[dict[str, Any]] = []
    total_min, above_min = 0.0, 0.0
    raw_segments = steps[step_idx]["segments"]
    for idx, seg in enumerate(raw_segments):
        entry, mins = _format_segment_entry(seg, easy_pace, block_pace, ceiling, bpm_block)
        segments.append(entry)
        total_min += mins
        if seg.get("t") == "bloc":
            above_min += mins
        elif idx and raw_segments[idx - 1].get("t") == "bloc":
            above_min += POST_BLOCK_CARRYOVER_MIN
    return SessionTimeline(
        step=step_idx,
        name=steps[step_idx]["nom"],
        segments=segments,
        total_min=round(total_min),
        above_ceiling_min=round(above_min),
        heavy=above_min >= cfg["seuil_charge_min"],
        ceiling_bpm=ceiling,
        heavy_threshold_min=cfg["seuil_charge_min"],
        block_bpm=bpm_block if any(item["t"] == "bloc" for item in segments) else None,
        easy_pace_s=easy_pace,
    ).to_dict()


def _load_exercises_db() -> dict[str, dict[str, Any]]:
    exercises_path = store_path("exercices.json")
    if not exercises_path.exists():
        return {}
    return json.loads(exercises_path.read_text(encoding="utf-8")).get("exercices") or {}


def _session_summary(session: dict[str, Any], garmin_match: dict[str, Any]) -> dict[str, Any]:
    return SessionSummary(
        date=session["date"],
        duration_min=session.get("duree_min"),
        kcal=garmin_match.get("kcal") or session.get("energie_kcal"),
        avg_hr=session.get("fc_moy") or garmin_match.get("fc_moy"),
        distance_km=session.get("distance_km"),
        name=session.get("nom"),
        url=session.get("lien"),
        training_effect_label=garmin_match.get("te_libelle"),
        blocks=garmin_match.get("blocs"),
    ).to_dict()


def _last_executions(
    prog: dict[str, Any],
    sessions: list[dict[str, Any]],
    category_of: Callable[[str], str],
    today: datetime.date,
    pairs: dict[int, dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_name = {session["nom"]: session for session in prog["seances"]}
    last_by_name: dict[str, dict[str, Any]] = {}
    last_by_cat: dict[str, dict[str, Any]] = {}
    today_iso = today.isoformat()
    for session in sorted(sessions, key=lambda item: (item["date"], item.get("heure") or "")):
        if session["date"] > today_iso:
            continue
        day_date = datetime.date.fromisoformat(session["date"])
        cat = category_of(session["type"])
        garmin_match = pairs.get(id(session)) or {}
        summary = _session_summary(session, garmin_match)
        planned_name = weekly_run_plan(prog, day_date).get(day_date.weekday())
        if planned_name and by_name[planned_name]["cat"] == cat:
            last_by_name[planned_name] = summary
        if cat == "muscu" or session["type"] == RUN_TYPE:  # the page says « Dernière course »: a walk is not one
            last_by_cat[cat] = summary
    return last_by_name, last_by_cat


def _enrich_exercises(
    raw_exercises: list[dict[str, Any]],
    exercises_db: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    exercises: list[dict[str, Any]] = []
    for exercise in raw_exercises:
        exercise_copy = dict(exercise)
        db_entry = exercises_db.get(exercise.get("ref") or "")
        if db_entry:
            exercise_copy.update(
                {
                    "images": ["/exercises/" + img for img in db_entry.get("images", [])],
                    "sources": db_entry.get("sources", []),
                    "muscles": db_entry.get("muscles", []),
                    "muscles_secondaires": db_entry.get("muscles_secondaires", []),
                    "cles": db_entry.get("cles", []),
                    "cles_secondaires": db_entry.get("cles_secondaires", []),
                    "materiel": db_entry.get("materiel"),
                }
            )
        exercises.append(exercise_copy)
    return exercises


def _collect_strength_meta(exercises: list[dict[str, Any]], typical_duration: int | float | None) -> dict[str, Any]:
    primary: list[str] = []
    secondary: list[str] = []
    equipment: list[str] = []
    for exercise in exercises:
        primary += [key for key in exercise.get("cles", []) if key not in primary]
    for exercise in exercises:
        secondary += [
            key for key in exercise.get("cles_secondaires", []) if key not in primary and key not in secondary
        ]
        if exercise.get("materiel") and exercise["materiel"] not in equipment:
            equipment.append(exercise["materiel"])
    return StrengthMeta(
        primary_muscles=primary,
        secondary_muscles=secondary,
        equipment=equipment,
        typical_duration_min=typical_duration,
    ).to_dict()


def _enrich_cardio_card(
    enriched: dict[str, Any],
    session: dict[str, Any],
    exercises: list[dict[str, Any]],
    recent_runs: list[dict[str, Any]],
) -> None:
    pace_text = next(
        (exercise["nom"] for exercise in exercises if (exercise.get("groupe") or "").lower() == "allure"), ""
    )
    bounds = parse_pace_bounds(pace_text)
    if bounds:
        enriched["zone_s"] = bounds
        enriched["dans_zone"] = sum(
            1
            for run in recent_runs
            if bounds[0] - PACE_ZONE_TOLERANCE_SEC <= run["allure_s"] <= bounds[1] + PACE_ZONE_TOLERANCE_SEC
        )
    try:
        enriched["plan"] = session_plan(session, recent_runs, bounds)
        enriched["zones_fc"] = (garmin_fitness_days() or {}).get("zones_fc")
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        logger.warning("forme : déroulé de séance non calculé, %s", exc)


def session_sheets(
    prog: dict[str, Any],
    sessions: list[dict[str, Any]],
    category_of: Callable[[str], str],
    today: datetime.date,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Enrich program sessions with exercise photos, muscles, equipment, recent runs, and last execution."""
    exercises_db = _load_exercises_db()
    pairs, _ = dedupe_sessions(sessions, garmin_extra_days()[0])
    last_by_name, last_by_cat = _last_executions(prog, sessions, category_of, today, pairs)

    strength_durations = sorted(
        session["duree_min"]
        for session in sessions
        if category_of(session["type"]) == "muscu" and session.get("duree_min")
    )[-RECENT_HISTORY_LIMIT:]
    typical_duration = strength_durations[len(strength_durations) // 2] if strength_durations else None
    runs = [
        session
        for session in sessions
        if session["type"] == RUN_TYPE
        and (session.get("distance_km") or 0) >= MIN_RUN_DISTANCE_KM
        and session.get("duree_min")
    ]
    recent_runs = [
        {
            "date": run["date"],
            "km": run["distance_km"],
            "allure_s": round(run["duree_min"] * SECONDS_PER_MINUTE / run["distance_km"]),
            "fc": run.get("fc_moy"),
            "nom": run.get("nom"),
        }
        for run in runs[-RECENT_HISTORY_LIMIT:]
    ]

    cards: list[dict[str, Any]] = []
    for program_session in prog["seances"]:
        enriched = {key: val for key, val in program_session.items() if key != "exercices"}
        if program_session["cat"] in last_by_cat:
            enriched["derniere_cat"] = last_by_cat[program_session["cat"]]
        exercises = _enrich_exercises(program_session.get("exercices", []), exercises_db)
        enriched["exercices"] = exercises
        if program_session["cat"] == "muscu":
            enriched.update(_collect_strength_meta(exercises, typical_duration))
        else:
            _enrich_cardio_card(enriched, program_session, exercises, recent_runs)
        if program_session["nom"] in last_by_name:
            enriched["derniere"] = last_by_name[program_session["nom"]]
        cards.append(enriched)
    return cards, recent_runs
