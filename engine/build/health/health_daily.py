"""Daily sections of the Santé reading: steps, sleep, resting heart rate, weight and the live Garmin values.

They read no store: `build_health_theme` in `build/health/theme_health.py` reads the health data (the tests patch
the readers there) and passes it in through `_HealthWindow`.
"""

from __future__ import annotations

import datetime
from typing import Any

from build.budget.finances import DATA_COLORS
from build.context import date_fr
from build.formatters import DAY_OF_MONTH_SLICE, ISO_SHORT_YEAR_SLICE, PERCENT
from build.health.health_window import (
    _between,
    _days_ago,
    _fmt_hours_min,
    _fmt_num,
    _HealthAccumulator,
    _HealthWindow,
    _mean_field,
)
from core.models import AnalysisPoint, BarsBlock, BarSeries, KpiItem, LinesBlock, LineSeries

MIN_TREND_POINTS = 3  # a trend needs at least this many points
FORTNIGHT_DAYS = 14  # days in the two-week window
FC_REPOS_LOOKBACK_DAYS = 60  # resting heart rate history used for the trend
CHART_DAYS = 14  # length of the daily bar charts
PHONE_ONLY_DAYS = 3  # phone-only step days from which the weekly count is flagged as under-counted
GOOD_DELTA_PCT = 5  # week-over-month increase (%) that turns a point green
SHORT_SLEEP_HOURS = 6.5  # average sleep under this raises the sleep alert
SLEEP_NOTE_MIN_NIGHTS = 20  # nights of data after which the sleep point is always shown
SLEEP_WINDOW_DAYS = 30
SLEEP_SCORE_GOOD = 75
SLEEP_SCORE_FAIR = 60
RESTING_HR_SHIFT_BPM = 3  # week-vs-month resting heart-rate gap worth a point
WEIGHT_STALE_DAYS = 7  # a weigh-in older than this is shown with its age


def _add_steps_chart(window: _HealthWindow, acc: _HealthAccumulator) -> None:
    """Add the 14-day steps bar chart, marking days without a reading."""
    by_date = {j["date"]: j for j in window.days}
    win14 = [_days_ago(window.today, n) for n in range(CHART_DAYS, 0, -1)]
    missing = [d for d in win14 if not by_date.get(d, {}).get("pas")]
    acc.charts.append(
        BarsBlock(
            title="Pas par jour",
            subtitle="14 derniers jours" + (f", {len(missing)} sans relevé" if missing else ""),
            unit="pas",
            categories=[d[DAY_OF_MONTH_SLICE] for d in win14],
            missing=[i for i, d in enumerate(win14) if d in missing],
            series=[BarSeries("Pas", DATA_COLORS["pas"], [by_date.get(d, {}).get("pas") or 0 for d in win14])],
        )
    )


def _add_steps_section(
    window: _HealthWindow,
    partials: list[dict[str, Any]],
    acc: _HealthAccumulator,
) -> float | None:
    """Add 7-day steps reading point, KPI, and 14-day bar chart. Returns `steps7`."""
    steps7, steps30 = _mean_field("pas", window.week_days), _mean_field("pas", window.prev_days)
    if not steps7:
        return None
    tone, delta_pct = "info", 0.0
    if steps30:
        delta_pct = (steps7 / steps30 - 1) * PERCENT
        tone = "bon" if delta_pct >= GOOD_DELTA_PCT else "info"
    phone_days = sum(1 for j in window.week_days if j.get("appareil_pas") == "téléphone")
    has_bias = phone_days >= PHONE_ONLY_DAYS and steps30 and steps7 < steps30
    delta_sub = (
        (f", {delta_pct:+.0f} % sur le mois d'avant" if abs(delta_pct) >= 1 else ", stable sur le mois d'avant")
        if steps30
        else ""
    )
    acc.points.append(
        AnalysisPoint(
            tone="info" if has_bias else tone,
            title="Pas.",
            value=_fmt_num(steps7),
            subtitle=(
                "pas par jour cette semaine"
                + delta_sub
                + (" · téléphone seul plusieurs jours, sous-compté" if has_bias else "")
            ),
            text=(
                f"{_fmt_num(steps7)} par jour cette semaine, {delta_pct:+.0f} % par rapport au mois d'avant."
                if steps30
                else f"{_fmt_num(steps7)} par jour en moyenne sur {len(window.week_days)} jours."
            )
            + (" Téléphone seul plusieurs jours : sous-compté." if has_bias else "")
            + (
                f" Le {date_fr(partials[-1]['date'])} relevé à {partials[-1]['releve_a']} seulement, hors moyenne."
                if partials
                else ""
            ),
        )
    )
    acc.kpis.append(
        KpiItem(
            label="Pas, moyenne 7 jours",
            value=_fmt_num(steps7),
            note=f"{_fmt_num(steps30)} sur les 30 jours d'avant" if steps30 else "premiers relevés",
        )
    )
    _add_steps_chart(window, acc)
    return steps7


