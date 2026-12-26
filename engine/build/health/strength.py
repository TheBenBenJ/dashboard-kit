"""Strength training (musculation) parsing, history, weekly block, and median kcal estimation."""

from __future__ import annotations

import datetime
import json
import re
import statistics
from typing import Any

from build.context import DAY_DATA, INCIDENTS, date_fr
from build.formatters import ISO_TIME_HHMM
from build.health.shared import dedupe_sessions, garmin_extra_days, unique_garmin_activities
from build.health.training_models import (
    LoggedExercise,
    RecordedStrengthSession,
    StrengthBlock,
    StrengthExercise,
    StrengthSession,
    StrengthWeek,
)
from build.store_incidents import report_store_failure
from core.owner import owner
from core.paths import store_path

DAYS_PER_WEEK = 7
WEEKS_PER_PAGE = 13
RECENT_WINDOW_DAYS = 28
MIN_STRENGTH_KCAL_MINUTES = 20
MIN_RUN_KCAL_KM = 2
LATEST_WORKOUTS_LIMIT = 6
DEFAULT_STRENGTH_KCAL = 300
DEFAULT_CARDIO_KCAL = 350

GARMIN_EXERCISES = {
    "BENCH_PRESS": "Développé couché",
    "ROW": "Rowing",
    "CURL": "Curl",
    "TRICEPS_EXTENSION": "Triceps",
    "PULL_UP": "Tractions",
    "PUSH_UP": "Pompes",
    "SIT_UP": "Abdos",
    "CRUNCH": "Crunchs",
    "PLANK": "Gainage",
    "CORE": "Gainage",
    "DEADLIFT": "Soulevé de terre",
    "SQUAT": "Squat",
    "LUNGE": "Fentes",
    "SHOULDER_PRESS": "Développé épaules",
    "LATERAL_RAISE": "Élévations latérales",
    "SHRUG": "Haussements d'épaules",
    "CALF_RAISE": "Mollets",
    "LEG_CURL": "Leg curl",
    "LEG_RAISE": "Relevés de jambes",
    "HIP_RAISE": "Relevé de bassin",
    "FLYE": "Écarté",
    "HYPEREXTENSION": "Lombaires",
    "CARRY": "Porté",
    "OLYMPIC_LIFT": "Haltérophilie",
    "TOTAL_BODY": "Corps entier",
    "CARDIO": "Cardio",
    "WARM_UP": "Échauffement",
    "CHOP": "Rotations",
    "HIP_SWING": "Kettlebell swing",
    "PLYO": "Pliométrie",
    "LAT_PULLDOWN": "Tirage vertical",
}

GARMIN_VARIANTS = {
    "BODY_WEIGHT_DIP": "Dips",
    "SEATED_UNDERHAND_GRIP_CABLE_ROW": "Rowing poulie basse",
    "BARBELL_BENCH_PRESS": "Développé couché barre",
    "BARBELL_DEADLIFT": "Soulevé de terre barre",
    "LAT_PULLDOWN": "Tirage vertical",
}


def strength_name(name: str | None) -> str:
    """Normalize a workout title to French body-part label (e.g. 'Back Workout' -> 'Dos')."""
    cleaned = re.sub(
        r"\s*(workout|weight training|entraînement aux poids.*)$", "", (name or "").strip(), flags=re.I
    ).strip()
    if not cleaned or re.fullmatch(r"(morning|lunch|afternoon|evening|night|musculation)", cleaned, re.I):
        return "Musculation"
    translations = (
        ("upper body", "Haut du corps"),
        ("lower body", "Bas du corps"),
        ("full body", "Full body"),
        ("back", "Dos"),
        ("arms", "Bras"),
        ("legs", "Jambes"),
        ("chest", "Pecs"),
        ("shoulders", "Épaules"),
        ("abs", "Abdos"),
    )
    for en_label, fr_label in translations:
        cleaned = re.sub(rf"\b{en_label}\b", fr_label, cleaned, flags=re.I)
    return cleaned[:1].upper() + cleaned[1:]


