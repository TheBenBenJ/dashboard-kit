"""Pacing engine, morning markers, post-effort windows, and pacing theme.

This module keeps what reads stores and the clock, the day's state holder and the orchestrators: the tests patch
`store_path`, `paris_now`, `pacing_cfg`, `cached_pacing_state`, `read_pacing_journal`, the Garmin readers and the
treatment readers here. The pure parts live in `build/pacing/rules.py`, `labels.py`, `night.py`,
`trends.py` and `view.py`; the names other modules read are re-exported.
"""

from __future__ import annotations

import datetime
import json
import logging
import statistics
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from build.context import INCIDENTS, ROOT, TITLES
from build.formatters import ISO_TIME_HHMM
from build.health.shared import garmin_extra_days, garmin_fitness_days, unique_garmin_activities
from build.health.treatments import treatment_blocks, treatments_state
from build.pacing.labels import (
    current_window_label,
    day_in_sentence,
    relative_day_label,
    since_window_label,
    stage_days_value,
    stage_held,
    until_label,
    until_wake_label,
    window_cause_label,
)
from build.pacing.night import (
    CALCULATED_NIGHT_STATES,
    _append_night_check_markers,
    _build_core_markers,
    bedtime_body_battery,
    night_baselines,
    night_recorded,
    night_traces,
)
from build.pacing.rules import (
    DEFAULT_PACING_CONFIG,
    PACING_STAGES,
    PACING_SYMPTOMS,
    pacing_cfg,
)
from build.pacing.state_models import (
    LightHistoryDay,
    PacingState,
)
from build.pacing.trends import (
    TREND_DAYS,
    _active_post_effort_window,
    _build_pacing_days,
    _build_recovery_trends,
    _crash_free_streak,
    _evaluate_traffic_light,
    _resting_hr_baseline,
    _today_and_yesterday_fields,
)
from build.pacing.view import (
    _build_stage_block,
    _forecast_next_three_days,
    _pacing_analysis_points,
    _pacing_kpis,
    _PacingViewContext,
    _view_context,
)
from build.store_incidents import report_store_failure
from core.clock import PARIS_ZONE_NAME
from core.models import AnalysisBlock, KpiBlock, Theme, TwoColumnBlock
from core.pacing_models import (
    PacingDayBlock,
    PacingHeartActivity,
    PacingHeartDayBlock,
    PacingJournalPayload,
    PacingTimelineBlock,
    PacingWindowSummary,
)
from core.paths import store_path

LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class _PacingStateCache:
    """Holder of the day's computed pacing state, shared by the sections built after the pacing theme."""

    state: dict[str, Any] | None = None


_STATE_CACHE = _PacingStateCache()

__all__ = [
    "CALCULATED_NIGHT_STATES",
    "DEFAULT_PACING_CONFIG",
    "PACING_STAGES",
    "PACING_SYMPTOMS",
    "bedtime_body_battery",
    "build_pacing_theme",
    "cached_pacing_state",
    "classify_night",
    "compute_pacing_state",
    "current_window_label",
    "day_in_sentence",
    "morning_markers",
    "night_baselines",
    "night_provisional",
    "pacing_cfg",
    "paris_now",
    "read_pacing_journal",
    "refresh_pacing_state",
    "relative_day_label",
    "reset_pacing_state",
    "since_window_label",
    "stage_days_value",
    "stage_held",
    "treatments_state",
    "until_label",
    "until_wake_label",
    "window_cause_label",
]

MIN_HEART_CURVE_POINTS = 30  # two-minute points: below this, today's heart curve is too sparse and yesterday's is shown

LIGHT_HISTORY_DAYS = 14  # days of the "Feu du jour" cell, today included

# After 11:00 Paris time, night traces without calculated sleep mean the watch was removed mid-night.
INCOMPLETE_NIGHT_FROM_HOUR = 11


