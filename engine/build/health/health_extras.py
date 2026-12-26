"""Calendar entries, intraday heart-rate block, source note, live steps KPI and title of the Santé tab.

They read no store: `build/health/theme_health.py` reads the data (the tests patch the readers there) and passes it in.
"""

from __future__ import annotations

import datetime
from typing import Any

from build.context import DAY_DATA, date_fr
from build.formatters import HH_MM_HOUR_SLICE, HH_MM_MINUTE_SLICE, MINUTES_PER_HOUR
from build.health.health_daily import FORTNIGHT_DAYS
from build.health.health_window import _days_ago, _fmt_num, _HealthAccumulator, _workout_category
from core.health_models import CalendarActivityItem, CalendarDaySession, DailyHeartRateBlock, HeartRateMarker
from core.models import AnalysisPoint, KpiItem, NoteBlock

LAST_MINUTE_OF_DAY = 1439  # 23:59 counted in minutes from midnight
HH_MM_MINUTES_TAIL = slice(3, None)  # "30" inside "08:30": everything after the colon
PEAK_POINT_POSITION = 3  # the recent peak is inserted at most this far down the list
MIN_HR_READINGS_PER_DAY = 8  # intraday heart-rate readings needed to draw a day
MIN_HR_GAP_MINUTES = 25  # minimum gap (minutes) that breaks an intraday heart-rate curve
HR_GAP_MEDIAN_FACTOR = 2.5  # a gap above this multiple of the median sampling gap breaks the curve
RECENT_ACTIVITY_LINKS = 20  # linked Strava sessions listed under the calendar


def _strength_calendar_entry(session: dict[str, Any]) -> CalendarDaySession:
    return CalendarDaySession(
        category="muscu",
        label=f"{session['nom']} {_fmt_num(session['duree_min'] or 0)} min"
        + (f" · {_fmt_num(session['kcal'])} kcal" if session.get("kcal") else ""),
    )


def _merged_session_label(item: dict[str, Any]) -> str:
    """Calendar label of a merged cardio session: type, distance or duration, number of pieces."""
    return (
        item["type"]
        + (
            f" {_fmt_num(item['distance_km'], 1)} km"
            if item.get("distance_km")
            else f" {_fmt_num(item['duree_min'])} min"
        )
        + (f" en {item['morceaux']} fois" if item.get("morceaux") else "")
    )


def _strava_activity_items(sessions: list[dict[str, Any]]) -> list[CalendarActivityItem]:
    """The 20 latest Strava sessions that have a link, newest first."""
    with_link = [x for x in sessions if x.get("lien")][-RECENT_ACTIVITY_LINKS:][::-1]
    return [
        CalendarActivityItem(
            title=x["nom"],
            tag=x["type"],
            category=_workout_category(x["type"]),
            source="Strava",
            date_label=date_fr(x["date"]) + " " + x.get("heure", ""),
            iso_date=x["date"],
            time_str=x.get("heure", ""),
            url=x["lien"],
            trace=x.get("trace"),
            bullets=[
                p
                for p in (
                    (_fmt_num(x["distance_km"], 2) + " km") if x.get("distance_km") else None,
                    _fmt_num(x["duree_min"]) + " min",
                    (_fmt_num(x["energie_kcal"]) + " kcal") if x.get("energie_kcal") else None,
                    f"{x['records']} records" if x.get("records") else None,
                    x.get("lieu"),
                )
                if p
            ],
        )
        for x in with_link
    ]


def _add_minutes_to_clock(hhmm: str, minutes: float) -> str:
    """Add minutes to an `HH:MM` clock time, capped at 23:59 (the same day)."""
    h, m = divmod(
        min(
            LAST_MINUTE_OF_DAY,
            int(hhmm[HH_MM_HOUR_SLICE]) * MINUTES_PER_HOUR + int(hhmm[HH_MM_MINUTES_TAIL]) + round(minutes),
        ),
        MINUTES_PER_HOUR,
    )
    return f"{h:02d}:{m:02d}"


def _recent_peak_point(values: list[Any], peak_time: str, during: HeartRateMarker | None) -> AnalysisPoint:
    """Reading point of yesterday's heart-rate range and peak, naming the session the peak fell in."""
    return AnalysisPoint(
        tone="info",
        title="Cœur hier.",
        value=f"{min(values)} à {max(values)} bpm",
        subtitle=f"pic à {peak_time}" + (f", {during.label.lower()}" if during else ""),
        text=f"{min(values)} à {max(values)} bpm, pic à {peak_time}"
        + (f" ({during.label.lower()})." if during else "."),
    )