def garmin_exercises(series: list[Any] | None) -> list[dict[str, Any]]:
    """Aggregate Garmin watch sets `[category, variant, reps, kg]` into grouped exercises."""
    out: list[LoggedExercise] = []
    unknown = 0
    for cat, var, reps, kg in series or []:
        name = GARMIN_VARIANTS.get(var or "") or GARMIN_EXERCISES.get(cat or "")
        if not name:
            unknown += 1
            continue
        if out and out[-1].name == name:
            out[-1].reps.append(reps or 0)
            out[-1].kg = max(out[-1].kg or 0, kg or 0) or None
            out[-1].tonnage += (reps or 0) * (kg or 0)
        else:
            out.append(
                LoggedExercise(
                    name=name,
                    reps=[reps or 0],
                    kg=kg or None,
                    tonnage=(reps or 0) * (kg or 0),
                )
            )
    if unknown:
        out.append(
            LoggedExercise(
                name="Non reconnues par la montre",
                reps=[],
                kg=None,
                tonnage=0,
                sets=unknown,
                unknown=True,
            )
        )
    return [exercise.to_dict() for exercise in out]


def read_exercises(text: str | None) -> list[dict[str, Any]]:
    """Parse exercises logged in a Strava workout description (e.g. '- x4 54kg 8RM rowing').

    Negative weights ('délesté -30kg') represent assistance and are excluded from tonnage.
    """
    out: list[LoggedExercise] = []
    for raw_line in (text or "").splitlines():
        line = raw_line.strip().lstrip("-•*·").strip()
        low = line.lower()
        m_sets = re.search(
            r"(?:^|\s)x\s?(\d{1,2})(?=\s|$)|(\d{1,2})\s?(?:séries|series|sets)\b|(?:^|\s)(\d{1,2})\s?[x×](?=\s|$)",
            low,
        )
        m_sr = re.search(r"(\d{1,2})\s?[x×]\s?(\d{1,3})(?!\s?kg)\b", low)
        m_kg = re.search(r"(-?\d+(?:[.,]\d+)?)\s?kg", low)
        m_reps = re.search(r"(\d{1,3})\s?(?:rm|reps?|rép\w*)\b", low)
        sets = (
            int(m_sets.group(1) or m_sets.group(2) or m_sets.group(3))
            if m_sets
            else (int(m_sr.group(1)) if m_sr else None)
        )
        reps = int(m_reps.group(1)) if m_reps else (int(m_sr.group(2)) if m_sr else None)
        if not sets or not reps:
            continue
        kg = float(m_kg.group(1).replace(",", ".")) if m_kg else None
        name = re.sub(
            r"(?:^|\s)x\s?\d{1,2}(?=\s|$)|(?:^|\s)\d{1,2}\s?[x×](?=\s|$)|\d{1,2}\s?(?:séries|series|sets)\b|"
            r"\d{1,2}\s?[x×]\s?\d{1,3}\b|-?\d+(?:[.,]\d+)?\s?kg|\d{1,3}\s?(?:rm|reps?|rép\w*)\b|\b(dé)?lesté\b",
            " ",
            line,
            flags=re.I,
        )
        name = re.sub(r"\s+", " ", name).strip(" -:,")
        out.append(
            LoggedExercise(
                name=(name[:1].upper() + name[1:]) if name else "Exercice",
                reps=[reps] * sets,
                kg=kg,
                tonnage=sets * reps * kg if kg and kg > 0 else 0,
                assisted=bool(kg and kg < 0),
            )
        )
    return [exercise.to_dict() for exercise in out]