# « verdict : instructions »: the card shows the verdict alone, two words at most; its sheet has the whole text.
_LIGHT_ADVICE: dict[str, str] = {
    "vert": (
        "Séance possible : celle du programme, pas plus, sous ton plafond de cœur. Arrête-toi avant d'en avoir envie."
    ),
    "orange": (
        "Allège : activité douce seulement, la moitié du palier au plus, "
        "une relaxation dans le noir de plus, l'écran au minimum."
    ),
    "rouge": ("Repos : pas d'activité physique, l'écran au minimum, relaxation dans le noir au premier signe."),
}

_ACTIVITY_LABELS: dict[Any, str] = {
    "running": "Course",
    "strength_training": "Musculation",
    "indoor_cardio": "Cardio en salle",
    "cycling": "Vélo",
    "walking": "Marche",
}


def read_pacing_journal() -> dict[str, Any]:
    """Read the symptom/PEM journal keyed by ISO date, returning an empty dict on error."""
    try:
        return json.loads(store_path("pacing-journal.json", root=ROOT).read_text(encoding="utf-8")).get("jours") or {}
    except FileNotFoundError:
        return {}  # nothing logged yet
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "pacing", "pacing-journal.json", "Pacing", error)
        return {}


def paris_now() -> datetime.datetime:
    """Return the current wall-clock time where the person is (naive datetime)."""
    try:
        return datetime.datetime.now(ZoneInfo(PARIS_ZONE_NAME)).replace(tzinfo=None)
    except (ZoneInfoNotFoundError, OSError, ValueError):
        return datetime.datetime.now()


def classify_night(a: dict[str, Any]) -> str:
    """Classify a night (`absente`, `pas calculée`, `incomplète`, `non portée`, `résumé en attente`, `complète`)."""
    if not night_recorded(a):
        if night_traces(a):
            now_paris = paris_now()
            is_incomplete = (a.get("date") or now_paris.date().isoformat()) < now_paris.date().isoformat() or (
                now_paris.hour >= INCOMPLETE_NIGHT_FROM_HOUR
            )
            return "incomplète" if is_incomplete else "pas calculée"
        has_day_data = any(a.get(k) is not None for k in ("fc_repos", "pas", "body_battery_max", "min_plafond"))
        return "non portée" if has_day_data else "absente"
    return "complète" if a.get("bb_recharge") and a.get("body_battery_max") is not None else "résumé en attente"


def night_provisional(a: dict[str, Any]) -> dict[str, str]:
    """Return provisional morning metrics when sleep is not yet calculated or incomplete."""
    if classify_night(a) not in ("pas calculée", "incomplète"):
        return {}
    values = {
        "recharge": f"+{a['bb_recharge']}" if (a.get("bb_recharge") or 0) > 0 else "",
        "fc": f"{a['fc_repos']} bpm" if a.get("fc_repos") else "",
        "vfc": f"{a['hrv_nuit']} ms" if a.get("hrv_nuit") else "",
    }
    return {k: v for k, v in values.items() if v}


def morning_markers(
    a: dict[str, Any],
    base_fc: float | None,
    bases: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Evaluate Garmin morning markers against personal baselines once the night is calculated."""
    if classify_night(a) not in CALCULATED_NIGHT_STATES:
        return []
    baselines = bases or {}
    has_sleep = night_recorded(a)
    markers = _build_core_markers(a, base_fc, baselines, has_sleep)
    if bases and has_sleep:
        _append_night_check_markers(markers, a, baselines)
    return markers


def cached_pacing_state() -> dict[str, Any] | None:
    """Return the pacing state registered by `refresh_pacing_state`, or None before the first computation."""
    return _STATE_CACHE.state


def reset_pacing_state() -> None:
    """Forget the registered pacing state (used between two builds in the same process)."""
    _STATE_CACHE.state = None


def refresh_pacing_state() -> dict[str, Any]:
    """Compute today's pacing state and register it for the sections that read it afterwards."""
    state = compute_pacing_state(datetime.date.today())
    _STATE_CACHE.state = state
    return state


def _read_garmin_days() -> dict[str, Any]:
    """Read the per-day Garmin store (`garmin.json`), empty when the file is missing or unreadable."""
    try:
        return json.loads(store_path("garmin.json", root=ROOT).read_text(encoding="utf-8")).get("jours", {})
    except FileNotFoundError:
        return {}  # no Garmin pass yet: the pacing state is computed without watch data
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "pacing", "garmin.json", "Pacing", error)
        return {}


