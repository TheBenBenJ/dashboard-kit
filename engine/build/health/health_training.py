"""Training sections of the Santé reading: running summary points, weekly distance and effort charts, workouts.

They read no store: `build/health/theme_health.py` reads the sessions (the tests patch the readers there) and passes
them in through `_HealthWindow`.
"""

from __future__ import annotations

import datetime
from typing import Any

from build.budget.finances import DATA_COLORS
from build.context import date_fr
from build.health.health_window import (
    DAYS_PER_WEEK,
    _between,
    _fmt_mmss,
    _fmt_num,
    _HealthAccumulator,
    _HealthWindow,
    _workout_category,
)
from core.models import AnalysisPoint, BarsBlock, BarSeries, ChartSegment, DonutBlock, KpiItem

MAX_TOP_TYPES = 4  # session types listed in the theme's summary
SHORT_WEEK_WINDOW = 8  # weeks in the short trend window
RECENT_WINDOW_DAYS = 28  # "last 4 weeks" window of the reading points
LONG_RUN_WINDOW_DAYS = 42  # window of the pace-progression point (6 weeks)
LONG_RUN_KM = 3  # runs from this distance count for the pace progression
MIN_LONG_RUNS = 3
WEEKLY_TRAINING_TARGET_MIN = 150  # weekly minutes of training used as the reference mark


def _sum_km(batch: list[dict[str, Any]]) -> float:
    return sum(x["distance_km"] for x in batch)


def _add_run_summary_points(
    window: _HealthWindow, acc: _HealthAccumulator, runs: list[dict[str, Any]], recent: list[dict[str, Any]]
) -> tuple[str, str]:
    """Add the 'Course.' and 'Allure.' points. Returns `(km_recent, latest_date)` for the KPI."""
    previous = _between(runs, window.today, 2 * RECENT_WINDOW_DAYS, RECENT_WINDOW_DAYS)
    latest_run = runs[-1]
    pace = latest_run["duree_min"] / latest_run["distance_km"]
    latest_km = _fmt_num(latest_run["distance_km"], 1)
    latest_date = date_fr(latest_run["date"])
    km_recent, km_previous = _fmt_num(_sum_km(recent), 1), _fmt_num(_sum_km(previous), 1)

    acc.points.append(
        AnalysisPoint(
            tone="bon" if _sum_km(recent) > _sum_km(previous) else "info",
            title="Course.",
            brand="Strava",
            value=f"{latest_km} km",
            subtitle=f"dernière sortie, le {latest_date} · {km_previous} km les 4 semaines d'avant",
            text=(
                f"{km_recent} km en 4 semaines ({km_previous} km avant). "
                f"Dernière : {latest_km} km à {_fmt_mmss(pace)}/km le {latest_date.rstrip('.')}."
            ),
        )
    )
    long_runs = [x for x in _between(runs, window.today, LONG_RUN_WINDOW_DAYS, -1) if x["distance_km"] >= LONG_RUN_KM]
    if len(long_runs) >= MIN_LONG_RUNS:
        p_start = long_runs[0]["duree_min"] / long_runs[0]["distance_km"]
        p_end = long_runs[-1]["duree_min"] / long_runs[-1]["distance_km"]
        start_date = date_fr(long_runs[0]["date"])
        acc.points.append(
            AnalysisPoint(
                tone="bon" if p_end < p_start else "info",
                title="Allure.",
                value=f"{_fmt_mmss(p_end)}/km",
                subtitle=f"contre {_fmt_mmss(p_start)} le {start_date}, sur 3 km et plus",
                text=(
                    f"De {_fmt_mmss(p_start)} à {_fmt_mmss(p_end)}/km sur les sorties de 3 km et plus "
                    f"depuis le {start_date}."
                ),
            )
        )
    return km_recent, latest_date


def _week_tooltip(batch: list[dict[str, Any]]) -> str:
    if not batch:
        return ""
    dist = sum(x["distance_km"] for x in batch)
    dur = sum(x.get("duree_min") or 0 for x in batch)
    return (
        f"{len(batch)} sortie{'s' if len(batch) > 1 else ''} : "
        + " + ".join(_fmt_num(x["distance_km"], 1) for x in batch)
        + " km"
        + (f", allure moyenne {_fmt_mmss(dur / dist)} au km" if dist and dur else "")
    )