def _add_sleep_section(window: _HealthWindow, acc: _HealthAccumulator) -> None:
    """Add 30-night sleep average point, KPI, and 14-night duration bar chart."""
    nights = [j for j in _between(window.days, window.today, SLEEP_WINDOW_DAYS, -1) if j.get("sommeil_h")]
    if not nights:
        return
    avg_sleep = _mean_field("sommeil_h", nights)
    assert avg_sleep is not None
    if avg_sleep < SHORT_SLEEP_HOURS or len(nights) >= SLEEP_NOTE_MIN_NIGHTS:
        acc.points.append(
            AnalysisPoint(
                tone="alerte" if avg_sleep < SHORT_SLEEP_HOURS else "info",
                title="Sommeil.",
                value=_fmt_hours_min(avg_sleep),
                subtitle=f"par nuit sur {len(nights)} nuits suivies",
                text=f"{_fmt_hours_min(avg_sleep)} par nuit sur {len(nights)} nuits suivies.",
            )
        )
    acc.kpis.append(KpiItem("Sommeil moyen", _fmt_hours_min(avg_sleep), f"{len(nights)} nuits suivies sur 30"))
    win_n = [_days_ago(window.today, n) for n in range(FORTNIGHT_DAYS - 1, -1, -1)]
    by_night = {j["date"]: j for j in nights}
    no_sleep = [i for i, d in enumerate(win_n) if d not in by_night]
    acc.charts.append(
        BarsBlock(
            title="Durée de sommeil",
            subtitle="14 dernières nuits, en heures" + (f", {len(no_sleep)} sans relevé" if no_sleep else ""),
            unit="h",
            categories=[d[DAY_OF_MONTH_SLICE] for d in win_n],
            missing=no_sleep,
            series=[
                BarSeries(
                    "Sommeil",
                    DATA_COLORS["sommeil"],
                    [round(by_night[d]["sommeil_h"], 1) if d in by_night else 0 for d in win_n],
                ),
                BarSeries(
                    "dont profond",
                    DATA_COLORS["sommeil-fonce"],
                    [round(by_night[d].get("sommeil_profond_h") or 0, 1) if d in by_night else 0 for d in win_n],
                ),
            ],
        )
    )


def _add_resting_hr_section(window: _HealthWindow, acc: _HealthAccumulator) -> None:
    """Add the resting heart rate point (week vs the month before), its KPI and its 60-day trend."""
    rhr7, rhr30 = _mean_field("fc_repos", window.week_days), _mean_field("fc_repos", window.prev_days)
    if rhr7:
        if rhr30 and abs(rhr7 - rhr30) >= RESTING_HR_SHIFT_BPM:
            acc.points.append(
                AnalysisPoint(
                    tone="info",
                    title="Cœur au repos.",
                    value=f"{_fmt_num(rhr7)} bpm",
                    subtitle=f"{rhr7 - rhr30:+.0f} sur le mois d'avant",
                    text=f"{_fmt_num(rhr7)} bpm, {rhr7 - rhr30:+.0f} par rapport au mois d'avant.",
                )
            )
        acc.kpis.append(KpiItem("FC au repos", _fmt_num(rhr7) + " bpm", "moyenne 7 jours"))
        series = [
            [j["date"], j["fc_repos"]]
            for j in _between(window.days, window.today, FC_REPOS_LOOKBACK_DAYS, -1)
            if j.get("fc_repos")
        ]
        if len(series) >= MIN_TREND_POINTS:
            acc.charts.append(
                LinesBlock(
                    title="Fréquence cardiaque au repos",
                    subtitle=f"{len(series)} relevés sur 60 jours, en battements par minute",
                    series=[LineSeries("bpm", DATA_COLORS["coeur"], series)],
                    day_axis=True,
                )
            )


