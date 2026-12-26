"""Running history, weekly fitness index, side loads, and personal records."""

from __future__ import annotations

import datetime
import json
import math
import statistics
from typing import Any

from build.context import CONFIG, DAY_DATA, INCIDENTS
from build.formatters import (
    ISO_MONTH_LENGTH,
    ISO_MONTH_SLICE,
    ISO_YEAR_LENGTH,
    METERS_PER_KM,
    MONTH_NAMES,
    PERCENT,
    SECONDS_PER_MINUTE,
)
from build.health.shared import (
    EFFORT_NAMES,
    broad_category,
    calendar_only_sessions,
    format_pace,
    format_short_duration,
    garmin_extra_days,
    load_strava_sessions,
)
from build.health.strength import strength_sessions
from build.health.training_models import (
    FitnessIndexWeek,
    RecentRun,
    RunningIndexBlock,
    RunningRecord,
    RunningRecordsBlock,
)
from build.store_incidents import report_store_failure
from core.owner import owner
from core.paths import store_path

DEFAULT_ESTIMATE_KM = 10  # distance used to estimate a time when the goal gives none
UNRANKED_RECORD_RANK = 9  # records of an unknown type sort after the known ones
METERS_ROUND_STEP = 100  # records are compared rounded to the nearest 100 m

# Time scales as distance^1.13 (calibrated on continuous 2024-2025 runs; Riegel's 1.06 flatters short runs).
TEN_KM_EXPONENT = 1.13

CUT_STOP_RATIO = 0.1
MIN_MEASURABLE_DISTANCE_M = 3000
MIN_MEASURABLE_DURATION_S = 900
MIN_MEASURABLE_PACE_S_KM = 210
MAX_MEASURABLE_PACE_S_KM = 510
DEFAULT_REF_BPM = 140
REF_BPM_TOLERANCE = 10
ELEVATION_SPEED_FACTOR = 2.25
HR_SPEED_DECAY_PER_BPM = 0.0035
MIN_SOLID_MONTH_RUNS = 2
STRAVA_PR_MARGIN_S = 1

_RECORD_DISTANCES_KM = {"1 km": 1.0, "1 mile": 1.609, "5 km": 5.0, "10 km": 10.0}
_RECORD_ORDER = ("1 km", "1 mile", "5 km", "10 km", "Plus longue sortie")


