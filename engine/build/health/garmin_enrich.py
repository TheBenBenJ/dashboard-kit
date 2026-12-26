"""Direct Garmin Connect enrichment for Santé and Forme tabs (Body Battery, sleep, HRV, VO2max)."""

from __future__ import annotations

import datetime
import json
import logging
from typing import Any, cast

from build.budget.finances import DATA_COLORS
from build.context import DAY_DATA, date_fr
from build.formatters import DAY_OF_MONTH_SLICE, HH_MM_HOUR_SLICE, HH_MM_MINUTE_SLICE
from build.health import recovery as health_recovery
from build.health.energy import monthly_energy_spend
from build.health.wire_models import FitnessKpi, GarminReadingPoint, SleepStagesChart
from core.dates_fr import duration_fr
from core.models import (
    AnalysisBlock,
    AnalysisPoint,
    BarsBlock,
    BarSeries,
    KpiBlock,
    KpiItem,
    LineBlock,
    LinesBlock,
    LineSeries,
    TwoColumnBlock,
)
from core.paths import store_path

HOURS_PER_DAY = 24
INTENSE_WEEKS_SHOWN = 6  # weeks in the intensity minutes bar chart

logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600
MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 1440
DAYS_PER_WEEK = 7
CHART_DAYS = 14  # length of the daily charts
HRV_CHART_DAYS = 30
LATE_BEDTIME_FROM_HOUR = 18  # bedtimes before this hour belong to the next calendar day
DEFAULT_SLEEP_SCORE = 70  # assumed score when Garmin gives none
SLEEP_SCORE_FOR_GOOD_RESERVE = 65
REGULARITY_POINT_RANK = 3  # position of the bedtime-regularity point among the reading points
MAX_READING_POINTS = 4
_BB_GOOD = 60
_BB_MEDIUM = 35
_STRESS_CALM_MAX = 25
_STRESS_MODERATE_MAX = 50
STRESS_ALERT_FROM = 50  # daily average from which the stress point turns to an alert
_BEDTIME_MIN_NIGHTS = 5
_BEDTIME_TRIM_NIGHTS = 7
_BEDTIME_REGULAR_SPREAD = 60
_BEDTIME_MODERATE_SPREAD = 120
_HRV_MIN_NIGHTS = 5
_INTENSE_MIN_WEEKS = 3
_SLEEP_SCORE_MIN_NIGHTS = 5
_SHARED_CHART_TITLES = (
    "Calories brûlées par jour",
    "Minutes intensives par semaine",
    "Dépense d'activité moyenne par mois",
)


def _fmt_hours_min(hours: float) -> str:
    """Format fractional hours as French `H h MM`."""
    return duration_fr(hours * SECONDS_PER_HOUR)


def _fmt_duration_sec(sec: int | None) -> str | None:
    """Format a race prediction duration in seconds as `H h MM` or `M min SS`."""
    if not sec:
        return None
    return duration_fr(sec, precise=True)


def _lowercase_first(text: str) -> str:
    """Return `text` with its first character lowercased."""
    return text[:1].lower() + text[1:]


