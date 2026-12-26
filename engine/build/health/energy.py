"""Monthly active energy expenditure and watchless-day energy estimation."""

from __future__ import annotations

import datetime
import json
import logging
import statistics
from dataclasses import dataclass
from typing import Any

from build.budget.finances import DATA_COLORS
from build.context import INCIDENTS
from build.formatters import ISO_MONTH_LENGTH, ISO_MONTH_SLICE, ISO_YEAR_LENGTH, MONTH_NAMES
from build.health.shared import (
    GARMIN_TYPE,
    SESSION_NAMES,
    broad_category,
    calendar_only_sessions,
    dedupe_sessions,
    garmin_extra_days,
    is_partial_watch,
    unique_garmin_activities,
)
from build.health.strength import kcal_per_session, strength_sessions
from build.health.training_models import EnergyEstimate, MonthlyEnergyBlock
from build.store_incidents import report_store_failure
from core.paths import store_path

logger = logging.getLogger(__name__)

MINUTES_PER_DAY = 1440
MIN_VALID_RESTING_KCAL = 1000
DEFAULT_RESTING_KCAL = 2000
MIN_RATE_DURATION_MIN = 10
MIN_CALIBRATION_STEPS = 1000
DEFAULT_STEPS_PER_KM = 1300
MIN_MONTHS_FOR_CHART = 2

_FOOT_SPORT_TYPES = ("Course", "Marche", "Randonnée")
_PHONE_STEP_SOURCES = ("téléphone", "raccourci")


@dataclass(slots=True)
class _EstimationContext:
    """Calibration parameters shared across watchless-day estimations."""

    bmr_per_min: float
    rates: dict[Any, float | None]
    kps: dict[str, int]
    kcal_per_step: float | None
    steps_per_km: float


@dataclass(slots=True)
class _MonthlySources:
    """Per-day activity and workout indexes used to split monthly active energy."""

    by_day: dict[Any, list[dict[str, Any]]]
    imp_sessions: dict[str, float]
    imported_strength_days: set[str]
    strength_by_day: dict[str, list[dict[str, Any]]]
    kps: dict[str, int]
    agenda_only: dict[str, list[dict[str, Any]]]


def _median_or_none(values: list[float]) -> float | None:
    """Return median of `values` or None when empty."""
    return statistics.median(values) if values else None