def _strava_to_dict(session: dict[str, Any], matched: dict[str, Any] | None) -> dict[str, Any]:
    """Convert a Strava session dict to the wire format, optionally merged with Garmin data."""
    exercises = (
        garmin_exercises(matched["series"])
        if (matched and matched.get("series"))
        else read_exercises(session.get("description"))
    )
    return RecordedStrengthSession(
        session_id=session["id"],
        date=session["date"],
        start=session.get("heure", ""),
        name=strength_name(session.get("nom")),
        minutes=session.get("duree_min"),
        kcal=session.get("kcal") or (matched.get("kcal") if matched else None),
        average_hr=session.get("fc_moy") or (matched.get("fc_moy") if matched else None),
        exercises=exercises,
        from_garmin=bool(matched),
    ).to_dict()


def _garmin_only_to_dict(act: dict[str, Any]) -> dict[str, Any]:
    """Convert a standalone Garmin strength_training activity to the wire format."""
    return RecordedStrengthSession(
        session_id=act["id"],
        date=act["date"],
        start=(act.get("debut") or "")[ISO_TIME_HHMM],
        name=strength_name(act.get("nom")),
        minutes=act.get("duree_min"),
        kcal=act.get("kcal"),
        average_hr=act.get("fc_moy"),
        exercises=garmin_exercises(act.get("series")),
        from_garmin=True,
    ).to_dict()


def strength_sessions() -> list[dict[str, Any]]:
    """Merge Strava strength history (`muscu-historique.json`) with Garmin watch strength sets."""
    try:
        strava_sessions = (
            json.loads(store_path("muscu-historique.json").read_text(encoding="utf-8")).get("seances") or []
        )
    except FileNotFoundError:
        strava_sessions = []
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "muscu-historique.json", "Musculation", error)
        strava_sessions = []
    try:
        garmin_acts = (
            json.loads(store_path("garmin-historique.json").read_text(encoding="utf-8")).get("activites") or {}
        )
    except FileNotFoundError:
        garmin_acts = {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "garmin-historique.json", "Musculation", error)
        garmin_acts = {}
    garmin_strength = [dict(val, id=key) for key, val in garmin_acts.items() if val.get("type") == "strength_training"]
    pairs, unmatched = dedupe_sessions(strava_sessions, garmin_strength)
    out: list[dict[str, Any]] = [_strava_to_dict(session, pairs.get(id(session))) for session in strava_sessions]
    out.extend(_garmin_only_to_dict(act) for act in unmatched)
    return sorted(out, key=lambda session: (session["date"], session["heure"]))


def _weekly_summaries(
    sessions: list[dict[str, Any]], first_monday: datetime.date, current_monday: datetime.date
) -> list[dict[str, Any]]:
    """One summary row per week, from `first_monday` to `current_monday` included."""
    weeks: list[dict[str, Any]] = []
    cursor = first_monday
    while cursor <= current_monday:
        week_end = (cursor + datetime.timedelta(days=DAYS_PER_WEEK)).isoformat()
        batch = [session for session in sessions if cursor.isoformat() <= session["date"] < week_end]
        kcals = [session["kcal"] for session in batch if session.get("kcal")]
        weeks.append(
            StrengthWeek(
                monday=cursor.isoformat(),
                kcal=round(sum(kcals)) if kcals else (0 if not batch else None),
                count=len(batch),
                minutes=round(sum(session.get("duree_min") or 0 for session in batch)),
                tonnage=sum(session["tonnage"] or 0 for session in batch) or None,
                detail=" · ".join(
                    f"{date_fr(session['date'])} : {session['nom']}, {round(session['duree_min'] or 0)} min"
                    + (f", {round(session['kcal'])} kcal" if session.get("kcal") else "")
                    + (f", {session['tonnage']:,} kg soulevés".replace(",", " ") if session.get("tonnage") else "")
                    for session in batch
                ),
            ).to_dict()
        )
        cursor += datetime.timedelta(days=DAYS_PER_WEEK)
    return weeks