def _wrap_duo(blocks: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return a two-column wrapper for two blocks, the single block for one, or None if empty."""
    if not blocks:
        return None
    return TwoColumnBlock(blocks).to_dict() if len(blocks) == 2 else blocks[0]


def _body_battery_point(today_g: dict[str, Any]) -> dict[str, Any] | None:
    """Build the Body Battery analysis point for today if available."""
    bb = today_g.get("body_battery_actuel")
    if bb is None:
        return None
    bb_min = today_g.get("body_battery_min", "?")
    bb_max = today_g.get("body_battery_max", "?")
    if bb >= _BB_GOOD:
        tone, suffix = "bon", " : bonne réserve"
    elif bb >= _BB_MEDIUM:
        tone, suffix = "info", " : réserve moyenne"
    else:
        tone, suffix = "alerte", " : réserve basse, privilégie la récupération"
    return GarminReadingPoint(
        tone=tone,
        title="Body Battery.",
        brand="Garmin",
        value=f"{bb_min} à {bb_max}",
        subtitle=f"aujourd'hui{suffix}",
        text=f"{bb} maintenant, entre {bb_min} et {bb_max} aujourd'hui{suffix}.",
    ).to_dict()


def _hrv_point(today_g: dict[str, Any]) -> dict[str, Any] | None:
    """Build the nightly HRV analysis point if available."""
    hrv = today_g.get("hrv_nuit")
    if not hrv:
        return None
    low, high = today_g.get("hrv_bas"), today_g.get("hrv_haut")
    in_range = bool(low and high and low <= hrv <= high)
    below_range = bool(low and hrv < low)
    if in_range:
        tone = "bon"
        sub_suffix = f", dans ta plage habituelle ({low} à {high} ms)"
        txt_suffix = f", dans ta plage habituelle ({low} à {high} ms)."
    elif below_range:
        tone = "alerte"
        sub_suffix = f", sous ta plage habituelle ({low} à {high} ms)"
        txt_suffix = f", sous ta plage habituelle ({low} à {high} ms) : signe de fatigue ou de stress."
    else:
        tone = "info"
        sub_suffix = ""
        txt_suffix = "."
    baseline_note = (
        " Garmin construit encore ta référence, quelques semaines de port la nuit."
        if today_g.get("hrv_statut") in (None, "NONE")
        else ""
    )
    return AnalysisPoint(
        tone=tone,
        title="Variabilité cardiaque.",
        value=f"{hrv} ms",
        subtitle=f"cette nuit{sub_suffix}",
        text=f"{hrv} ms cette nuit{txt_suffix}{baseline_note}",
    ).to_dict()


def _stress_point(today_g: dict[str, Any]) -> dict[str, Any] | None:
    """Build the daily stress analysis point if available."""
    stress = today_g.get("stress_moyen")
    if stress is None:
        return None
    level = "calme" if stress <= _STRESS_CALM_MAX else "modéré" if stress <= _STRESS_MODERATE_MAX else "élevé"
    return AnalysisPoint(
        tone="info" if stress < STRESS_ALERT_FROM else "alerte",
        title="Stress.",
        value=f"{stress} / 100",
        subtitle=f"moyenne du jour : {level}",
        text=f"Moyenne {stress} sur 100 aujourd'hui : {level}.",
    ).to_dict()


def _night_respiration_point(today_g: dict[str, Any]) -> dict[str, Any] | None:
    """Build the SpO2 / nocturnal respiration analysis point if either metric is present."""
    spo2 = today_g.get("spo2_moy")
    resp = today_g.get("resp_sommeil")
    if not spo2 and not resp:
        return None
    parts = []
    if spo2:
        parts.append(f"Oxygène sanguin moyen {round(spo2)} %, minimum {today_g.get('spo2_min')} %")
    if resp:
        parts.append(f"respiration {round(resp)} par minute pendant le sommeil")
    return AnalysisPoint(tone="info", title="Nuit, respiration.", text=" ; ".join(parts) + ".").to_dict()


def _bedtime_to_minutes(hhmm: str) -> int:
    """Convert `HH:MM` bedtime to minutes since 00:00, wrapping early-morning hours past 24:00."""
    hour, minute = int(hhmm[HH_MM_HOUR_SLICE]), int(hhmm[HH_MM_MINUTE_SLICE])
    return hour * MINUTES_PER_HOUR + minute + (MINUTES_PER_DAY if hour < LATE_BEDTIME_FROM_HOUR else 0)


def _format_bedtime_minutes(total_minutes: int) -> str:
    """Format wrapped bedtime minutes back as French `H h MM`."""
    return date_fr(f"{(total_minutes // MINUTES_PER_HOUR) % HOURS_PER_DAY}:{total_minutes % MINUTES_PER_HOUR:02d}")


def _bedtime_regularity_point(days_by_date: dict[str, Any], win14: list[str]) -> dict[str, Any] | None:
    """Build the 14-night bedtime regularity point when at least 5 nights have bedtime data."""
    bedtimes = [days_by_date[d]["coucher"] for d in win14 if days_by_date.get(d, {}).get("coucher")]
    if len(bedtimes) < _BEDTIME_MIN_NIGHTS:
        return None
    vals = sorted(_bedtime_to_minutes(hm) for hm in bedtimes)
    lo_bed, hi_bed = (vals[1], vals[-2]) if len(vals) >= _BEDTIME_TRIM_NIGHTS else (vals[0], vals[-1])
    spread = hi_bed - lo_bed
    if spread <= _BEDTIME_REGULAR_SPREAD:
        tone, sub_tail, txt_tail = "bon", " : régulier", " : horaires réguliers."
    elif spread <= _BEDTIME_MODERATE_SPREAD:
        tone, sub_tail, txt_tail = "info", " : un peu irrégulier", " : un peu irréguliers."
    else:
        tone, sub_tail, txt_tail = "alerte", " : très variable", " : très variables, le sommeil en pâtit souvent."
    lo_str, hi_str = _format_bedtime_minutes(lo_bed), _format_bedtime_minutes(hi_bed)
    return AnalysisPoint(
        tone=tone,
        title="Régularité.",
        value=f"{lo_str} à {hi_str}",
        subtitle=f"coucher sur {len(vals)} nuits{sub_tail}",
        text=f"Couché en général entre {lo_str} et {hi_str} sur {len(vals)} nuits{txt_tail}",
    ).to_dict()


def _build_recovery_analysis_block(
    today_g: dict[str, Any],
    days_by_date: dict[str, Any],
    win14: list[str],
) -> dict[str, Any] | None:
    """Assemble the 'Récupération' analysis block with up to 4 points."""
    pts = [
        pt
        for pt in (
            _body_battery_point(today_g),
            _hrv_point(today_g),
            _stress_point(today_g),
            _night_respiration_point(today_g),
        )
        if pt is not None
    ]
    regularity = _bedtime_regularity_point(days_by_date, win14)
    if regularity is not None:
        pts.insert(min(REGULARITY_POINT_RANK, len(pts)), regularity)
    if not pts:
        return None
    bb = today_g.get("body_battery_actuel")
    sleep_score = today_g.get("score_sommeil")
    title = (
        f"{bb} de Body Battery" + (f", nuit notée {sleep_score}" if sleep_score else "")
        if bb is not None
        else "Ta récupération"
    )
    return AnalysisBlock(eyebrow="Récupération", title=title, points=pts[:MAX_READING_POINTS]).to_dict()


def _week_intense_minutes(days_by_date: dict[str, Any], monday: datetime.date) -> list[int]:
    """Intensive minutes of each reported day of the week starting `monday`."""
    return [
        days_by_date[d].get("minutes_intenses")
        for d in ((monday + datetime.timedelta(days=i)).isoformat() for i in range(DAYS_PER_WEEK))
        if d in days_by_date and days_by_date[d].get("minutes_intenses") is not None
    ]


def _latest_sleep_need_min(days_by_date: dict[str, Any]) -> int | None:
    """Most recent sleep need reported by Garmin, in minutes."""
    return next(
        (
            days_by_date[d].get("besoin_sommeil_min")
            for d in sorted(days_by_date, reverse=True)
            if days_by_date[d].get("besoin_sommeil_min")
        ),
        None,
    )


def _build_health_kpis(
    today_g: dict[str, Any],
    days_by_date: dict[str, Any],
    monday: datetime.date,
) -> list[dict[str, Any]]:
    """Build the Garmin recovery KPI strip for the Santé tab."""
    kpis: list[KpiItem] = []
    if today_g.get("hrv_nuit"):
        kpis.append(
            KpiItem(
                label="Variabilité cardiaque",
                value=f"{today_g['hrv_nuit']} ms",
                note=f"plage {today_g.get('hrv_bas', '?')} à {today_g.get('hrv_haut', '?')} ms"
                if today_g.get("hrv_bas")
                else "cette nuit",
            )
        )
    if today_g.get("spo2_moy"):
        kpis.append(
            KpiItem(
                label="Oxygène sanguin",
                value=f"{round(today_g['spo2_moy'])} %",
                note=f"minimum {today_g.get('spo2_min')} % cette nuit",
            )
        )
    if today_g.get("resp_sommeil"):
        kpis.append(
            KpiItem(label="Respiration", value=f"{round(today_g['resp_sommeil'])} /min", note="pendant le sommeil")
        )
    if today_g.get("score_sommeil"):
        bedtime = today_g.get("coucher")
        kpis.append(
            KpiItem(
                label="Score de sommeil",
                value=str(today_g["score_sommeil"]),
                note=_fmt_hours_min(today_g["sommeil_h"]) + (f", couché à {date_fr(bedtime)}" if bedtime else ""),
            )
        )
    week_intense = _week_intense_minutes(days_by_date, monday)
    if week_intense:
        kpis.append(KpiItem(label="Minutes intensives", value=f"{sum(week_intense)} min", note="cette semaine"))
    sleep_need = _latest_sleep_need_min(days_by_date)
    if sleep_need and today_g.get("sommeil_h"):
        kpis.append(
            KpiItem(
                label="Besoin de sommeil",
                value=_fmt_hours_min(sleep_need / MINUTES_PER_HOUR),
                note=f"selon Garmin ; cette nuit {_fmt_hours_min(today_g['sommeil_h'])}",
            )
        )
    return [kpi.to_dict() for kpi in kpis]


def _build_intraday_charts(today_g: dict[str, Any]) -> dict[str, Any] | None:
    """Build today's intraday Body Battery line and hourly stress bar charts."""
    charts: list[dict[str, Any]] = []
    if len(today_g.get("bb_courbe", [])) >= 2:
        charts.append(
            LineBlock(
                title="Body Battery aujourd'hui",
                subtitle="Niveau d'énergie sur 100, au fil des heures",
                unit="",
                points=today_g["bb_courbe"],
            ).to_dict()
        )
    if today_g.get("stress_heures"):
        charts.append(
            BarsBlock(
                title="Stress heure par heure",
                subtitle="Moyenne de chaque heure, sur 100",
                unit="",
                categories=[x[0][:2] + " h" for x in today_g["stress_heures"]],
                series=[
                    BarSeries(
                        name="Stress",
                        color=DATA_COLORS["stress"],
                        values=[x[1] for x in today_g["stress_heures"]],
                    )
                ],
            ).to_dict()
        )
    return _wrap_duo(charts)


def _build_sleep_bb_charts(days_by_date: dict[str, Any], win14: list[str]) -> dict[str, Any] | None:
    """Build the 14-day sleep-stages stacked chart and Body Battery/stress bar chart."""
    charts: list[dict[str, Any]] = []
    no_sleep14 = [i for i, d in enumerate(win14) if not days_by_date.get(d, {}).get("sommeil_h")]
    if len(no_sleep14) < CHART_DAYS:
        charts.append(
            SleepStagesChart(
                block_type="barres",
                title="Sommeil par phase",
                subtitle="14 dernières nuits, en heures",
                unit="h",
                stacked=True,
                missing=no_sleep14,
                categories=[d[DAY_OF_MONTH_SLICE] for d in win14],
                series=[
                    BarSeries(
                        name="Profond",
                        color=DATA_COLORS["sommeil-fonce"],
                        values=[days_by_date.get(d, {}).get("sommeil_profond_h") or 0 for d in win14],
                    ).to_dict(),
                    BarSeries(
                        name="Paradoxal",
                        color=DATA_COLORS["sommeil"],
                        values=[days_by_date.get(d, {}).get("sommeil_rem_h") or 0 for d in win14],
                    ).to_dict(),
                    BarSeries(
                        name="Léger",
                        color=DATA_COLORS["sommeil-clair"],
                        values=[days_by_date.get(d, {}).get("sommeil_leger_h") or 0 for d in win14],
                    ).to_dict(),
                ],
            ).to_dict()
        )
    if any(days_by_date.get(d, {}).get("body_battery_max") for d in win14):
        charts.append(
            BarsBlock(
                title="Body Battery et stress",
                subtitle="14 derniers jours : charge maximale atteinte et stress moyen",
                unit="",
                categories=[d[DAY_OF_MONTH_SLICE] for d in win14],
                missing=[i for i, d in enumerate(win14) if not days_by_date.get(d, {}).get("body_battery_max")],
                series=[
                    BarSeries(
                        name="Body Battery max",
                        color=DATA_COLORS["energie"],
                        values=[days_by_date.get(d, {}).get("body_battery_max") or 0 for d in win14],
                    ),
                    BarSeries(
                        name="Stress moyen",
                        color=DATA_COLORS["stress"],
                        values=[days_by_date.get(d, {}).get("stress_moyen") or 0 for d in win14],
                    ),
                ],
            ).to_dict()
        )
    return _wrap_duo(charts)


def _build_hrv_30d_chart(days_by_date: dict[str, Any], ref_date: datetime.date) -> dict[str, Any] | None:
    """Build the 30-night HRV line chart with optional baseline band."""
    win30 = [(ref_date - datetime.timedelta(days=n)).isoformat() for n in range(HRV_CHART_DAYS - 1, -1, -1)]
    hrv_pts = [[d, days_by_date[d]["hrv_nuit"]] for d in win30 if days_by_date.get(d, {}).get("hrv_nuit")]
    if len(hrv_pts) < _HRV_MIN_NIGHTS:
        return None
    low = next(
        (days_by_date[d].get("hrv_bas") for d in reversed(win30) if days_by_date.get(d, {}).get("hrv_bas")),
        None,
    )
    high = next(
        (days_by_date[d].get("hrv_haut") for d in reversed(win30) if days_by_date.get(d, {}).get("hrv_haut")),
        None,
    )
    hrv_series = [LineSeries(name="VFC", color=DATA_COLORS["vfc"], points=hrv_pts)]
    if low and high:
        hrv_series += [
            LineSeries(name="haut", color="texte-4", points=[[d, high] for d, _ in hrv_pts]),
            LineSeries(name="bas", color="texte-4", points=[[d, low] for d, _ in hrv_pts]),
        ]
    band_note = f", entre les traits gris ta plage habituelle ({low} à {high} ms)" if low and high else ""
    return LinesBlock(
        title="Variabilité cardiaque, 30 nuits",
        subtitle=f"Moyenne de la nuit en ms{band_note}",
        series=hrv_series,
        day_axis=True,
    ).to_dict()


def _build_weekly_intense_chart(days_by_date: dict[str, Any], monday: datetime.date) -> dict[str, Any] | None:
    """Build the 6-week intensity minutes bar chart."""
    intense_weeks: list[tuple[datetime.date, int | None]] = []
    for offset in range(INTENSE_WEEKS_SHOWN - 1, -1, -1):
        wk_start = monday - datetime.timedelta(weeks=offset)
        vals = [
            days_by_date[d].get("minutes_intenses")
            for d in ((wk_start + datetime.timedelta(days=i)).isoformat() for i in range(DAYS_PER_WEEK))
            if d in days_by_date and days_by_date[d].get("minutes_intenses") is not None
        ]
        intense_weeks.append((wk_start, sum(vals) if vals else None))
    if sum(1 for _, v in intense_weeks if v is not None) < _INTENSE_MIN_WEEKS:
        return None
    return BarsBlock(
        title="Minutes intensives par semaine",
        subtitle=f"{len(intense_weeks)} dernières semaines, en min",
        unit="min",
        categories=[f"{start.day:02d}/{start.month:02d}" for start, _ in intense_weeks],
        missing=[i for i, (_, v) in enumerate(intense_weeks) if v is None],
        series=[BarSeries(name="Minutes", color=DATA_COLORS["duree"], values=[v or 0 for _, v in intense_weeks])],
        infos=[
            ("semaine en cours, " if i == len(intense_weeks) - 1 else f"semaine du {date_fr(start)}, ")
            + (f"{v} min" if v is not None else "pas de relevé")
            for i, (start, v) in enumerate(intense_weeks)
        ],
        note="La dernière barre est la semaine en cours.",
    ).to_dict()


def _build_recharge_sleep_score_charts(days_by_date: dict[str, Any], win14: list[str]) -> dict[str, Any] | None:
    """Build the 14-day Body Battery charge/drain and sleep score charts."""
    charts: list[dict[str, Any]] = []
    if sum(1 for d in win14 if days_by_date.get(d, {}).get("bb_recharge") is not None) >= _SLEEP_SCORE_MIN_NIGHTS:
        charts.append(
            BarsBlock(
                title="Body Battery rechargé et dépensé",
                subtitle="14 derniers jours, en points : la nuit recharge, la journée dépense",
                unit="",
                categories=[d[DAY_OF_MONTH_SLICE] for d in win14],
                missing=[i for i, d in enumerate(win14) if days_by_date.get(d, {}).get("bb_recharge") is None],
                series=[
                    BarSeries(
                        name="Rechargé",
                        color=DATA_COLORS["energie"],
                        values=[days_by_date.get(d, {}).get("bb_recharge") or 0 for d in win14],
                    ),
                    BarSeries(
                        name="Dépensé",
                        color=DATA_COLORS["charge"],
                        values=[days_by_date.get(d, {}).get("bb_depense") or 0 for d in win14],
                    ),
                ],
            ).to_dict()
        )
    if sum(1 for d in win14 if days_by_date.get(d, {}).get("score_sommeil")) >= _SLEEP_SCORE_MIN_NIGHTS:
        charts.append(
            BarsBlock(
                title="Score de sommeil",
                subtitle="14 dernières nuits, sur 100",
                unit="",
                categories=[d[DAY_OF_MONTH_SLICE] for d in win14],
                missing=[i for i, d in enumerate(win14) if not days_by_date.get(d, {}).get("score_sommeil")],
                series=[
                    BarSeries(
                        name="Score",
                        color=DATA_COLORS["sommeil"],
                        values=[days_by_date.get(d, {}).get("score_sommeil") or 0 for d in win14],
                    )
                ],
                infos=[
                    (
                        f"couché à {date_fr(days_by_date[d]['coucher'])}, levé à {date_fr(days_by_date[d]['lever'])}"
                        if days_by_date.get(d, {}).get("coucher") and days_by_date.get(d, {}).get("lever")
                        else ""
                    )
                    for d in win14
                ],
            ).to_dict()
        )
    return _wrap_duo(charts)


def _build_monthly_energy_block(days_by_date: dict[str, Any]) -> dict[str, Any] | None:
    """Compute the monthly active-energy chart block, logging any expected data/IO failure."""
    try:
        chart = monthly_energy_spend(days_by_date)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        logger.warning("santé : dépense par mois non calculée, %s", exc)
        return None
    return chart


def _build_health_blocks(
    days_by_date: dict[str, Any],
    today_g: dict[str, Any],
    ref_date: datetime.date,
) -> list[dict[str, Any]]:
    """Build all Garmin recovery blocks to insert into the Santé tab."""
    win14 = [(ref_date - datetime.timedelta(days=n)).isoformat() for n in range(CHART_DAYS - 1, -1, -1)]
    monday = ref_date - datetime.timedelta(days=ref_date.weekday())
    blocks: list[dict[str, Any]] = []

    analysis = _build_recovery_analysis_block(today_g, days_by_date, win14)
    if analysis:
        blocks.append(analysis)

    kpis = _build_health_kpis(today_g, days_by_date, monday)
    if kpis:
        blocks.append(KpiBlock(items=kpis).to_dict())

    duo3 = _wrap_duo(
        [
            b
            for b in (_build_hrv_30d_chart(days_by_date, ref_date), _build_weekly_intense_chart(days_by_date, monday))
            if b
        ]
    )
    for candidate in (
        _build_intraday_charts(today_g),
        _build_sleep_bb_charts(days_by_date, win14),
        duo3,
        _build_recharge_sleep_score_charts(days_by_date, win14),
        _build_monthly_energy_block(days_by_date),
    ):
        if candidate:
            blocks.append(candidate)
    return blocks


def _inject_fitness_tab_kpis(fitness_tab: dict[str, Any], garmin_data: dict[str, Any]) -> None:
    """Insert Garmin physical fitness KPIs (VO2max, fitness age, race predictions) into Forme."""
    fitness = garmin_data.get("forme") or {}
    if not fitness:
        return
    items: list[dict[str, Any]] = []
    if fitness.get("vo2max"):
        items.append(
            FitnessKpi(
                label="VO2max",
                value=f"{fitness['vo2max']:.1f}".replace(".", ","),
                note="ml/kg/min, estimée par la montre",
                tint=DATA_COLORS["vo2max"],
                series=[
                    a["vo2max"]
                    for a in sorted(garmin_data.get("activites") or [], key=lambda a: a.get("debut") or "")
                    if a.get("vo2max")
                ],
            ).to_dict()
        )
    if fitness.get("age_physique"):
        achievable = fitness.get("age_atteignable")
        items.append(
            FitnessKpi(
                label="Âge physique",
                value=f"{fitness['age_physique']:.0f} ans",
                note=f"pour {fitness.get('age', '?')} ans ; atteignable {achievable:.0f} ans"
                if achievable
                else f"pour {fitness.get('age', '?')} ans",
            ).to_dict()
        )
    if fitness.get("pred_10k_s"):
        items.append(
            FitnessKpi(
                label="10 km selon Garmin",
                value=cast(str, _fmt_duration_sec(fitness["pred_10k_s"])),
                note="prédiction de la montre",
            ).to_dict()
        )
    if fitness.get("pred_5k_s") and fitness.get("pred_semi_s"):
        details: list[list[str]] = [["Semi", cast(str, _fmt_duration_sec(fitness["pred_semi_s"]))]]
        if fitness.get("pred_marathon_s"):
            details.append(["Marathon", cast(str, _fmt_duration_sec(fitness["pred_marathon_s"]))])
        items.append(
            FitnessKpi(
                label="5 km et semi",
                value=cast(str, _fmt_duration_sec(fitness["pred_5k_s"])),
                note="prédictions de la montre",
                details=details,
            ).to_dict()
        )
    if items:
        pos = next((i + 1 for i, b in enumerate(fitness_tab["blocs"]) if b["type"] == "analyse"), 0)
        fitness_tab["blocs"].insert(pos, KpiBlock(title="Forme physique", items=items).to_dict())


def _build_recovery_index_point(index_data: dict[str, Any], conclusion: dict[str, Any]) -> dict[str, Any]:
    """Build the Forme recovery reading point from the morning recovery index."""
    val = index_data.get("valeur")
    if val is not None:
        reason = conclusion["pourquoi"]
        reason_cap = reason[:1].upper() + reason[1:]
        tone = {"vert": "bon", "ambre": "alerte", "rouge": "mauvais"}.get(index_data["etat"], "info")
        subtitle = f"{_lowercase_first(index_data['nom'])} · {_lowercase_first(conclusion['titre'])}"
        text = (
            f"Indice de récupération {val} sur 100, {_lowercase_first(index_data['nom'])} : "
            f"{_lowercase_first(conclusion['titre'])}. {reason_cap}. " + conclusion.get("texte", "")
        )
    else:
        tone = "info"
        subtitle = _lowercase_first(conclusion.get("etat") or "pas d'indice ce matin")
        lead = conclusion.get("etat") or "Pas d’indice ce matin"
        text = f"{lead} : {conclusion.get('pourquoi') or ''}. " + conclusion.get("texte", "")
    return GarminReadingPoint(
        tone=tone,
        title="Récupération.",
        value=f"{val} / 100" if val is not None else None,
        detail=True,
        subtitle=subtitle,
        text=text,
    ).to_dict()


def _build_body_battery_recovery_point(today_g: dict[str, Any], bb: int) -> dict[str, Any]:
    """Build the fallback Forme recovery reading point from Garmin Body Battery."""
    if bb >= _BB_GOOD and (today_g.get("score_sommeil") or DEFAULT_SLEEP_SCORE) >= SLEEP_SCORE_FOR_GOOD_RESERVE:
        advice = "bonne réserve"
    elif bb >= _BB_MEDIUM:
        advice = "réserve moyenne, sans forcer"
    else:
        advice = "réserve basse, plutôt récupération"
    sleep_score = today_g.get("score_sommeil")
    sleep_part = f", nuit {sleep_score}" if sleep_score else ""
    return GarminReadingPoint(
        tone="bon" if bb >= _BB_GOOD else "info" if bb >= _BB_MEDIUM else "alerte",
        title="Récupération.",
        brand="Garmin",
        value=str(bb),
        subtitle=f"Body Battery{sleep_part} : {advice}",
        text=f"Body Battery {bb}{sleep_part} : {advice}.",
    ).to_dict()


def _inject_fitness_tab_recovery_point(fitness_tab: dict[str, Any], today_g: dict[str, Any]) -> None:
    """Prepend today's recovery advice into Forme's reading block (capped at 4 points)."""
    recovery_day_entry = health_recovery.RECOVERY_DAY or {}
    index_data, conclusion = recovery_day_entry.get("indice") or {}, recovery_day_entry.get("conclusion") or {}
    bb = today_g.get("body_battery_actuel")
    if index_data and conclusion:
        point = _build_recovery_index_point(index_data, conclusion)
    elif bb is not None:
        point = _build_body_battery_recovery_point(today_g, bb)
    else:
        return
    reading = next((b for b in fitness_tab["blocs"] if b["type"] == "analyse"), None)
    if reading:
        reading["points"].insert(0, point)
        reading["points"] = reading["points"][:MAX_READING_POINTS]


def _mirror_shared_charts_to_fitness_tab(health: dict[str, Any], fitness_tab: dict[str, Any]) -> None:
    """Mirror shared calorie/activity charts from Santé into Forme, pairing with any orphan column."""
    found: dict[str, dict[str, Any]] = {}
    for block in health["blocs"]:
        items = (block.get("blocs") or []) if block["type"] == "deux" else [block]
        for item in items:
            if item.get("titre") in _SHARED_CHART_TITLES:
                found[item["titre"]] = item
    pair = [found[title] for title in _SHARED_CHART_TITLES[:2] if title in found]
    monthly = found.get(_SHARED_CHART_TITLES[2])
    orphan = next((b for b in fitness_tab["blocs"] if b["type"] == "deux" and len(b["blocs"]) == 1), None)
    if orphan and pair:
        orphan["blocs"].append(pair.pop(0))

    added: list[dict[str, Any]] = []
    if len(pair) == 1 and monthly is not None:
        added.append(TwoColumnBlock([pair[0], monthly]).to_dict())
    else:
        wrapped_pair = _wrap_duo(pair)
        if wrapped_pair:
            added.append(wrapped_pair)
        if monthly is not None:
            added.append(monthly)
    pos = next((i for i, b in enumerate(fitness_tab["blocs"]) if b["type"] == "note"), len(fitness_tab["blocs"]))
    fitness_tab["blocs"][pos:pos] = added


def enrich_garmin(health: dict[str, Any] | None, fitness_tab: dict[str, Any] | None) -> None:
    """Enrich Santé and Forme tabs with direct Garmin Connect metrics, sleep phases, HRV, and VO2max."""
    path = store_path("garmin.json")
    if not path.exists():
        return
    garmin_data = json.loads(path.read_text(encoding="utf-8"))
    days_by_date = garmin_data.get("jours", {})
    if not days_by_date:
        return

    ref_date = max(datetime.date.fromisoformat(DAY_DATA["date"]), datetime.date.today())
    today_g = days_by_date.get(ref_date.isoformat()) or days_by_date[max(days_by_date)]
    blocks = _build_health_blocks(days_by_date, today_g, ref_date)

    if health and blocks:
        pos = next((i + 1 for i, b in enumerate(health["blocs"]) if b["type"] == "kpis"), 1)
        health["blocs"][pos:pos] = blocks
    if fitness_tab:
        _inject_fitness_tab_kpis(fitness_tab, garmin_data)
        _inject_fitness_tab_recovery_point(fitness_tab, today_g)
    if fitness_tab and health:
        _mirror_shared_charts_to_fitness_tab(health, fitness_tab)