def _load_store_json(name: str) -> dict[str, Any]:
    """Read a JSON object from the store directory: `{}` when missing, or unreadable (then reported)."""
    try:
        return json.loads(store_path(name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "sante", name, "Dépense d'activité", error)
        return {}


def _load_garmin_activities(gh: dict[str, Any]) -> list[dict[str, Any]]:
    """Merge and deduplicate historical and recent Garmin activities."""
    acts_map = {key: dict(val, id=key) for key, val in (gh.get("activites") or {}).items()}
    acts_map.update({str(act.get("id")): act for act in garmin_extra_days()[0]})
    return unique_garmin_activities(list(acts_map.values()))


def _active_kcal(act: dict[str, Any], duration_min: float, bmr_per_min: float) -> float:
    """Subtract basal metabolic rate from a Garmin activity's total calories."""
    return max(0, (act.get("kcal") or 0) - bmr_per_min * duration_min)


def _sport_kcal_rates(acts: list[dict[str, Any]], bmr_per_min: float) -> dict[Any, float | None]:
    """Compute median active kcal/min per Garmin sport type from sessions >= 10 min."""
    rates_raw: dict[Any, list[float]] = {}
    for act in acts:
        duration = act.get("duree_min") or 0
        if act.get("kcal") and duration >= MIN_RATE_DURATION_MIN:
            rates_raw.setdefault(act.get("type"), []).append(_active_kcal(act, duration, bmr_per_min) / duration)
    return {sport_type: _median_or_none(vals) for sport_type, vals in rates_raw.items()}


def _step_calibration(
    day_entries: list[dict[str, Any]],
    acts: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    typical_resting: float,
) -> tuple[float | None, float]:
    """Calibrate active kcal/step (workout-free watch days) and steps/km from full Garmin days."""
    workout_days = {act.get("date") for act in acts} | {session["date"] for session in sessions}
    measured = [
        day
        for day in day_entries
        if day.get("energie_kcal")
        and (day.get("pas") or 0) >= MIN_CALIBRATION_STEPS
        and str(day.get("appareil_pas", "")).startswith("garmin")
        and not is_partial_watch(day, typical_resting)
    ]
    kcal_per_step = _median_or_none(
        [day["energie_kcal"] / day["pas"] for day in measured if day["date"] not in workout_days]
    )
    steps_per_km = (
        _median_or_none([day["pas"] / day["distance_km"] for day in measured if day.get("distance_km")])
        or DEFAULT_STEPS_PER_KM
    )
    return kcal_per_step, steps_per_km


def _estimate_strava_session(
    session: dict[str, Any],
    matched: dict[str, Any] | None,
    ctx: _EstimationContext,
) -> tuple[float, str, float, str]:
    """Estimate active kcal, source label, foot km, and detail text for one Strava session."""
    if matched and matched.get("kcal"):
        duration = max(matched.get("duree_min") or 0, session.get("duree_totale_min") or 0)
        kcal, src = _active_kcal(matched, duration, ctx.bmr_per_min), "montre"
    elif session.get("energie_kcal"):
        kcal, src = session["energie_kcal"], "Strava"
    elif session.get("duree_min") and ctx.rates.get(GARMIN_TYPE.get(session["type"])):
        kcal, src = session["duree_min"] * ctx.rates[GARMIN_TYPE[session["type"]]], "Strava"
    else:
        broad = broad_category(session["type"])
        kcal, src = ctx.kps[broad] if broad in ctx.kps else 0, "Strava"
    foot_km = (session.get("distance_km") or 0) if session["type"] in _FOOT_SPORT_TYPES else 0
    label = SESSION_NAMES.get(session["type"], (session["type"].lower(),))[0]
    detail = f"{label} de {round(session.get('duree_min') or 0)} min : {round(kcal)} kcal"
    return kcal, src, foot_km, detail


def _format_estimated_base(
    counts: dict[tuple[Any, str], int],
    steps: int | None,
    kcal_per_step: float | None,
) -> str:
    """Format the French summary describing which sources contributed to a watchless day's estimate."""
    parts: list[str] = []
    for (sport_type, src), count in counts.items():
        if sport_type == "agenda":
            parts.append(f"{count} séance{'s' if count > 1 else ''} de l'agenda")
        else:
            names = SESSION_NAMES.get(sport_type, (str(sport_type).lower(), str(sport_type).lower() + "s"))
            parts.append(f"{count} {names[count > 1]} " + ("de la montre" if src == "montre" else "Strava"))
    if steps and kcal_per_step:
        parts.append(f"{steps:,} pas".replace(",", " "))
    return " + ".join(parts)


def _estimate_single_day(
    day_data: dict[str, Any],
    day_strava: list[dict[str, Any]],
    day_garmin: list[dict[str, Any]],
    agenda_items: list[dict[str, Any]],
    ctx: _EstimationContext,
) -> dict[str, Any] | None:
    """Estimate active kcal and source breakdown for one watchless or partial-watch day."""
    pairs, garmin_only = dedupe_sessions(day_strava, day_garmin)
    kcal = 0.0
    counts: dict[tuple[Any, str], int] = {}
    foot_km = 0.0
    detail: list[str] = []
    for session in day_strava:
        session_kcal, src, run_km, session_line = _estimate_strava_session(session, pairs.get(id(session)), ctx)
        kcal += session_kcal
        counts[(session["type"], src)] = counts.get((session["type"], src), 0) + 1
        foot_km += run_km
        detail.append(session_line)
    for act in garmin_only:
        if act.get("kcal"):
            kcal += _active_kcal(act, act.get("duree_min") or 0, ctx.bmr_per_min)
            counts[(act.get("type"), "montre")] = counts.get((act.get("type"), "montre"), 0) + 1
    for item in agenda_items:
        kcal += ctx.kps[item["cat"]]
        counts[("agenda", "agenda")] = counts.get(("agenda", "agenda"), 0) + 1
        detail.append(f"séance de l'agenda : {ctx.kps[item['cat']]} kcal")
    steps = day_data.get("pas") if day_data.get("appareil_pas") in _PHONE_STEP_SOURCES else None
    if steps and ctx.kcal_per_step:
        extra_steps = max(0, steps - foot_km * ctx.steps_per_km)
        kcal += extra_steps * ctx.kcal_per_step
        detail.append(
            f"{round(extra_steps):,} pas hors séances : {round(extra_steps * ctx.kcal_per_step)} kcal".replace(",", " ")
        )
    if not kcal:
        return None
    return EnergyEstimate(
        kcal=round(kcal), base=_format_estimated_base(counts, steps, ctx.kcal_per_step), detail=detail
    ).to_dict()


def estimated_energy_days(
    day_entries: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    dates: list[str],
) -> dict[str, dict[str, Any]]:
    """Estimate active kcal for days without full Garmin watch coverage.

    Uses Strava/Garmin matched sessions, Strava duration rates, calendar-only sessions,
    and phone steps calibrated against watch-measured days without workouts.
    """
    by_date = {day["date"]: day for day in day_entries}
    typical_resting = (
        _median_or_none(
            [
                day["energie_repos_kcal"]
                for day in day_entries
                if (day.get("energie_repos_kcal") or 0) >= MIN_VALID_RESTING_KCAL
            ]
        )
        or DEFAULT_RESTING_KCAL
    )
    bmr_per_min = typical_resting / MINUTES_PER_DAY
    acts = _load_garmin_activities(_load_store_json("garmin-historique.json"))
    kcal_per_step, steps_per_km = _step_calibration(day_entries, acts, sessions, typical_resting)
    ctx = _EstimationContext(
        bmr_per_min=bmr_per_min,
        rates=_sport_kcal_rates(acts, bmr_per_min),
        kps=kcal_per_session(),
        kcal_per_step=kcal_per_step,
        steps_per_km=steps_per_km,
    )
    agenda_only = calendar_only_sessions(sessions)

    out: dict[str, dict[str, Any]] = {}
    for day in dates:
        day_data = by_date.get(day, {})
        if day_data.get("energie_kcal") is not None and not is_partial_watch(day_data, typical_resting):
            continue
        estimated = _estimate_single_day(
            day_data,
            [session for session in sessions if session["date"] == day],
            [act for act in acts if act.get("date") == day],
            agenda_only.get(day, []),
            ctx,
        )
        if estimated:
            out[day] = estimated
    return out


def _new_month_bucket() -> dict[str, Any]:
    """Create an empty monthly active energy accumulator."""
    return {"n": 0, "s": 0, "e": 0, "p": 0, "montre": 0, "agenda": 0, "sans_montre": 0}


def _month_label_fr(ym: str) -> str:
    """Format `YYYY-MM` as French month name and year."""
    return f"{MONTH_NAMES[int(ym[ISO_MONTH_SLICE]) - 1]} {ym[:ISO_YEAR_LENGTH]}"


def _estimate_watchless_days(
    garmin: dict[str, dict[str, Any]],
    imp_days: dict[str, dict[str, Any]],
    today_iso: str,
) -> dict[str, dict[str, Any]]:
    """Estimate active kcal for past days after Garmin started that lack Garmin or Apple Health totals."""
    if not garmin:
        return {}
    try:
        health_json = json.loads(store_path("sante.json").read_text(encoding="utf-8"))
        cursor, missing_days = datetime.date.fromisoformat(min(garmin)), []
        while cursor.isoformat() < today_iso:
            iso = cursor.isoformat()
            if iso not in garmin and iso not in imp_days:
                missing_days.append(iso)
            cursor += datetime.timedelta(days=1)
        return estimated_energy_days(
            [day for day in health_json.get("jours") or [] if day["date"] < today_iso],
            [session for session in health_json.get("seances") or [] if session["date"] < today_iso],
            missing_days,
        )
    except (OSError, ValueError) as exc:
        logger.warning("santé : jours sans montre non estimés dans la dépense par mois, %s", exc)
        return {}


def _compute_day_energy_split(
    day: str,
    garmin: dict[str, dict[str, Any]],
    imp_days: dict[str, dict[str, Any]],
    sources: _MonthlySources,
    resting_per_min: float,
) -> tuple[float, float, float, bool]:
    """Split a measured day's active kcal into `(sessions_kcal, estimated_kcal, steps_kcal, has_watch)`."""
    extra_workout = 0.0
    if day in garmin:
        day_data, has_watch = garmin[day], True
        total = day_data["energie_kcal"] or 0
        bmr_min = (day_data.get("energie_repos_kcal") or DEFAULT_RESTING_KCAL) / MINUTES_PER_DAY
        workout_kcal = sum(_active_kcal(act, act.get("duree_min") or 0, bmr_min) for act in sources.by_day.get(day, []))
    else:
        day_data = imp_days[day]
        total = day_data["energie_kcal"]
        has_watch = day_data.get("appareil_pas") == "montre"
        workout_kcal = sources.imp_sessions.get(day, 0)
        strength_kcal = (
            0.0
            if day in sources.imported_strength_days
            else sum(
                max(0, item["kcal"] - resting_per_min * (item.get("duree_min") or 0))
                for item in sources.strength_by_day.get(day, [])
            )
        )
        if has_watch:
            workout_kcal += strength_kcal  # watch already included it in total; carve it out of steps
        else:
            extra_workout = strength_kcal  # phone misses gym sessions; add on top
    workout_kcal = min(workout_kcal, total)
    est_agenda = sum(sources.kps[item["cat"]] for item in sources.agenda_only.get(day, []))
    est_part = min(est_agenda, total - workout_kcal) if has_watch else est_agenda
    steps_kcal = total - workout_kcal - (est_part if has_watch else 0)
    return workout_kcal + extra_workout, est_part, steps_kcal, has_watch


def _build_monthly_sources(
    gh: dict[str, Any],
    imported: dict[str, Any],
) -> _MonthlySources:
    """Build per-day workout and agenda lookup tables for monthly energy splitting."""
    by_day: dict[Any, list[dict[str, Any]]] = {}
    for act in _load_garmin_activities(gh):
        by_day.setdefault(act.get("date"), []).append(act)
    imp_sessions: dict[str, float] = {}
    for session in imported.get("seances") or []:
        if session.get("energie_kcal"):
            imp_sessions[session["date"]] = imp_sessions.get(session["date"], 0) + session["energie_kcal"]
    kps, agenda_only = kcal_per_session(), calendar_only_sessions()
    imported_strength_days = {
        session["date"] for session in imported.get("seances") or [] if broad_category(session.get("type")) == "muscu"
    }
    strength_by_day: dict[str, list[dict[str, Any]]] = {}
    for session in strength_sessions():
        strength_by_day.setdefault(session["date"], []).append(dict(session, kcal=session.get("kcal") or kps["muscu"]))
    return _MonthlySources(
        by_day=by_day,
        imp_sessions=imp_sessions,
        imported_strength_days=imported_strength_days,
        strength_by_day=strength_by_day,
        kps=kps,
        agenda_only=agenda_only,
    )


def _accumulate_months(
    garmin: dict[str, dict[str, Any]],
    imp_days: dict[str, dict[str, Any]],
    watchless: dict[str, dict[str, Any]],
    sources: _MonthlySources,
    resting_per_min: float,
    today_iso: str,
) -> dict[str, dict[str, Any]]:
    """Per-month sums of session, estimated and step kcal, with day counts."""
    months: dict[str, dict[str, Any]] = {}
    for day, est_info in watchless.items():
        bucket = months.setdefault(day[:ISO_MONTH_LENGTH], _new_month_bucket())
        bucket["n"] += 1
        bucket["e"] += est_info["kcal"]
        bucket["sans_montre"] += 1

    for day in sorted(set(garmin) | set(imp_days)):
        if day >= today_iso:
            continue  # current day is incomplete
        session_kcal, est_kcal, steps_kcal, has_watch = _compute_day_energy_split(
            day, garmin, imp_days, sources, resting_per_min
        )
        bucket = months.setdefault(day[:ISO_MONTH_LENGTH], _new_month_bucket())
        bucket["n"] += 1
        bucket["s"] += session_kcal
        bucket["e"] += est_kcal
        bucket["p"] += steps_kcal
        bucket["montre"] += has_watch
        bucket["agenda"] += len(sources.agenda_only.get(day, []))
    return months


def _month_items_and_series(
    months: dict[str, dict[str, Any]], watchless: dict[str, dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Chart items (average kcal per day for each month) and the matching series legend."""
    items = [
        {
            "m": month_key,
            "v": [round(data["s"] / data["n"]), round(data["e"] / data["n"]), round(data["p"] / data["n"])],
            "jours": data["n"],
            "montre": data["montre"],
            "agenda": data["agenda"],
            "sans_montre": data["sans_montre"],
        }
        for month_key, data in sorted(months.items())
    ]
    series = [
        {"nom": "Séances", "couleur": DATA_COLORS["calories"]},
        {
            "nom": "Estimé (agenda, jours sans montre)" if watchless else "Séances de l'agenda (estimé)",
            "couleur": DATA_COLORS["calories-doux"],
        },
        {"nom": "Pas et déplacements", "couleur": DATA_COLORS["pas"]},
    ]
    if not any(item["v"][1] for item in items):
        series.pop(1)
        for item in items:
            item["v"].pop(1)
    return items, series


def monthly_energy_spend(garmin_days: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Build monthly average daily active kcal chart across Garmin and Apple Health history."""
    today_iso = datetime.date.today().isoformat()
    gh = _load_store_json("garmin-historique.json")
    garmin = {day: data for day, data in (gh.get("jours") or {}).items() if data.get("energie_kcal") is not None}
    garmin.update({day: data for day, data in garmin_days.items() if data.get("energie_kcal") is not None})
    imported = _load_store_json("sante-historique.json")
    imp_days = {day["date"]: day for day in imported.get("jours") or [] if day.get("energie_kcal")}
    sources = _build_monthly_sources(gh, imported)

    resting_per_min = (
        sorted(data.get("energie_repos_kcal") or DEFAULT_RESTING_KCAL for data in garmin.values())[len(garmin) // 2]
        / MINUTES_PER_DAY
        if garmin
        else DEFAULT_RESTING_KCAL / MINUTES_PER_DAY
    )
    garmin = {
        day: data for day, data in garmin.items() if not is_partial_watch(data, resting_per_min * MINUTES_PER_DAY)
    }
    watchless = _estimate_watchless_days(garmin, imp_days, today_iso)

    months = _accumulate_months(garmin, imp_days, watchless, sources, resting_per_min, today_iso)
    if len(months) < MIN_MONTHS_FOR_CHART:
        return None
    items, series = _month_items_and_series(months, watchless)

    garmin_start = min(garmin)[:ISO_MONTH_LENGTH] if garmin else None
    kps = sources.kps
    return MonthlyEnergyBlock(
        series=series,
        months=items,
        current_month=today_iso[:ISO_MONTH_LENGTH],
        years=list(range(int(items[0]["m"][:ISO_YEAR_LENGTH]), int(today_iso[:ISO_YEAR_LENGTH]) + 1)),
        note=(
            f"La montre Garmin depuis {_month_label_fr(garmin_start)}, avant l'export de l'app Santé. "
            if garmin_start
            else ""
        )
        + "Le mois en cours compte les jours déjà terminés. "
        + "Une séance notée seulement dans ton agenda vaut ta moyenne réelle "
        + f"({kps['muscu']} kcal en musculation, {kps['cardio']} en course) : "
        + "ajoutée les jours mesurés par le téléphone, qui ne la voit pas, "
        + "prise sur les pas les jours de montre, qui l'avait déjà comptée."
        + (
            " Un jour sans montre compte avec ce qu'il a laissé (séances Strava, de l'agenda, pas du téléphone), "
            "dans la part estimée ; sans aucune trace, il reste hors de la moyenne."
            if watchless
            else ""
        ),
    ).to_dict()