def _load_store_json(name: str) -> dict[str, Any]:
    """Read a JSON object from the store directory: `{}` when missing, or unreadable (then reported)."""
    try:
        return json.loads(store_path(name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", name, "Indice de forme", error)
        return {}


def _month_label_fr(ym: str) -> str:
    """Format `YYYY-MM` as French month name and year (e.g. 'octobre 2026')."""
    return f"{MONTH_NAMES[int(ym[ISO_MONTH_SLICE]) - 1]} {ym[:ISO_YEAR_LENGTH]}"


def run_history() -> list[dict[str, Any]]:
    """Return full Strava run history (courses-historique.json) plus any recent runs not yet archived."""
    try:
        hist = json.loads(store_path("courses-historique.json").read_text(encoding="utf-8")).get("courses") or []
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "forme", "courses-historique.json", "Historique des courses", error)
        return []
    known = {run["id"] for run in hist}
    for session in load_strava_sessions():
        if session.get("type") == "Course" and session.get("id") not in known and session.get("distance_km"):
            hist.append(
                RecentRun(
                    run_id=session["id"],
                    date=session["date"],
                    meters=session["distance_km"] * METERS_PER_KM,
                    seconds=(session.get("duree_min") or 0) * SECONDS_PER_MINUTE,
                    total_seconds=(session.get("duree_totale_min") or 0) * SECONDS_PER_MINUTE,
                    elevation_m=session.get("denivele_m") or 0,
                    average_hr=session.get("fc_moy"),
                ).to_dict()
            )
    return [run for run in hist if run.get("date") and run["date"] <= DAY_DATA["date"]]


def total_time(run: dict[str, Any]) -> float:
    """Return elapsed time in seconds (including stops)."""
    return max(run.get("s_tot") or 0, run.get("s") or 0)


def stops_s(run: dict[str, Any]) -> float:
    """Return stopped duration in seconds."""
    return total_time(run) - (run.get("s") or 0)


def is_cut_short(run: dict[str, Any]) -> bool:
    """Return True if stops exceed 10% of total run time."""
    return stops_s(run) > CUT_STOP_RATIO * total_time(run)


def is_measurable_run(run: dict[str, Any]) -> bool:
    """Return True if run is >=3 km, >=15 min, and moving pace is between 3:30 and 8:30/km."""
    dist_m, moving_s = run.get("m") or 0, run.get("s") or 0
    return (
        dist_m >= MIN_MEASURABLE_DISTANCE_M
        and moving_s >= MIN_MEASURABLE_DURATION_S
        and MIN_MEASURABLE_PACE_S_KM <= moving_s / (dist_m / METERS_PER_KM) <= MAX_MEASURABLE_PACE_S_KM
    )


def estimated_time(run: dict[str, Any], km: float = DEFAULT_ESTIMATE_KM) -> float:
    """Estimate elapsed time (including stops) projected onto `km` kilometers."""
    return total_time(run) * (km * METERS_PER_KM / run["m"]) ** TEN_KM_EXPONENT


def monday_of_week(day_iso: str) -> str:
    """Return ISO date of the Monday for the given ISO date string."""
    date = datetime.date.fromisoformat(day_iso)
    return (date - datetime.timedelta(days=date.weekday())).isoformat()


def _collect_daily_steps(imported: dict[str, Any]) -> dict[str, tuple[int | float, bool]]:
    """Merge daily step counts and watch flags from Apple Health export, Garmin, and manual entries."""
    steps: dict[str, tuple[int | float, bool]] = {
        day["date"]: (day["pas"], day.get("appareil_pas") == "montre")
        for day in imported.get("jours") or []
        if day.get("pas") is not None
    }
    for source in (_load_store_json("garmin-historique.json"), _load_store_json("garmin.json")):
        steps.update(
            {iso: (day["pas"], True) for iso, day in (source.get("jours") or {}).items() if day.get("pas") is not None}
        )
    for entry in CONFIG["sante"].get("saisies", []):
        if entry.get("pas") is not None and entry["pas"] > steps.get(entry["date"], (-1, True))[0]:
            steps[entry["date"]] = (entry["pas"], False)
    return steps


def _collect_strength_days(imported: dict[str, Any]) -> set[str]:
    """Collect ISO dates with at least one strength workout across logs, agenda, Strava, and Garmin."""
    strength_days = {session["date"] for session in strength_sessions()} | {
        iso for iso, items in calendar_only_sessions().items() if any(item["cat"] == "muscu" for item in items)
    }
    all_sessions = list(imported.get("seances") or []) + load_strava_sessions() + garmin_extra_days()[0]
    return strength_days | {
        session["date"]
        for session in all_sessions
        if session.get("date") and broad_category(session.get("type")) == "muscu"
    }


def weekly_extras(years: list[int] | set[int]) -> dict[str, dict[str, Any]]:
    """Compute weekly side loads (average daily steps and strength training days) for the fitness index."""
    imported = _load_store_json("sante-historique.json")
    steps = _collect_daily_steps(imported)
    strength_days = _collect_strength_days(imported)
    today_iso = DAY_DATA["date"]

    weeks: dict[str, dict[str, Any]] = {}
    for iso, (step_count, from_watch) in steps.items():
        if iso <= today_iso:
            weeks.setdefault(monday_of_week(iso), {"p": []})["p"].append((step_count, from_watch))
    for iso in strength_days:
        if iso <= today_iso:
            entry = weeks.setdefault(monday_of_week(iso), {"p": []})
            entry["muscu"] = entry.get("muscu", 0) + 1

    out: dict[str, dict[str, Any]] = {}
    for monday, entry in weeks.items():
        if int(monday[:ISO_YEAR_LENGTH]) not in years:
            continue
        row: dict[str, Any] = {k: entry[k] for k in ("muscu",) if k in entry}
        if entry["p"]:
            total = sum(count for count, _ in entry["p"])
            row.update(
                {
                    "total": round(total),
                    "pas": round(total / len(entry["p"])),
                    "tel": sum(1 for _, from_watch in entry["p"] if not from_watch) * 2 > len(entry["p"]),
                }
            )
        out[monday] = row
    return out


def _pace_at_ref_bpm(runs: list[dict[str, Any]], ref_bpm: int | float) -> int | None:
    """Estimate median pace (s/km) normalized to `ref_bpm` on continuous runs within +/-10 bpm."""
    near = [
        run for run in runs if run.get("fc") and abs(run["fc"] - ref_bpm) <= REF_BPM_TOLERANCE and not is_cut_short(run)
    ]
    if not near:
        return None
    return round(
        statistics.median(
            METERS_PER_KM
            / (
                run["m"]
                / run["s"]
                * (1 + ELEVATION_SPEED_FACTOR * (run.get("deniv") or 0) / run["m"])
                * math.exp(HR_SPEED_DECAY_PER_BPM * (ref_bpm - run["fc"]))
            )
            for run in near
        )
    )


def _format_week_index_row(
    monday: str,
    week_runs: list[dict[str, Any]],
    all_runs: list[dict[str, Any]],
    prime_time: float,
    ref_bpm: int | float,
) -> dict[str, Any]:
    """Build a single weekly entry for the running fitness index chart."""
    best = min(week_runs, key=estimated_time)
    entry = FitnessIndexWeek(
        monday=monday,
        index=round(prime_time / estimated_time(best) * PERCENT),
        time_s=round(estimated_time(best)),
        day=best["date"],
        cut_short=is_cut_short(best),
        runs=[
            [
                run["date"],
                round(run["s"] / (run["m"] / METERS_PER_KM)),
                round(run["m"] / METERS_PER_KM, 1),
                round(stops_s(run) / SECONDS_PER_MINUTE),
                run is best,
            ]
            for run in sorted(all_runs, key=lambda item: item["date"])
            if run.get("m") and run.get("s")
        ],
    )
    pace = _pace_at_ref_bpm(week_runs, ref_bpm)
    if pace:
        entry.pace_s = pace
    return entry.to_dict()


def _group_runs() -> tuple[
    dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]
]:
    """Group run history as `(measurable by month, measurable by week, every run by week)`."""
    by_month: dict[str, list[dict[str, Any]]] = {}
    by_week: dict[str, list[dict[str, Any]]] = {}
    all_week_runs: dict[str, list[dict[str, Any]]] = {}
    for run in run_history():
        monday = monday_of_week(run["date"])
        all_week_runs.setdefault(monday, []).append(run)
        if is_measurable_run(run):
            by_month.setdefault(run["date"][:ISO_MONTH_LENGTH], []).append(run)
            by_week.setdefault(monday, []).append(run)
    return by_month, by_week, all_week_runs