def _light_history(
    garmin_days: dict[str, Any],
    journal: dict[str, Any],
    days: list[dict[str, Any]],
    window_days: int,
) -> list[dict[str, Any]]:
    """Traffic light of each of the last days, by today's rule; None for a green that no night reading backs."""
    history = []
    for day in days[-LIGHT_HISTORY_DAYS:]:
        date = datetime.date.fromisoformat(day["date"])
        garmin_day = garmin_days.get(day["date"], {})
        yesterday = (date - datetime.timedelta(days=1)).isoformat()
        night_state = classify_night({"date": day["date"], **garmin_day})
        markers = morning_markers(
            garmin_day, _resting_hr_baseline(garmin_days, date), night_baselines(garmin_days, day["date"])
        )
        light, reason, _symptoms = _evaluate_traffic_light(
            markers, journal.get(day["date"], {}), journal.get(yesterday, {}), day["risque"], night_state, window_days
        )
        unknown = light == "vert" and night_state not in CALCULATED_NIGHT_STATES
        history.append(LightHistoryDay(date=day["date"], light=None if unknown else light, reason=reason).to_dict())
    return history


def compute_pacing_state(today: datetime.date) -> dict[str, Any]:
    """Compute the pacing state of `today`: morning markers, daily load, post-effort window, light, and tier."""
    cfg = pacing_cfg()
    garmin_days = _read_garmin_days()
    journal = read_pacing_journal()

    def iso_back(offset: int) -> str:
        """ISO date `offset` days before today."""
        return (today - datetime.timedelta(days=offset)).isoformat()

    today_iso = iso_back(0)
    today_garmin = garmin_days.get(today_iso, {})
    base_fc = _resting_hr_baseline(garmin_days, today)
    baselines = night_baselines(garmin_days, today_iso)
    night_state = classify_night(today_garmin)
    markers = morning_markers(today_garmin, base_fc, baselines)

    days = _build_pacing_days(garmin_days, journal, cfg, today)
    window = _active_post_effort_window(days, cfg["fenetre_jours"])
    journal_today, journal_yesterday = journal.get(today_iso, {}), journal.get(iso_back(1), {})
    in_risk = days[-1]["risque"]
    light, reason, strong_symptoms = _evaluate_traffic_light(
        markers, journal_today, journal_yesterday, in_risk, night_state, cfg["fenetre_jours"]
    )

    pems, since, days_without, logged_count = _crash_free_streak(journal, cfg["palier_depuis"], today)
    start7 = max(iso_back(TREND_DAYS - 1), cfg["palier_depuis"] or iso_back(TREND_DAYS - 1))
    heavy7 = [j["date"] for j in days if j["lourd"] and j["date"] >= start7]
    week_steps = [
        garmin_days[iso_back(n)]["pas"] for n in range(1, TREND_DAYS + 1) if garmin_days.get(iso_back(n), {}).get("pas")
    ]

    return PacingState(
        cfg=cfg,
        light=light,
        reason=reason,
        advice=_LIGHT_ADVICE[light],
        markers=markers,
        days=days,
        window=window,
        in_risk=in_risk,
        trends=_build_recovery_trends(garmin_days, base_fc, today),
        strong_symptoms=strong_symptoms,
        journal_today=journal_today,
        journal_yesterday=journal_yesterday,
        days_without_crash=days_without,
        since=since,
        logged_days=logged_count,
        last_crash=pems[-1] if pems else None,
        heavy_days_7=heavy7,
        today_fields=_today_and_yesterday_fields(garmin_days, today_garmin, iso_back(1)),
        baselines=baselines,
        night_state=night_state,
        provisional=night_provisional(today_garmin),
        average_steps_7=round(statistics.mean(week_steps)) if week_steps else None,
        hrv=today_garmin.get("hrv_nuit"),
        hrv_week=today_garmin.get("hrv_semaine"),
        light_history=_light_history(garmin_days, journal, days, cfg["fenetre_jours"]),
    ).to_dict()