def _add_weekly_distance_chart(
    acc: _HealthAccumulator, runs: list[dict[str, Any]], weeks12: list[datetime.date]
) -> None:
    """Add the 12-week bar chart of distance run per week."""
    by_week = {
        d: [x for x in runs if d.isoformat() <= x["date"] < (d + datetime.timedelta(days=DAYS_PER_WEEK)).isoformat()]
        for d in weeks12
    }
    acc.charts.append(
        BarsBlock(
            title="Distance courue par semaine",
            subtitle="12 dernières semaines, en km",
            unit="km",
            categories=[d.strftime("%d/%m") for d in weeks12],
            missing=[i for i, d in enumerate(weeks12) if not by_week[d]],
            missing_label="pas de sortie",
            series=[
                BarSeries(
                    "Distance",
                    DATA_COLORS["distance"],
                    [round(sum(x["distance_km"] for x in by_week[d]), 1) for d in weeks12],
                )
            ],
            infos=[_week_tooltip(by_week[d]) for d in weeks12],
        )
    )


def _weekly_effort_chart(window: _HealthWindow) -> BarsBlock:
    """Bar chart of Strava relative effort summed over the last 8 weeks."""
    monday = window.today - datetime.timedelta(days=window.today.weekday())
    weeks8 = [monday - datetime.timedelta(weeks=k) for k in range(SHORT_WEEK_WINDOW - 1, -1, -1)]
    load_vals = [
        sum(
            x.get("effort") or 0
            for x in window.sessions
            if d.isoformat() <= x["date"] < (d + datetime.timedelta(days=DAYS_PER_WEEK)).isoformat()
        )
        for d in weeks8
    ]
    return BarsBlock(
        title="Charge d'entraînement par semaine",
        subtitle="Effort relatif Strava cumulé, étiquette : lundi de la semaine",
        unit="points",
        categories=[d.strftime("%d/%m") for d in weeks8],
        series=[BarSeries("Effort relatif", DATA_COLORS["charge"], load_vals)],
    )


def _workout_types_donut(top_types: list[tuple[str, int]], total: int) -> DonutBlock:
    """Donut of the workout types of the last 4 weeks."""
    return DonutBlock(
        title="Tes séances des 4 dernières semaines",
        subtitle="4 semaines, par type",
        unit="",
        center=str(total),
        center_sub="séances",
        segments=[
            ChartSegment(
                t,
                n,
                "rk-sc-muscu"
                if _workout_category(t) == "muscu"
                else "rk-sc-cardio"
                if t == "Course"
                else "rk-sc-cardio-doux",
            )
            for t, n in top_types
        ],
    )


def _add_workouts_section(window: _HealthWindow, acc: _HealthAccumulator) -> None:
    """Add 7-day workout duration, weekly relative effort, and 4-week workout-type donut."""
    recent_workouts = _between(window.sessions, window.today, RECENT_WINDOW_DAYS, -1)
    if not recent_workouts:
        return
    by_type: dict[str, int] = {}
    for item in recent_workouts:
        by_type[item["type"]] = by_type.get(item["type"], 0) + 1
    week_sessions = _between(window.sessions, window.today, DAYS_PER_WEEK, -1)
    dur7 = sum(x["duree_min"] for x in week_sessions)

    acc.points.append(
        AnalysisPoint(
            tone="bon" if dur7 >= WEEKLY_TRAINING_TARGET_MIN else "info",
            title="Cette semaine.",
            value=f"{_fmt_num(dur7)} min",
            subtitle="d'entraînement sur 7 jours",
            text=f"{_fmt_num(dur7)} min d'entraînement sur 7 jours (repère : 150).",
        )
    )
    plural = "s" if len(week_sessions) > 1 else ""
    acc.kpis.append(
        KpiItem(
            label="Entraînement, 7 jours",
            value=_fmt_num(dur7) + " min",
            note=f"{len(week_sessions)} séance{plural} enregistrée{plural}",
        )
    )
    if any(x.get("effort") for x in window.sessions):
        acc.charts.append(_weekly_effort_chart(window))
    top_types = sorted(by_type.items(), key=lambda kv: -kv[1])[:MAX_TOP_TYPES]
    if len(top_types) > 1:
        acc.charts.append(_workout_types_donut(top_types, len(recent_workouts)))