def _prime_month(by_month: dict[str, list[dict[str, Any]]]) -> tuple[dict[str, dict[str, Any]], str, float]:
    """`(best run per month, prime month, prime time)`: the month whose best run is the reference 100."""
    best_per_month = {month: min(runs, key=estimated_time) for month, runs in by_month.items()}
    solid_months = [
        month
        for month in best_per_month
        if len(by_month[month]) >= MIN_SOLID_MONTH_RUNS and not is_cut_short(best_per_month[month])
    ]
    prime_month = min(solid_months or best_per_month, key=lambda month: estimated_time(best_per_month[month]))
    return best_per_month, prime_month, estimated_time(best_per_month[prime_month])


def running_index_block() -> dict[str, Any] | None:
    """Build weekly running fitness index (100 = all-time prime 10 km equivalent, stops included)."""
    from build.pacing import pacing_cfg

    by_month, by_week, all_week_runs = _group_runs()
    if not by_week:
        return None

    best_per_month, prime_month, prime_time = _prime_month(by_month)
    ref_bpm = pacing_cfg().get("plafond_fc") or DEFAULT_REF_BPM

    rows = [
        _format_week_index_row(monday, by_week[monday], all_week_runs[monday], prime_time, ref_bpm)
        for monday in sorted(by_week)
    ]
    latest = next((row for row in reversed(rows) if not row["coupee"]), rows[-1])
    years = sorted({int(monday[:ISO_YEAR_LENGTH]) for monday in by_week} | {int(DAY_DATA["date"][:ISO_YEAR_LENGTH])})
    told = owner().history
    return RunningIndexBlock(
        reference_bpm=ref_bpm,
        prime_monday=monday_of_week(best_per_month[prime_month]["date"]),
        prime_month=prime_month,
        prime_s=round(prime_time),
        latest_monday=latest["lundi"],
        pace_s=_pace_at_ref_bpm(by_month[latest["jour"][:ISO_MONTH_LENGTH]], ref_bpm),
        current_month=DAY_DATA["date"][:ISO_MONTH_LENGTH],
        this_week=monday_of_week(DAY_DATA["date"]),
        years=years,
        weeks=rows,
        extras=weekly_extras(years),
        note=(
            "Chaque semaine, ta meilleure sortie de 3 km et plus, ramenée à 10 km, arrêts compris : "
            "le chrono tourne aussi quand tu t'arrêtes. "
            f"Ta meilleure sortie de {_month_label_fr(prime_month)} vaut 100. "
            "Pas de sortie de 3 km dans la semaine, pas de point. "
            "Point creux : une meilleure sortie coupée d'arrêts, repère incertain. "
            "Une semaine de sorties faciles donne un chiffre plus bas sans que ta forme ait baissé. "
            f"L'allure à {ref_bpm} bpm vient à part, sur les sorties d'une traite à moins de 10 bpm de ce seuil : "
            "elle dit ce qu'une allure coûte au cœur, pas combien de temps tu la tiens. "
            "Derrière la courbe, les charges annexes de la semaine : les pas en moyenne par jour, "
            "plus pâles s'ils viennent du téléphone, qui compte moins que la montre, "
            "et un bloc par jour de musculation, agenda compris. "
            "Leur hauteur ne se lit pas sur l'échelle de l'indice : les valeurs sont dans la bulle. "
            f"{told.after('Les pas sont relevés depuis ', told.steps_since)}{'. ' if told.steps_since else ''}"
            "Ces barres aident à lire une semaine, "
            "elles ne disent pas à elles seules pourquoi l'indice a bougé. "
            "Comparé à toi seul, pas un objectif : les pauses du pacing passent avant ce chiffre."
        ),
    ).to_dict()