def _build_daily_hr_block(
    data: dict[str, Any],
    sessions: list[dict[str, Any]],
    today: datetime.date,
    points: list[AnalysisPoint],
) -> DailyHeartRateBlock | None:
    """Build the typed `DailyHeartRateBlock` and optional recent peak analysis point."""
    hr_days = {
        j: v
        for j, v in data.get("fc_journee", {}).items()
        if j <= DAY_DATA["date"] and len(v) >= MIN_HR_READINGS_PER_DAY
    }
    if not hr_days:
        return None
    hr_day = max(hr_days)
    readings = hr_days[hr_day]
    values = [v for _, v in readings]
    peak = max(readings, key=lambda p: p[1])

    markers = [
        HeartRateMarker(start=x["heure"], end=_add_minutes_to_clock(x["heure"], x["duree_min"]), label=x["type"])
        for x in sessions
        if x["date"] == hr_day and x.get("heure")
    ]
    is_recent = hr_day in (_days_ago(today, 1), DAY_DATA["date"])
    pts_min = sorted(int(h[HH_MM_HOUR_SLICE]) * MINUTES_PER_HOUR + int(h[HH_MM_MINUTE_SLICE]) for h, _ in readings)
    gaps = sorted(b - a for a, b in zip(pts_min, pts_min[1:])) or [1]
    median_gap = gaps[len(gaps) // 2]

    during = next((r for r in markers if r.start <= peak[0] <= r.end), None)
    if is_recent:
        points.insert(min(PEAK_POINT_POSITION, len(points)), _recent_peak_point(values, peak[0], during))
    avg_hr = _fmt_num(sum(values) / len(values))
    yesterday_fr = date_fr(_days_ago(today, 1))
    return DailyHeartRateBlock(
        title=f"Ton cœur sur la journée du {date_fr(hr_day)}",
        unit="bpm",
        points=readings,
        markers=markers,
        gap_minutes=max(MIN_HR_GAP_MINUTES, int(median_gap * HR_GAP_MEDIAN_FACTOR)),
        subtitle=(
            f"{len(readings)} mesures, de {round(min(values))} à {round(max(values))} "
            f"battements par minute, moyenne {avg_hr}"
        ),
        note=(
            None
            if is_recent
            else f"Dernière journée où la montre a mesuré ton cœur. Rien d'exploitable pour hier ({yesterday_fr})."
        ),
    )


def _build_source_note(data: dict[str, Any]) -> NoteBlock:
    """Build the descriptive source disclaimer note at the bottom of the Health/Fitness theme."""
    if data.get("source") == "garmin":
        return NoteBlock(
            "Source : montre Garmin, relevée dans Garmin Connect toutes les 20 minutes"
            + (", séances relevées sur Strava" if data.get("strava") else "")
            + ". Lecture descriptive de tes propres mesures, pas un avis médical."
        )
    source = (
        "export de l'app Santé importé le " + data["historique_importe_le"]
        if data.get("historique_importe_le")
        else "raccourci iPhone"
    )
    merge_note = (
        ". Montre et téléphone fusionnés comme dans l'app Santé : la montre prime, le téléphone ne compte que "
        "les heures où elle n'a rien enregistré"
        if any(j.get("sources") for j in data["jours"][-FORTNIGHT_DAYS:])
        else ". Quand deux appareils comptent les mêmes pas, seul celui qui en a compté le plus est gardé"
    )
    return NoteBlock(
        f"Source : {source}"
        + (
            ", complété chaque soir par le raccourci iPhone"
            if data.get("raccourci")
            else ", pas encore de raccourci quotidien"
        )
        + (", séances relevées sur Strava" if data.get("strava") else "")
        + merge_note
        + ". Lecture descriptive de tes propres mesures, pas un avis médical."
    )


def _add_live_steps_kpi(acc: _HealthAccumulator, data: dict[str, Any]) -> None:
    """Insert the 'today so far' steps KPI first when today's steps are already reported."""
    live_steps = next((j for j in data["jours"] if j["date"] == DAY_DATA["date"] and j.get("pas")), None)
    if live_steps:
        acc.kpis.insert(
            0,
            KpiItem(
                label="Aujourd'hui, en cours",
                value=_fmt_num(live_steps["pas"]) + " pas",
                note=f"relevé à {live_steps['releve_a']}" if live_steps.get("releve_a") else "journée incomplète",
            ),
        )


def _theme_title(runs: list[dict[str, Any]], r4: list[dict[str, Any]], steps7: float | None) -> str:
    """Headline of the reading block: 4-week run km and daily steps when known."""
    if runs and steps7:
        return (
            f"{_fmt_num(sum(x['distance_km'] for x in r4), 1)} km courus en 4 semaines, {_fmt_num(steps7)} pas par jour"
        )
    if steps7:
        return f"{_fmt_num(steps7)} pas par jour cette semaine"
    return "Relevés de santé"
