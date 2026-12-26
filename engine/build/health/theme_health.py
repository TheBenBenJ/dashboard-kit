"""Combined Health & Fitness theme builder (`build_health_theme`).

This module keeps the readers of stores and the builders of the other health modules, which the tests patch here,
and assembles the sections of `build/health/health_daily.py`, `health_training.py` and `health_extras.py` over the
window of `health_window.py`; it re-exports `_HealthWindow` and `_HealthAccumulator`, which the tests read here.
"""

from __future__ import annotations

import datetime
import json
import logging
import statistics
from typing import Any

from build.budget.finances import DATA_COLORS
from build.context import DAY_DATA, INCIDENTS, TITLES, date_fr
from build.formatters import (
    DAY_OF_MONTH_SLICE,
    ISO_MONTH_LENGTH,
    PERCENT,
    SECONDS_PER_MINUTE,
)
from build.health import easy_hr
from build.health import recovery as health_recovery
from build.health.energy import estimated_energy_days
from build.health.health_daily import (
    CHART_DAYS,
    GOOD_DELTA_PCT,
    _add_sleep_hr_weight_sections,
    _add_steps_section,
)
from build.health.health_extras import (
    _add_live_steps_kpi,
    _build_daily_hr_block,
    _build_source_note,
    _merged_session_label,
    _strava_activity_items,
    _strength_calendar_entry,
    _theme_title,
)
from build.health.health_training import (
    RECENT_WINDOW_DAYS,
    _add_run_summary_points,
    _add_weekly_distance_chart,
    _add_workouts_section,
)
from build.health.health_window import (
    DAYS_PER_WEEK,
    _between,
    _days_ago,
    _fmt_num,
    _HealthAccumulator,
    _HealthWindow,
    _is_partial_shortcut,
    _mean_field,
    _workout_category,
)
from build.health.post_run import decorate_run_reading, recovery_block, run_reading
from build.health.running import is_cut_short, run_history, running_index_block, running_records_block, stops_s
from build.health.shared import (
    broad_category,
    calendar_only_sessions,
    dedupe_sessions,
    garmin_extra_days,
    is_partial_watch,
    merge_session_pieces,
)
from build.health.strength import kcal_per_session, strength_sessions
from build.health.workouts import activity_summary_block, run_summary_block, sport_program
from core.health_models import (
    CalendarDaySession,
    PaceProgressionBlock,
    SessionsCalendarBlock,
)
from core.models import (
    AnalysisBlock,
    AnalysisPoint,
    BarsBlock,
    BarSeries,
    KpiBlock,
    KpiItem,
    Theme,
    TwoColumnBlock,
    serialize,
)
from core.paths import store_path

LONG_WEEK_WINDOW = 12  # weeks in the long trend window
PREVIOUS_MONTH_END_DAYS = 37  # the 30 days before the last week end 37 days ago
CALENDAR_LABEL_MAX_CHARS = 48
MIN_VALID_RESTING_KCAL = 1000
DEFAULT_RESTING_KCAL = 2000

logger = logging.getLogger(__name__)

__all__ = [
    "_HealthAccumulator",
    "_HealthWindow",
    "build_health_theme",
]

_GARMIN_CALENDAR_NAMES: dict[Any, str] = {
    "running": "Course",
    "strength_training": "Musculation",
    "indoor_cardio": "Cardio en salle",
    "cycling": "Vélo",
    "walking": "Marche",
}


def _estimate_watchless_calories(
    days: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    win: list[str],
) -> dict[str, Any]:
    """Estimate active calories on watchless days, logging expected data/IO errors."""
    try:
        return estimated_energy_days(days, sessions, win)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        logger.warning("santé : calories des jours sans montre non estimées, %s", exc)
        return {}