def _latest_sessions_view(sessions: list[dict[str, Any]]) -> list[StrengthSession]:
    """The most recent sessions, newest first, with their exercises."""
    return [
        StrengthSession(
            date=session["date"],
            day_label=date_fr(session["date"]),
            name=session["nom"],
            minutes=round(session["duree_min"] or 0),
            kcal=round(session["kcal"]) if session.get("kcal") else None,
            average_hr=session.get("fc_moy"),
            sets=session["series"],
            reps=session["reps"],
            tonnage=session["tonnage"],
            exercises=[
                StrengthExercise(
                    name=exercise["nom"],
                    sets=exercise.get("series") or len(exercise["reps"]),
                    reps=[rep for rep in exercise["reps"] if rep],
                    kg=exercise.get("kg"),
                    assisted=exercise.get("aide"),
                    unknown=exercise.get("inconnu"),
                )
                for exercise in session["exos"]
            ],
        )
        for session in sessions[::-1][:LATEST_WORKOUTS_LIMIT]
    ]


def strength_block() -> dict[str, Any] | None:
    """Build the weekly strength training block (weekly kcal + recent workout breakdown)."""
    sessions = [session for session in strength_sessions() if session["date"] <= DAY_DATA["date"]]
    if not sessions:
        return None
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    first_monday = datetime.date.fromisoformat(sessions[0]["date"])
    first_monday -= datetime.timedelta(days=first_monday.weekday())
    current_monday = today - datetime.timedelta(days=today.weekday())
    weeks = _weekly_summaries(sessions, first_monday, current_monday)
    pages: list[str] = []
    end_idx = len(weeks)
    while end_idx > 0:
        pages.insert(0, weeks[end_idx - 1]["lundi"])
        end_idx -= WEEKS_PER_PAGE
    recent = [
        session
        for session in sessions
        if (today - datetime.date.fromisoformat(session["date"])).days < RECENT_WINDOW_DAYS
    ]
    with_kcal = [
        session["kcal"]
        for session in sessions
        if session.get("kcal") and (session.get("duree_min") or 0) >= MIN_STRENGTH_KCAL_MINUTES
    ]
    told = owner().history
    latest = _latest_sessions_view(sessions)
    n_desc = sum(1 for session in sessions if session["exos"] and not session["garmin"])
    return StrengthBlock(
        weeks=weeks,
        pages=pages,
        current_monday=current_monday.isoformat(),
        count_4_weeks=len(recent),
        kcal_4_weeks=round(sum(session.get("kcal") or 0 for session in recent)),
        kcal_median=round(sorted(with_kcal)[len(with_kcal) // 2]) if with_kcal else None,
        count_total=len(sessions),
        since=sessions[0]["date"],
        latest=latest,
        note=(
            f"{len(sessions)} séances depuis le {date_fr(sessions[0]['date'])}, "
            "relevées sur Strava (calories de la montre) ; "
            "séries et répétitions comptées par la montre Garmin"
            + told.after(" depuis ", told.counted_sets_since)
            + (
                f", exercices notés dans la description Strava pour {n_desc} séance{'s' if n_desc > 1 else ''}"
                if n_desc
                else ""
            )
            + ". Les charges n'apparaissent que si tu les saisis sur la montre ou dans Garmin Connect "
            "(ou dans la description Strava : « x4 50kg 8RM rowing »)."
        ),
    ).to_dict()


def kcal_per_session() -> dict[str, int]:
    """Return median active kcal per session for strength (>=20 min) and running (>=2 km)."""
    acts = unique_garmin_activities(garmin_extra_days()[0])
    strength_match = [
        session["kcal"]
        for session in strength_sessions()
        if session.get("kcal") and (session.get("duree_min") or 0) >= MIN_STRENGTH_KCAL_MINUTES
    ]
    running = [
        act["kcal"]
        for act in acts
        if act.get("type") == "running" and act.get("kcal") and (act.get("distance_km") or 0) >= MIN_RUN_KCAL_KM
    ]
    return {
        "muscu": round(statistics.median(strength_match)) if strength_match else DEFAULT_STRENGTH_KCAL,
        "cardio": round(statistics.median(running)) if running else DEFAULT_CARDIO_KCAL,
        "n_muscu": len(strength_match),
        "n_cardio": len(running),
    }