def _build_heart_day_block(ctx: _PacingViewContext, zones: list[int]) -> PacingHeartDayBlock | None:
    """Build the 2-minute intraday HR curve block for today (or yesterday when today is sparse)."""
    p, cfg = ctx.state, ctx.cfg
    curve, when = (
        (p["courbe"], "aujourd'hui") if len(p["courbe"]) >= MIN_HEART_CURVE_POINTS else (p["courbe_hier"], "hier")
    )
    if not curve:
        return None
    curve_date = p["jours"][-1 if when == "aujourd'hui" else -2]["date"]
    activities = [
        PacingHeartActivity(
            name=_ACTIVITY_LABELS.get(a.get("type"), "Activité"),
            start_time=a["debut"][ISO_TIME_HHMM],
            minutes=a.get("duree_min"),
            km=a.get("distance_km"),
        )
        for a in unique_garmin_activities(garmin_extra_days()[0])
        if a.get("date") == curve_date and a.get("debut") and a.get("duree_min")
    ]
    last7 = [j for j in p["jours"] if j["date"] <= curve_date][-TREND_DAYS:]
    return PacingHeartDayBlock(
        title=f"Ton cœur {when}",
        points=curve,
        ceiling=ctx.ceiling,
        minutes=p["min_auj"] if when == "aujourd'hui" else p["min_hier"],
        yesterday=p["min_hier"] if when == "aujourd'hui" else None,
        threshold=cfg["seuil_charge_min"],
        zones=zones,
        sleep=p["sommeil_auj"] if when == "aujourd'hui" else p["sommeil_hier"],
        activities=activities,
        seven_day_minutes=[j["min_plafond"] for j in last7],
        seven_day_max_hr=[j["fc_max"] for j in last7],
        note=(
            f"Un point toutes les 2 minutes, relevé par la montre. Au-dessus de {ctx.ceiling} bpm, "
            f"le tracé passe en orange : {cfg['seuil_charge_min']} min ou plus au-dessus dans la journée, "
            "et elle compte comme chargée. Le sommeil et les activités viennent de la montre, "
            "à leur heure sous la courbe. Les petits graphiques couvrent les 7 derniers jours ; "
            "les zones sont celles de ta montre, le temps de repos n'y compte pas."
        ),
    )