def _calories_chart(window: _HealthWindow, typical_resting: float) -> BarsBlock:
    """14-day active-calories bars, with estimates for days without a watch."""
    by_date = {j["date"]: j for j in window.days}
    win = [_days_ago(window.today, n) for n in range(CHART_DAYS, 0, -1)]

    def measured_cal(day_iso: str) -> float | None:
        """Calories of a day, or None when the watch was worn only part of it."""
        entry = by_date.get(day_iso, {})
        return entry.get("energie_kcal") if not is_partial_watch(entry, typical_resting) else None

    estimated = _estimate_watchless_calories(window.days, window.sessions, win)
    source_lead = (
        "Comptées par la montre Garmin."
        if window.data.get("source") == "garmin"
        else "Comptées par la montre, à défaut par le téléphone qui en voit beaucoup moins."
    )
    est_note = (
        " Un jour sans montre est estimé d'après ce qui en reste : une séance de la montre ses kcal moins "
        "la dépense au repos, une séance Strava sa durée × ta dépense par minute pour ce sport à la montre, "
        "une séance de l'agenda ta moyenne réelle, les pas du téléphone tes kcal par pas des jours de montre. "
        "Ce qui n'a laissé aucune trace manque : c'est un plancher, hors des moyennes."
        if estimated
        else ""
    )
    return BarsBlock(
        title="Calories brûlées par jour",
        subtitle="14 derniers jours, en kcal",
        unit="kcal",
        categories=[d[DAY_OF_MONTH_SLICE] for d in win],
        missing=[i for i, d in enumerate(win) if not measured_cal(d)],
        series=[BarSeries("Actives", DATA_COLORS["calories"], [round(measured_cal(d) or 0) for d in win])],
        estimated=(
            [
                {"v": estimated[d]["kcal"], "base": estimated[d]["base"], "detail": estimated[d]["detail"]}
                if d in estimated
                else None
                for d in win
            ]
            if estimated
            else None
        ),
        note=source_lead + est_note,
    )


def _add_calories_summary(
    window: _HealthWindow, acc: _HealthAccumulator, typical_resting: float, act7: float, act30: float | None
) -> None:
    """Add the active-calories point and KPI, and the 14-day calories chart (with estimates)."""
    delta_cal = (act7 / act30 - 1) * PERCENT if act30 else None
    acc.points.insert(
        min(2, len(acc.points)),
        AnalysisPoint(
            tone="info" if delta_cal is None else "bon" if delta_cal >= GOOD_DELTA_PCT else "info",
            title="Calories.",
            value=f"{delta_cal:+.0f} %" if delta_cal is not None else f"{_fmt_num(act7)} kcal",
            subtitle=(
                "de calories actives sur le mois d'avant" if delta_cal is not None else "actives par jour cette semaine"
            ),
            text=(
                f"{_fmt_num(act7)} kcal actives par jour cette semaine"
                + (f", {delta_cal:+.0f} % sur le mois d'avant" if delta_cal is not None else "")
                + "."
            ),
        ),
    )
    acc.kpis.insert(
        1,
        KpiItem(
            label="Calories actives, 7 jours",
            value=f"{_fmt_num(act7)} kcal",
            note=f"{_fmt_num(act30)} sur les 30 jours d'avant" if act30 else "par jour",
        ),
    )
    acc.charts.insert(1, _calories_chart(window, typical_resting))