def _add_weight_section(window: _HealthWindow, acc: _HealthAccumulator) -> None:
    """Add the latest weigh-in point (when recent) and KPI, with the change since the one before."""
    weights = [j for j in window.data["jours"] if j.get("poids_kg")]
    if not weights:
        return
    age_days = (window.today - datetime.date.fromisoformat(weights[-1]["date"])).days
    if age_days <= WEIGHT_STALE_DAYS:
        delta_w = (
            f"{weights[-1]['poids_kg'] - weights[-2]['poids_kg']:+.1f}".replace(".", ",") if len(weights) > 1 else ""
        )
        acc.points.append(
            AnalysisPoint(
                tone="info",
                title="Poids.",
                value=f"{_fmt_num(weights[-1]['poids_kg'], 1)} kg",
                subtitle=f"le {date_fr(weights[-1]['date'])}"
                + (f", {delta_w} kg depuis le {date_fr(weights[-2]['date'])}" if len(weights) > 1 else ""),
                text=f"{_fmt_num(weights[-1]['poids_kg'], 1)} kg le {date_fr(weights[-1]['date'])}"
                + (
                    f", {delta_w} kg depuis le {date_fr(weights[-2]['date'])}/"
                    f"{weights[-2]['date'][ISO_SHORT_YEAR_SLICE]}."
                    if len(weights) > 1
                    else "."
                ),
            )
        )
    acc.kpis.append(
        KpiItem(
            label="Poids",
            value=_fmt_num(weights[-1]["poids_kg"], 1) + " kg",
            note=f"pesée du {date_fr(weights[-1]['date'])}"
            + (f", il y a {age_days} jours" if age_days > WEIGHT_STALE_DAYS else ""),
        )
    )


def _add_garmin_live_section(window: _HealthWindow, acc: _HealthAccumulator) -> None:
    """Prepend live Garmin Body Battery KPI and latest-night sleep point when direct Garmin days exist."""
    garmin_days = [j for j in window.data["jours"] if j.get("appareil_pas") == "garmin direct"]
    if not garmin_days:
        return
    latest_g = next((j for j in reversed(garmin_days) if j.get("body_battery_actuel") is not None), garmin_days[-1])
    if latest_g.get("body_battery_actuel") is not None:
        bb_min, bb_max = latest_g.get("body_battery_min", "?"), latest_g.get("body_battery_max", "?")
        stress_part = f", stress moyen {latest_g['stress_moyen']}" if latest_g.get("stress_moyen") else ""
        acc.kpis.insert(
            0,
            KpiItem(
                label="Body Battery",
                value=f"{latest_g['body_battery_actuel']}",
                note=f"entre {bb_min} et {bb_max} aujourd'hui{stress_part}",
            ),
        )
    latest_night = next((j for j in reversed(garmin_days) if j.get("score_sommeil") or j.get("sommeil_h")), None)
    if not latest_night:
        return
    score = latest_night.get("score_sommeil") or 0
    has_times = bool(latest_night.get("coucher") and latest_night.get("lever"))
    acc.points.insert(
        0,
        AnalysisPoint(
            tone="bon" if score >= SLEEP_SCORE_GOOD else "info" if score >= SLEEP_SCORE_FAIR else "alerte",
            title="Nuit.",
            brand="Garmin",
            value=_fmt_hours_min(latest_night["sommeil_h"]),
            subtitle=" · ".join(
                x
                for x in (
                    f"score {latest_night['score_sommeil']}" if latest_night.get("score_sommeil") else None,
                    f"{_fmt_hours_min(latest_night['sommeil_profond_h'])} de profond"
                    if latest_night.get("sommeil_profond_h")
                    else None,
                    f"{date_fr(latest_night['coucher'])} à {date_fr(latest_night['lever'])}" if has_times else None,
                )
                if x
            ),
            text=f"{_fmt_hours_min(latest_night['sommeil_h'])} de sommeil"
            + (f", score {latest_night['score_sommeil']}" if latest_night.get("score_sommeil") else "")
            + (
                f", dont {_fmt_hours_min(latest_night['sommeil_profond_h'])} de profond"
                if latest_night.get("sommeil_profond_h")
                else ""
            )
            + (
                f" ; couché à {date_fr(latest_night['coucher'])}, levé à {date_fr(latest_night['lever'])}"
                if has_times
                else ""
            )
            + ".",
        ),
    )


def _add_sleep_hr_weight_sections(window: _HealthWindow, acc: _HealthAccumulator) -> None:
    """Add sleep duration, resting heart rate, weight, and live Garmin Body Battery / latest night."""
    _add_sleep_section(window, acc)
    _add_resting_hr_section(window, acc)
    _add_weight_section(window, acc)
    _add_garmin_live_section(window, acc)