def _best_strava_efforts(sessions: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Collect fastest Strava best-effort duration per standardized distance label."""
    efforts: dict[str, dict[str, Any]] = {}
    for session in sessions:
        for effort in session.get("efforts") or []:
            name = EFFORT_NAMES.get(effort["nom"])
            if name and (name not in efforts or effort["s"] < efforts[name]["s"]):
                efforts[name] = {"s": effort["s"], "date": session["date"]}
    return efforts


def _longest_run_record(rec: dict[str, Any]) -> dict[str, Any]:
    """Format the longest-run personal record, upgrading from Strava history when longer."""
    meters, date_str, source, note = rec["valeur"], rec["date"], "Garmin", rec.get("activite") or ""
    for run in run_history():
        if round(run["m"] / METERS_ROUND_STEP) >= round(meters / METERS_ROUND_STEP) and (
            round(run["m"] / METERS_ROUND_STEP) > round(meters / METERS_ROUND_STEP) or run["date"] > date_str
        ):
            meters, date_str, source, note = run["m"], run["date"], "Strava", "Course à pied"
    return RunningRecord(
        record_type=rec["type"],
        value=f"{meters / METERS_PER_KM:.1f}".replace(".", ",") + " km",
        date=date_str,
        source=source,
        note=note,
    ).to_dict()


def _timed_record_item(
    rec: dict[str, Any],
    efforts: dict[str, dict[str, Any]],
    predictions: dict[str, Any],
    goal: dict[str, Any],
    target_s: float | None,
) -> dict[str, Any]:
    """Format a timed distance personal record with Strava overrides, watch predictions, and race goal."""
    sec, date_str, source = rec["valeur"], rec["date"], "Garmin"
    best_effort = efforts.get(rec["type"])
    if best_effort and best_effort["s"] < sec - STRAVA_PR_MARGIN_S:
        sec, date_str, source = best_effort["s"], best_effort["date"], "Strava"
    item = RunningRecord(
        record_type=rec["type"],
        value=format_short_duration(sec),
        seconds=round(sec),
        date=date_str,
        source=source,
        pace=format_pace(sec / _RECORD_DISTANCES_KM[rec["type"]]),
    )
    notes: list[str] = []
    prediction = predictions.get(rec["type"])
    if prediction:
        notes.append(
            ("prédiction de la montre " + format_short_duration(prediction))
            + (" : déjà battue" if sec <= prediction else "")
        )
        item.prediction_s = round(prediction)
    if rec["type"] == f"{goal.get('distance_km')} km" and target_s:
        notes.append(f"objectif {format_short_duration(target_s)}")
        item.goal_s = round(target_s)
    item.note = " · ".join(notes)
    return item.to_dict()


def running_records_block(sessions: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Build the personal records block combining Garmin Connect PRs and Strava best efforts."""
    _, recs, fitness = garmin_extra_days()
    if not recs:
        return None
    efforts = _best_strava_efforts(sessions)
    predictions = {"5 km": fitness.get("pred_5k_s"), "10 km": fitness.get("pred_10k_s")}
    goal = CONFIG["sante"].get("course_objectif") or {}
    target_s: float | None = None
    if goal.get("allure") and goal.get("distance_km"):
        minutes, seconds = goal["allure"].split(":")
        target_s = (int(minutes) * SECONDS_PER_MINUTE + int(seconds)) * goal["distance_km"]
    ordered = sorted(
        recs, key=lambda rec: _RECORD_ORDER.index(rec["type"]) if rec["type"] in _RECORD_ORDER else UNRANKED_RECORD_RANK
    )
    items = [
        _longest_run_record(rec)
        if rec["type"] == "Plus longue sortie"
        else _timed_record_item(rec, efforts, predictions, goal, target_s)
        for rec in ordered
    ]
    return RunningRecordsBlock(
        items=items,
        note=(
            "Records personnels de Garmin Connect ; meilleurs efforts Strava sur les sorties détaillées. "
            "Les prédictions viennent de la montre (VO2max et historique)."
        ),
    ).to_dict()