def _add_calories_section(window: _HealthWindow, acc: _HealthAccumulator) -> None:
    """Add active calories point, KPI, live-today KPI, and 14-day estimated bar chart."""
    typical_resting = statistics.median(
        [j["energie_repos_kcal"] for j in window.days if (j.get("energie_repos_kcal") or 0) >= MIN_VALID_RESTING_KCAL]
        or [DEFAULT_RESTING_KCAL]
    )

    def full_watch(batch: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Keep the days where the watch was worn all day."""
        return [j for j in batch if not is_partial_watch(j, typical_resting)]

    act7 = _mean_field("energie_kcal", full_watch(window.week_days))
    act30 = _mean_field("energie_kcal", full_watch(window.prev_days))

    if act7:
        _add_calories_summary(window, acc, typical_resting, act7, act30)

    live_cal = next((j for j in window.data["jours"] if j["date"] == DAY_DATA["date"] and j.get("energie_kcal")), None)
    if live_cal:
        acc.kpis.insert(
            1,
            KpiItem(
                label="Calories aujourd'hui",
                value=f"{_fmt_num(live_cal['energie_kcal'])} kcal actives",
                note=f"relevé à {live_cal['releve_a']}" if live_cal.get("releve_a") else "journée en cours",
            ),
        )


def _add_pace_progression_chart(
    acc: _HealthAccumulator, runs: list[dict[str, Any]], weeks12: list[datetime.date]
) -> None:
    """Add the 12-week pace scatter when at least two runs of 2 km or more exist."""
    real_runs = [x for x in runs if x["distance_km"] >= 2 and x["date"] >= weeks12[0].isoformat()]
    if len(real_runs) < 2:
        return
    hist_map = {c["id"]: c for c in run_history()}
    acc.charts.append(
        PaceProgressionBlock(
            title="Progression de ton allure",
            subtitle="12 dernières semaines, en min/km",
            weeks=[d.isoformat() for d in weeks12],
            points=[
                [
                    x["date"],
                    round(x["duree_min"] * SECONDS_PER_MINUTE / x["distance_km"]),
                    x["distance_km"],
                    stops_s(hist_map[x["id"]]) if x.get("id") in hist_map else 0,
                    x.get("id") in hist_map and is_cut_short(hist_map[x["id"]]),
                ]
                for x in real_runs
            ],
            note=(
                "Allure en mouvement de chaque sortie de 2 km et plus. La courbe ne relie que celles "
                "courues d'une traite, moins de 10 % du temps à l'arrêt : les arrêts laissent le cœur "
                "redescendre et font une allure plus rapide que celle d'une sortie continue."
            ),
        )
    )


def _add_running_section(
    window: _HealthWindow,
    acc: _HealthAccumulator,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Add running volume, pace progression, and weekly distance charts. Returns `(runs, r4)`."""
    runs = [x for x in window.sessions if x["type"] == "Course" and x.get("distance_km")]
    if not runs:
        return [], []

    recent = _between(runs, window.today, RECENT_WINDOW_DAYS, -1)
    km_recent, latest_date = _add_run_summary_points(window, acc, runs, recent)
    monday = window.today - datetime.timedelta(days=window.today.weekday())
    weeks12 = [monday - datetime.timedelta(weeks=k) for k in range(LONG_WEEK_WINDOW - 1, -1, -1)]
    _add_pace_progression_chart(acc, runs, weeks12)
    acc.kpis.append(
        KpiItem(
            label="Course, 4 semaines",
            value=km_recent + " km",
            note=f"{len(recent)} sortie{'s' if len(recent) > 1 else ''}, dernière le {latest_date}",
        )
    )
    _add_weekly_distance_chart(acc, runs, weeks12)
    return runs, recent


def _append_unmatched_garmin_calendar(
    by_day: dict[str, list[CalendarDaySession]],
    sessions: list[dict[str, Any]],
    strength_extra: list[dict[str, Any]],
) -> None:
    """Append watch-only Garmin activities not present in Strava to the sessions calendar."""
    try:
        g_hist_path = store_path("garmin-historique.json")
        g_hist = (
            json.loads(g_hist_path.read_text(encoding="utf-8")).get("activites") or {} if g_hist_path.exists() else {}
        )
        unmatched_g = dedupe_sessions(
            sessions + strength_extra,
            garmin_extra_days()[0] + [dict(v, id=k) for k, v in g_hist.items() if v.get("type") == "strength_training"],
        )[1]
        for act in unmatched_g:
            if act.get("date"):
                by_day.setdefault(act["date"], []).append(
                    CalendarDaySession(
                        category=broad_category(act.get("type")),
                        label=_GARMIN_CALENDAR_NAMES.get(act.get("type"), "Activité")
                        + (
                            f" {_fmt_num(act['distance_km'], 1)} km"
                            if act.get("distance_km")
                            else f" {_fmt_num(act.get('duree_min') or 0)} min"
                        )
                        + " (montre)",
                        source="garmin",
                    )
                )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("forme : activités Garmin non ajoutées au calendrier, %s", exc)


def _strength_sessions_not_in(sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strength sessions up to today that Strava has not already reported."""
    known_ids = {x.get("id") for x in sessions if x.get("id")}
    return [
        {
            "id": s["id"],
            "date": s["date"],
            "heure": s["heure"],
            "type": "Musculation",
            "duree_min": s["duree_min"],
            "nom": s["nom"],
            "kcal": s.get("kcal"),
        }
        for s in strength_sessions()
        if s["id"] not in known_ids and s["date"] <= DAY_DATA["date"]
    ]


def _build_sessions_calendar(sessions: list[dict[str, Any]]) -> SessionsCalendarBlock:
    """Build the monthly workouts calendar block combining Strava, strength, Garmin extras, and agenda."""
    by_day: dict[str, list[CalendarDaySession]] = {}
    strength_extra = _strength_sessions_not_in(sessions)
    for s in strength_extra:
        by_day.setdefault(s["date"], []).append(_strength_calendar_entry(s))
    for item in merge_session_pieces(sessions):
        by_day.setdefault(item["date"], []).append(
            CalendarDaySession(
                category="cardio" if item["type"] == "Football" else _workout_category(item["type"]),
                label=_merged_session_label(item),
            )
        )

    kps_cal = kcal_per_session()
    _append_unmatched_garmin_calendar(by_day, sessions, strength_extra)

    for day, items in calendar_only_sessions(sessions).items():
        for item in items:
            by_day.setdefault(day, []).append(
                CalendarDaySession(
                    category=item["cat"],
                    label=item["titre"][:CALENDAR_LABEL_MAX_CHARS] + f" · {kps_cal[item['cat']]} kcal estimées",
                    source="agenda",
                )
            )

    activities = _strava_activity_items(sessions)
    return SessionsCalendarBlock(
        title="Tes séances",
        month_iso=DAY_DATA["date"][:ISO_MONTH_LENGTH],
        min_month_iso=min(by_day)[:ISO_MONTH_LENGTH] if by_day else DAY_DATA["date"][:ISO_MONTH_LENGTH],
        today_iso=DAY_DATA["date"],
        days=by_day,
        activities=activities,
    )


def _insert_fitness_index(blocks: list[dict[str, Any]], records_block: dict[str, Any] | None) -> None:
    """Insert the fitness index block right after records (or at the end), logging expected failures."""
    try:
        index_block = running_index_block()
        if index_block:
            pos = blocks.index(records_block) + 1 if records_block in blocks else len(blocks)
            blocks.insert(pos, index_block)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        logger.warning("forme : indice de forme non calculé, %s", exc)


def _insert_easy_hr(
    blocks: list[dict[str, Any]],
    activity_block: dict[str, Any] | None,
    program: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Insert the easy-pace HR block after the latest activity or weekly plan; return anchor block."""
    anchor = activity_block
    try:
        easy_hr_block = easy_hr.easy_heart_block(easy_hr.EFFORT_RECOVERY or {}, health_recovery.RECOVERY_DAY)
        if easy_hr_block:
            if activity_block in blocks:
                pos = blocks.index(activity_block) + 1
            elif program in blocks:
                pos = blocks.index(program) + 1
            else:
                pos = 1
            blocks.insert(pos, easy_hr_block)
            anchor = easy_hr_block
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        logger.warning("forme : cœur à allure facile non affiché, %s", exc)
    return anchor


def _post_run_position(blocks: list[dict[str, Any]], anchor: dict[str, Any]) -> int:
    """Where the run reading goes: above « Ta récupération » when it is the anchor, else below the anchor."""
    pos = blocks.index(anchor)
    return pos if anchor.get("type") == "coeur_facile" else pos + 1


def _insert_post_run_blocks(
    blocks: list[dict[str, Any]],
    run_block: dict[str, Any],
    activity_block: dict[str, Any] | None,
    anchor: dict[str, Any],
    sessions: list[dict[str, Any]],
) -> None:
    """Insert post-run analysis and recovery blocks after `anchor` (or attach recovery to easy-HR)."""
    try:
        pos = _post_run_position(blocks, anchor)
        is_other = bool(activity_block and activity_block.get("type") != "sortie")
        reading, recovery = run_reading(run_block, sessions), recovery_block(run_block["date"])
        decorate_run_reading(reading, run_block, recovery)
        if is_other:
            when_run = date_fr(datetime.date.fromisoformat(run_block["date"]))
            if reading:
                reading["sur_titre"] = f"Lecture de ta dernière course, {when_run}"
            if recovery:
                recovery["titre"] = f"Ta récupération après ta dernière course, {when_run}"
                recovery["sous_titre"] = f"Après ta dernière course, {when_run}"
        if recovery and anchor.get("type") == "coeur_facile":
            anchor["apres_sortie"], recovery = recovery, None
        blocks[pos:pos] = [x for x in (reading, recovery) if x]
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        logger.warning("forme : lecture de la sortie non calculée, %s", exc)


def _insert_fitness_overlays(
    blocks: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    kpis: list[Any],
) -> None:
    """Insert weekly workout plan, latest activity, records, fitness index, easy-pace HR, and post-run recovery."""
    program, prog_kpi = sport_program(sessions, _workout_category)
    if program:
        blocks.insert(1, program)
        kpis.insert(0, prog_kpi)
    run_block, records_block = run_summary_block(sessions), running_records_block(sessions)
    activity_block = activity_summary_block(sessions, run_block)
    if activity_block:
        blocks.insert(1, activity_block)
    if records_block:
        blocks.insert((2 if activity_block else 1) + (1 if program else 0) + 1, records_block)
    _insert_fitness_index(blocks, records_block)
    anchor = _insert_easy_hr(blocks, activity_block, program)
    if run_block and anchor in blocks:
        assert anchor is not None
        _insert_post_run_blocks(blocks, run_block, activity_block, anchor, sessions)


def program_alone_theme() -> dict[str, Any] | None:
    """The Forme tab of who follows a week of sessions without anything that measures their days."""
    program, _ = sport_program([], _workout_category)
    return Theme(id="forme", title=TITLES.get("forme", "Forme"), blocks=[program]).to_dict() if program else None


def build_health_theme() -> dict[str, Any] | None:
    """Build combined Health & Fitness theme prior to splitting into Santé and Forme tabs."""
    path = store_path("sante.json")
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"jours": []}
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    days = [j for j in data["jours"] if j["date"] < DAY_DATA["date"]]
    sessions = [x for x in data.get("seances", []) if x["date"] <= DAY_DATA["date"]]
    if not days:
        return None

    partials = [j for j in _between(days, today, DAYS_PER_WEEK, 0) if _is_partial_shortcut(j)]
    complete_days = [j for j in days if not _is_partial_shortcut(j)]
    window = _HealthWindow(
        data=data,
        days=days,
        week_days=_between(complete_days, today, DAYS_PER_WEEK, 0),
        prev_days=_between(complete_days, today, PREVIOUS_MONTH_END_DAYS, DAYS_PER_WEEK),
        sessions=sessions,
        today=today,
    )
    acc = _HealthAccumulator()

    steps7 = _add_steps_section(window, partials, acc)
    _add_calories_section(window, acc)
    runs, r4 = _add_running_section(window, acc)
    _add_workouts_section(window, acc)
    _add_sleep_hr_weight_sections(window, acc)

    if (today - datetime.date.fromisoformat(days[-1]["date"])).days >= 2:
        INCIDENTS.append(
            (
                "sante",
                f"Dernier relevé Garmin complet le {date_fr(days[-1]['date'])}, rien depuis : "
                "synchronisation de la montre ou collecte-garmin.py à vérifier",
            )
        )
    _add_live_steps_kpi(acc, data)

    title = _theme_title(runs, r4, steps7)

    blocks: list[Any] = [AnalysisBlock(eyebrow="Lecture de la forme", title=title, points=acc.points)]
    if sessions:
        blocks.append(_build_sessions_calendar(sessions))
    hr_block = _build_daily_hr_block(data, sessions, today, acc.points)
    if hr_block:
        blocks.append(hr_block)
    blocks += [TwoColumnBlock(acc.charts[i : i + 2]) for i in range(0, len(acc.charts), 2)]

    # Serialize model blocks before overlay helpers inspect block dicts directly.
    blocks = serialize(blocks)
    _insert_fitness_overlays(blocks, sessions, acc.kpis)
    blocks.append(KpiBlock(items=acc.kpis).to_dict())
    blocks.append(_build_source_note(data).to_dict())
    return Theme(id="sante", title=TITLES["sante"], blocks=blocks).to_dict()