def _build_timeline_block(ctx: _PacingViewContext) -> PacingTimelineBlock:
    """Build the 4-week load timeline and 7-day interactive symptom journal block."""
    p, cfg = ctx.state, ctx.cfg
    logged_days = sum(1 for j in p["jours"] if j.get("journal"))
    journal_payload = PacingJournalPayload(
        title="Ton journal",
        date_iso=datetime.date.today().isoformat(),
        days=[j["date"] for j in p["jours"][-TREND_DAYS:]],
        fields=[list(x) for x in PACING_SYMPTOMS],
        values={d: e for d, e in read_pacing_journal().items() if d >= p["jours"][-TREND_DAYS]["date"]},
        note=(
            "Note chaque symptôme au plus fort de la journée : quatre niveaux, d'aucun à fort. "
            "Touche un jour pour le remplir ou le corriger, un point sous la date dit qu'il l'est déjà. "
            "Malaise post-effort : un crash, une rechute ce jour-là. "
            f"À {cfg['seuil_ecran_h']:g} h d'écran ou plus, la journée compte comme chargée."
        ),
    )
    return PacingTimelineBlock(
        title="Journal et charge",
        load_title="Charge, 4 semaines",
        journal=journal_payload,
        note=(
            "Chaque colonne est un jour, aujourd'hui à droite dans le rond bleu, un filet devant chaque lundi : "
            "touche un jour pour son détail. Les barres montrent les minutes passées au-dessus de "
            f"{ctx.ceiling} bpm ; en orange, une journée chargée, ses minutes écrites dessus : "
            f"{cfg['seuil_charge_min']} min ou plus au-dessus (le pointillé), "
            f"ou {cfg['seuil_ecran_h']:g} h d'écran ou plus notées au journal. "
            "Un trait sur la ligne de base, zéro minute ; rien, pas de relevé de la montre. "
            f"La bande orange pâle sous les barres marque la fenêtre post-effort : les {ctx.window_days} jours "
            "qui suivent une journée chargée ou un malaise noté au journal, fermée au réveil du suivant. "
            "« Malaise et symptômes » ouvre ce que dit le journal sur les mêmes jours : "
            "un rond rouge pour un malaise, un rond gris coché pour un jour noté sans malaise, "
            "et le plus fort des symptômes en trois barres, de léger à fort, puis symptôme par symptôme. "
            f"Journal rempli {logged_days} jour{'s' if logged_days > 1 else ''} sur {len(p['jours'])}."
        ),
        days=p["jours"],
        ceiling=ctx.ceiling,
        threshold=cfg["seuil_charge_min"],
        screen_threshold=cfg["seuil_ecran_h"],
        symptoms=[list(x) for x in PACING_SYMPTOMS],
        window_days=ctx.window_days,
    )


def build_pacing_theme() -> dict[str, Any]:
    """Build the Traitement / Pacing tab from today's pacing state, Garmin HR data, and treatments."""
    p = cached_pacing_state() or refresh_pacing_state()
    ctx = _view_context(p)
    window = ctx.window
    window_text = until_wake_label(window["fin"]) if window else None
    cause_txt = ctx.cause_text

    kpis = _pacing_kpis(ctx)
    points = _pacing_analysis_points(ctx)
    title = f"Feu {p['feu']} : " + (current_window_label(window) if window else p["pourquoi"])

    forecast3 = _forecast_next_three_days(window)
    day_block = PacingDayBlock(
        title="Ton énergie aujourd'hui",
        light=p["feu"],
        reason=p["pourquoi"],
        advice=p["conseil"],
        markers=p["marqueurs"],
        trends=p["tendances"],
        window=PacingWindowSummary(text=window_text, cause=cause_txt) if window and window_text else None,
        days3=forecast3,
    )
    zones = garmin_fitness_days().get("zones_fc") or []
    stage_block = _build_stage_block(ctx, zones)

    dossier_block = None
    treatments_block = None
    try:
        treatments_block, dossier_block = treatment_blocks(treatments_state())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        LOGGER.warning("pacing : traitements non lus, %s", exc)

    blocks: list[Any] = [
        *([treatments_block] if treatments_block else []),
        KpiBlock(items=kpis),
        day_block,
        AnalysisBlock(eyebrow="Lecture du pacing", title=title, light=p["feu"], points=points),
    ]
    heart_block = _build_heart_day_block(ctx, zones)
    side_blocks = [_build_timeline_block(ctx), *([dossier_block] if dossier_block else [])]
    if heart_block:
        blocks.append(TwoColumnBlock(blocks=[heart_block, *side_blocks], stacked=True))
    else:
        blocks.extend(side_blocks)
    blocks.append(stage_block)
    return Theme(
        id="pacing",
        title=TITLES.get("pacing", "Traitement"),
        summary=None,
        blocks=blocks,
    ).to_dict()
