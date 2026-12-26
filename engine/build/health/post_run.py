"""Post-run analysis reading and post-effort recovery tracking table."""

from __future__ import annotations

import datetime
import json
import math
import statistics
from dataclasses import dataclass, field
from typing import Any

from build.context import INCIDENTS, date_fr
from build.formatters import METERS_PER_KM, PERCENT, SECONDS_PER_MINUTE, last_known_index
from build.health.recovery import recovery_day_index
from build.health.shared import SHORT_WEEKDAYS, garmin_fitness_days, parse_pace_bounds
from build.health.wire_models import (
    EMPTY_RECOVERY_CELL,
    IndexSeriesPoint,
    RecoveryBlock,
    RecoveryCell,
    RecoveryGridDay,
    RecoveryRow,
    RunReadingBlock,
    RunReadingPoint,
)
from build.health.workout_cards import weekly_run_plan, with_run_plan
from build.store_incidents import report_store_failure
from core.models import AnalysisPoint
from core.pacing_plan import pacing_plan
from core.paths import store_path
from core.training_program import read_program

HOURS_PER_DAY = 24

MIN_RUN_KM = 2
MIN_REF_RUN_KM = 3
MIN_SPLIT_METERS = 800
MIN_SPLITS_FOR_REGULARITY = 3
MIN_SPLITS_FOR_DRIFT = 5
SUSTAINED_LOAD_MIN = 10
PACE_DELTA_THRESHOLD_SEC = 15
HR_RISE_ALERT_BPM = 3
PLANNED_PACE_MARGIN_SEC = 5
REF_PACE_WINDOW_SEC = 15
STOPPED_RUN_RATIO = 0.1
HR_DIFF_ALERT_BPM = 8
HR_DIFF_GOOD_BPM = -5
DRIFT_ALERT_PCT = 5
HIGH_HR_ZONE_INDEXES = (4, 3)  # Garmin heart-rate zones 5 then 4 (0-based), named in the effort point
TOLERANCE_FOLLOWUP_DAYS = (1, 2, 3)
RUN_DAY_LABELS = {0: "sortie", 1: "J+1", 2: "J+2", 3: "réveil"}  # days of the recovery index around a run

MAX_RECOVERY_AGE_DAYS = 7
BASELINE_LOOKBACK_DAYS = 14
MIN_BASELINE_FC_SAMPLES = 5
SERIES_PRE_RUN_DAYS = 7
RESTING_HR_MARGIN_BPM = 5
MIN_SLEEP_HOURS = 6
MIN_BODY_BATTERY = 50
VFC_WEEKLY_RATIO = 0.85
VFC_FLOOR_MS = 65
VFC_BASELINE_MARGIN_MS = 10

HR_CAUTION_NOTE = (
    " Un chiffre à prendre avec recul : la fatigue, la chaleur, une nuit courte ou le capteur "
    "de poignet le font bouger, et ton historique de tolérance compte plus que les bpm."
)

PEM_LAG_LABELS = {1: "le lendemain", 2: "le surlendemain", 3: "3 jours après"}
SYMPTOM_SEVERITY_LABELS = ("Aucun", "Léger", "Marqué", "Fort")

SYMPTOM_OK_BELOW = 2  # severity levels under this count as fine
RECOVERY_ROW_KEYS = ("fc", "vfc", "sommeil", "bb", "charge", "symptomes", "mpe")
RECOVERY_ROW_NAMES = {
    "fc": "FC au repos",
    "vfc": "VFC de la nuit",
    "sommeil": "Sommeil",
    "bb": "Body Battery au réveil",
    "charge": "Au-dessus du seuil",
    "symptomes": "Symptômes",
    "mpe": "Malaise",
}
RECOVERY_BAD_LABELS = {
    "fc": "FC au repos haute",
    "vfc": "VFC basse",
    "sommeil": "nuit courte ou mauvaise",
    "bb": "Body Battery bas au réveil",
    "charge": "nouvelle journée chargée",
    "symptomes": "symptômes marqués",
}
RECOVERY_ROW_ICONS = {
    "fc": "rk-coeur",
    "vfc": "activite",
    "sommeil": "rk-lit",
    "bb": "rk-batterie",
    "charge": "rk-jauge",
    "symptomes": "rk-oeil",
    "mpe": "rk-eclair",
}
RECOVERY_GARMIN_FIELDS = {
    "fc": "fc_repos",
    "vfc": "hrv_nuit",
    "sommeil": "sommeil_h",
    "bb": "body_battery_max",
    "charge": "min_plafond",
}


@dataclass(slots=True)
class _RunLoadContext:
    """Heart-rate ceiling, load thresholds and tier shared by the post-run reading points."""

    ceiling: int
    threshold: int
    day_mins: int
    load: int
    is_heavy: bool
    tier: dict[str, Any]
    cfg: dict[str, Any]
    pacing_mod: Any


@dataclass(slots=True)
class _RecoveryContext:
    """Run date, Garmin days, journal and pacing settings shared by the recovery grid builders."""

    run_date: datetime.date
    today: datetime.date
    close_offset: int
    garmin_days: dict[str, dict[str, Any]]
    journal: dict[str, dict[str, Any]]
    base_fc: float | None
    cfg: dict[str, Any]
    pacing_mod: Any

    def day_iso(self, offset: int) -> str:
        """ISO date `offset` days after the run."""
        return (self.run_date + datetime.timedelta(days=offset)).isoformat()


@dataclass(slots=True)
class _RecoveryGrid:
    """Accumulator of the recovery grid: days, rows per marker, out-of-range days and the PEM day."""

    days: list[dict[str, Any]] = field(default_factory=list)
    rows: dict[str, list[dict[str, Any]]] = field(default_factory=lambda: {key: [] for key in RECOVERY_ROW_KEYS})
    out_of_range: dict[str, list[str]] = field(default_factory=dict)
    pem_day: str | None = None
    logged: bool = False
    has_data: bool = False


def _fmt_pace(sec: float) -> str:
    return f"{int(sec // SECONDS_PER_MINUTE)}:{int(sec % SECONDS_PER_MINUTE):02d}"


def _avg_hr(splits: list[dict[str, Any]]) -> float | None:
    return statistics.mean(sp["fc"] for sp in splits) if splits and all(sp.get("fc") for sp in splits) else None


def _is_stopped_run(item: dict[str, Any]) -> bool:
    total_min = item.get("duree_totale_min") or item["duree_min"]
    return total_min - item["duree_min"] > STOPPED_RUN_RATIO * total_min


def _build_effort_point(
    run_block: dict[str, Any],
    latest: dict[str, Any],
    day_entry: dict[str, Any] | None,
    zone_secs: list[float],
    pacing_state: dict[str, Any],
    ctx: _RunLoadContext,
) -> dict[str, Any]:
    high_zones = [
        f"{round(zone_secs[idx] / SECONDS_PER_MINUTE)} min en zone {idx + 1}"
        for idx in HIGH_HR_ZONE_INDEXES
        if len(zone_secs) > idx and zone_secs[idx] >= SECONDS_PER_MINUTE
    ]
    stops = round((latest.get("duree_totale_min") or latest["duree_min"]) - latest["duree_min"])
    sub = ", ".join(high_zones or ["presque rien en zones 4 et 5"]) + (
        f", {stops} min de pauses" if stops >= 1 else ", sans pause"
    )
    in_window = bool(day_entry and day_entry.get("risque") and ctx.load >= SUSTAINED_LOAD_MIN)
    trigger_day = next(
        (day for day in pacing_state["jours"] if in_window and day["date"] == (day_entry or {}).get("fenetre_depuis")),
        None,
    )
    run_guidance = next((item["comment"] for item in ctx.tier["semaine"] if item["cat"] == "course"), "")
    window_note = ""
    if in_window:
        if trigger_day and not trigger_day["lourd"]:
            when_txt = ctx.pacing_mod.day_in_sentence(trigger_day["date"])
            window_note = f" Un malaise avait été noté {when_txt}, dans les {ctx.cfg['fenetre_jours']} jours d'avant."
        else:
            window_note = f" Une journée chargée était déjà passée dans les {ctx.cfg['fenetre_jours']} jours d'avant."
    te_note = f" Ta montre classe cette sortie : {run_block['te_libelle']}." if run_block.get("te_libelle") else ""
    tone = (
        "mauvais"
        if ctx.is_heavy and ctx.tier["chargees_max"] == 0
        else "alerte"
        if ctx.load >= SUSTAINED_LOAD_MIN
        else "bon"
    )
    return AnalysisPoint(
        tone=tone,
        title="Effort.",
        value=run_block.get("te_libelle") or f"{ctx.load} min",
        subtitle=sub + (", en pleine fenêtre post-effort" if in_window else ""),
        detail=True,
        text=(
            f"{ctx.day_mins} min au-dessus de {ctx.ceiling} bpm dans la journée, "
            f"qui compte comme chargée à partir de {ctx.threshold} min."
            f"{te_note}{window_note} {ctx.tier['nom']} : {ctx.tier['a_eviter']} Course facile : {run_guidance}"
        ),
    ).to_dict()


def _build_base_pace_point(
    run_block: dict[str, Any],
    km_splits: list[dict[str, Any]],
    ctx: _RunLoadContext,
) -> dict[str, Any]:
    if len(km_splits) < MIN_SPLITS_FOR_REGULARITY:
        return RunReadingPoint(
            tone="info",
            title="Allure.",
            value=_fmt_pace(run_block["allure_s"]),
            subtitle="sortie trop courte pour juger le rythme",
        ).to_dict()
    half = len(km_splits) // 2
    first_half, second_half = km_splits[:half], km_splits[-half:]
    pace_start = sum(sp["s"] for sp in first_half) * METERS_PER_KM / sum(sp["m"] for sp in first_half)
    pace_end = sum(sp["s"] for sp in second_half) * METERS_PER_KM / sum(sp["m"] for sp in second_half)
    delta_s = round(pace_end - pace_start)
    hr_start, hr_end = _avg_hr(first_half[1:] or first_half), _avg_hr(second_half)
    hr_rise = round(hr_end - hr_start) if hr_start and hr_end else None
    if delta_s >= PACE_DELTA_THRESHOLD_SEC and (hr_rise is None or hr_rise >= 0):
        hr_detail = f", cœur de {round(hr_start)} à {round(hr_end)} bpm" if hr_start and hr_end else ""
        return AnalysisPoint(
            tone="alerte",
            title="Allure.",
            value=f"{_fmt_pace(pace_start)} → {_fmt_pace(pace_end)}",
            subtitle=f"parti trop vite : {delta_s} s/km perdus"
            + (", et ton cœur monte encore" if hr_rise and hr_rise >= HR_RISE_ALERT_BPM else ""),
            text=(
                f"De {_fmt_pace(pace_start)} à {_fmt_pace(pace_end)}/km entre le début et la fin{hr_detail}"
                ". Ralentir sans que le cœur redescende : le départ était trop rapide "
                "pour ce que tu pouvais tenir ce jour-là."
            ),
        ).to_dict()
    if delta_s <= -PACE_DELTA_THRESHOLD_SEC:
        return AnalysisPoint(
            tone="alerte" if ctx.is_heavy else "info",
            title="Allure.",
            value=f"{_fmt_pace(pace_start)} → {_fmt_pace(pace_end)}",
            subtitle=f"{-delta_s} s/km plus vite à la fin qu'au début",
            text=(
                f"De {_fmt_pace(pace_start)} à {_fmt_pace(pace_end)}/km entre le début et la fin : "
                "l'effort a surtout monté sur la fin."
            ),
        ).to_dict()
    return AnalysisPoint(
        tone="bon" if ctx.load < SUSTAINED_LOAD_MIN else "info",
        title="Allure.",
        value=_fmt_pace(run_block["allure_s"]),
        subtitle="allure régulière du début à la fin",
        text=(
            f"De {_fmt_pace(pace_start)} à {_fmt_pace(pace_end)}/km entre le début et la fin : "
            "pas de départ trop rapide."
        ),
    ).to_dict()


def _planned_pace_bounds(run_date_iso: str) -> tuple[dict[str, Any] | None, list[int] | None]:
    try:
        run_date = datetime.date.fromisoformat(run_date_iso)
        followed = read_program()
        if followed is None:
            return None, None
        prog = with_run_plan(followed, run_date)
        planned_name = weekly_run_plan(prog, run_date).get(run_date.weekday())
        planned_session = next(
            (session for session in prog["seances"] if session["nom"] == planned_name and session["cat"] == "cardio"),
            None,
        )
        if not planned_session:
            return None, None
        pace_txt = next(
            (
                exercise["nom"]
                for exercise in planned_session["exercices"]
                if (exercise.get("groupe") or "").lower() == "allure"
            ),
            "",
        )
        return planned_session, parse_pace_bounds(pace_txt)
    except (OSError, ValueError, KeyError):
        return None, None


def _build_pace_point(
    run_block: dict[str, Any],
    km_splits: list[dict[str, Any]],
    ctx: _RunLoadContext,
) -> dict[str, Any]:
    pace_pt = _build_base_pace_point(run_block, km_splits, ctx)
    planned_session, bounds = _planned_pace_bounds(run_block["date"])
    if bounds and planned_session:
        planned_txt = f"{_fmt_pace(bounds[0])} à {_fmt_pace(bounds[1])}"
        plan_name = planned_session["nom"][0].lower() + planned_session["nom"][1:]
        if run_block["allure_s"] > bounds[1] + PLANNED_PACE_MARGIN_SEC:
            diff_plan = "plus lent que prévu"
        elif run_block["allure_s"] < bounds[0] - PLANNED_PACE_MARGIN_SEC:
            diff_plan = "plus vite que prévu"
        else:
            diff_plan = "dans l'allure prévue"
        if pace_pt["sous"] == "allure régulière du début à la fin":
            pace_pt["sous"] = f"{diff_plan} ({planned_txt})" + (
                ", rien à rattraper" if diff_plan == "plus lent que prévu" else ""
            )
        else:
            pace_pt["sous"] = pace_pt["sous"].split(", et")[0] + f" ; prévu {planned_txt}"
        pace_pt["texte"] = (
            (pace_pt.get("texte") or pace_pt["sous"])
            + f" Ta {plan_name} prévoyait {planned_txt}/km : {diff_plan}"
            + (", rien à rattraper." if diff_plan == "plus lent que prévu" else ".")
        )
    pace_pt["detail"] = bool(pace_pt.get("texte"))
    if not pace_pt.get("texte"):
        pace_pt["texte"] = pace_pt["sous"]
    return pace_pt


def _build_drift_point(km_splits: list[dict[str, Any]]) -> dict[str, Any]:
    tail = km_splits[1:]
    half = len(tail) // 2
    eff1 = (
        sum(sp["m"] for sp in tail[:half])
        / sum(sp["s"] for sp in tail[:half])
        / statistics.mean(sp["fc"] for sp in tail[:half])
    )
    eff2 = (
        sum(sp["m"] for sp in tail[-half:])
        / sum(sp["s"] for sp in tail[-half:])
        / statistics.mean(sp["fc"] for sp in tail[-half:])
    )
    drift = round((eff1 - eff2) / eff1 * PERCENT)
    if drift > 0:
        return AnalysisPoint(
            tone="alerte" if drift >= DRIFT_ALERT_PCT else "bon",
            title="Cœur.",
            value=f"{drift} %",
            subtitle="de dérive entre le début et la fin",
            detail=True,
            text=(
                f"Le cœur a coûté {drift} % de plus pour la même vitesse en fin de sortie : "
                "au-delà de 5 %, l'effort n'était plus stable." + HR_CAUTION_NOTE
            ),
        ).to_dict()
    return RunReadingPoint(
        tone="bon",
        title="Cœur.",
        subtitle="pas de dérive entre le début et la fin",
        text="Pas de dérive : le cœur n'a pas coûté plus cher pour la même vitesse en fin de sortie." + HR_CAUTION_NOTE,
        detail=True,
    ).to_dict()


def _build_heart_point(
    run_block: dict[str, Any],
    runs: list[dict[str, Any]],
    km_splits: list[dict[str, Any]],
) -> dict[str, Any] | None:
    hr = run_block.get("fc_moy")
    ref = next(
        (
            run
            for run in reversed(runs[:-1])
            if run.get("fc_moy")
            and run["distance_km"] >= MIN_REF_RUN_KM
            and not _is_stopped_run(run)
            and abs(run["duree_min"] * SECONDS_PER_MINUTE / run["distance_km"] - run_block["allure_s"])
            <= REF_PACE_WINDOW_SEC
        ),
        None,
    )
    if hr and ref:
        diff_hr = round(hr - ref["fc_moy"])
        tone = "alerte" if diff_hr >= HR_DIFF_ALERT_BPM else "bon" if diff_hr <= HR_DIFF_GOOD_BPM else "info"
        ref_km = str(ref["distance_km"]).replace(".", ",")
        return AnalysisPoint(
            tone=tone,
            title="Cœur.",
            value=f"{diff_hr:+d} bpm".replace("-", "−"),
            subtitle=f"à allure égale : {round(hr)} bpm contre {round(ref['fc_moy'])} le {date_fr(ref['date'])}",
            detail=True,
            text=(
                f"Le {date_fr(ref['date'])}, "
                f"{_fmt_pace(ref['duree_min'] * SECONDS_PER_MINUTE / ref['distance_km'])}/km sur "
                f"{ref_km} km d'une traite pour {round(ref['fc_moy'])} bpm de moyenne ; "
                f"cette fois {_fmt_pace(run_block['allure_s'])}/km pour {round(hr)} bpm." + HR_CAUTION_NOTE
            ),
        ).to_dict()
    if len(km_splits) >= MIN_SPLITS_FOR_DRIFT and all(sp.get("fc") for sp in km_splits[1:]):
        return _build_drift_point(km_splits)
    return None


def _build_tolerance_point(
    run_block: dict[str, Any],
    runs: list[dict[str, Any]],
    pacing_state: dict[str, Any],
    ctx: _RunLoadContext,
) -> dict[str, Any]:
    journal = ctx.pacing_mod.read_pacing_journal()
    run_dates = {run["date"] for run in runs}
    tracked: list[tuple[dict[str, Any], int | None]] = []
    for day_rec in reversed(pacing_state["jours"]):
        if (
            day_rec["date"] < run_block["date"]
            and day_rec["date"] in run_dates
            and day_rec.get("min_plafond") is not None
            and (day_rec["min_plafond"] >= ctx.threshold) == ctx.is_heavy
        ):
            base_date = datetime.date.fromisoformat(day_rec["date"])
            following = [
                journal.get((base_date + datetime.timedelta(days=offset)).isoformat())
                for offset in TOLERANCE_FOLLOWUP_DAYS
            ]
            if any(following):
                pem_lag = next((idx + 1 for idx, entry in enumerate(following) if entry and entry.get("mpe")), None)
                tracked.append((day_rec, pem_lag))
    if not tracked:
        return AnalysisPoint(
            tone="info",
            title="Tolérance.",
            subtitle="pas encore de repère : ton journal dira ce que ce niveau te coûte",
            text="Aucune sortie de ce niveau n'a encore été suivie d'un journal rempli.",
        ).to_dict()
    with_pem = [item for item in tracked if item[1]]
    sample = (with_pem or tracked)[0]
    lag_txt = PEM_LAG_LABELS.get(sample[1] or 0)
    plural_s = "s" if len(tracked) > 1 else ""
    return AnalysisPoint(
        tone="mauvais" if with_pem else "bon",
        title="Tolérance.",
        value=f"{len(with_pem)} sur {len(tracked)}",
        subtitle=f"même niveau le {date_fr(sample[0]['date'])} : malaise {lag_txt}"
        if with_pem
        else "aucun malaise noté après ce niveau",
        detail=True,
        text=(
            f"Sur {len(tracked)} sortie{plural_s} de ce niveau suivie{plural_s} "
            f"d'un journal rempli, {len(with_pem)} avec un malaise noté dans les 3 jours. "
            "Peu de recul pour l'instant, et un même malaise peut suivre deux sorties proches : "
            "c'est le journal rempli chaque soir qui rend ce repère fiable."
        ),
    ).to_dict()


def _km_curve(splits: list[dict[str, Any]], key: str, sign: int = 1) -> dict[str, Any]:
    """Curve of one figure kilometre by kilometre; `sign` -1 draws a pace with the fastest on top."""
    return {"type": "points", "points": [[sp["km"], sign * sp[key]] for sp in splits if sp.get(key)]}


def _decorate_tolerance(point: dict[str, Any], recovery: dict[str, Any] | None) -> None:
    """Recovery index since the run: what the watch says while the journal has no reference for this level."""
    series = [entry["v"] if entry else None for entry in (recovery or {}).get("indice") or []]
    last = last_known_index(series)
    if last is None:
        return
    point["viz"] = {
        "type": "barres",
        "valeurs": series[: last + 1],
        "unite": "sur 100",
        "libelles": [RUN_DAY_LABELS.get(i - SERIES_PRE_RUN_DAYS, "") for i in range(last + 1)],
    }
    if point.get("valeur"):
        return
    days_after = last - SERIES_PRE_RUN_DAYS
    point["valeur"] = f"{series[last]} / 100"
    point["detail"] = True
    point["sous"] = (
        f"récupération à J+{days_after} · journal à remplir" if days_after > 0 else "récupération avant · à suivre"
    )


def decorate_run_reading(
    reading: dict[str, Any] | None, run_block: dict[str, Any], recovery: dict[str, Any] | None
) -> None:
    """Give every point of the run's reading a figure and a mini chart of real data, so that no cell stays empty."""
    points = {point["titre"]: point for point in (reading or {}).get("points") or []}
    splits = [sp for sp in run_block.get("splits") or [] if (sp.get("m") or 0) >= MIN_SPLIT_METERS]
    zone_mins = [round(secs / SECONDS_PER_MINUTE) for secs in run_block.get("zones_fc_s") or []]
    if "Effort." in points and any(zone_mins):
        points["Effort."]["viz"] = {
            "type": "barres",
            "valeurs": zone_mins,
            "forts": [idx in HIGH_HR_ZONE_INDEXES for idx in range(len(zone_mins))],
            "unite": "min",
            "libelles": [f"Zone {idx + 1}" for idx in range(len(zone_mins))],
        }
    if "Allure." in points:
        points["Allure."]["viz"] = _km_curve(splits, "s", -1)
    if "Cœur." in points:
        points["Cœur."]["viz"] = _km_curve(splits, "fc")
        if not points["Cœur."].get("valeur") and run_block.get("fc_moy"):
            points["Cœur."]["valeur"] = f"{round(run_block['fc_moy'])} bpm"
    if "Tolérance." in points:
        _decorate_tolerance(points["Tolérance."], recovery)


def run_reading(run_block: dict[str, Any], sessions: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Build 'Lecture de ta sortie' verdict against pacing ceiling, pace regularity, HR drift, and PEM history."""
    from build import pacing as pacing_mod

    pacing_state = pacing_mod.cached_pacing_state() or pacing_mod.refresh_pacing_state()
    cfg = pacing_state["cfg"]
    ceiling, threshold = cfg["plafond_fc"], cfg["seuil_charge_min"]
    tier = pacing_mod.PACING_STAGES[cfg["palier"]]
    runs = [
        session
        for session in sessions
        if session["type"] == "Course"
        and (session.get("distance_km") or 0) >= MIN_RUN_KM
        and session.get("duree_min")
        and session["date"] <= run_block["date"]
    ]
    latest = runs[-1]
    day_entry = next((day for day in pacing_state["jours"] if day["date"] == run_block["date"]), None)
    zones = garmin_fitness_days().get("zones_fc") or []
    zone_secs = run_block.get("zones_fc_s") or []
    n_under = sum(1 for zone in zones[1:] if zone <= ceiling + 1)
    in_run = round(sum(zone_secs[n_under:]) / SECONDS_PER_MINUTE) if zone_secs else None
    day_mins = day_entry["min_plafond"] if day_entry and day_entry.get("min_plafond") is not None else in_run
    if day_mins is None:
        return None
    is_heavy = day_mins >= threshold
    load = day_mins if is_heavy or in_run is None else in_run
    ctx = _RunLoadContext(ceiling, threshold, day_mins, load, is_heavy, tier, cfg, pacing_mod)

    if is_heavy:
        title = "Trop fort pour ton palier" if tier["chargees_max"] == 0 else "Séance chargée"
    elif load >= SUSTAINED_LOAD_MIN:
        title = "Soutenu par moments"
    else:
        title = "Dans ta marge"

    km_splits = [sp for sp in latest.get("splits") or [] if (sp.get("m") or 0) >= MIN_SPLIT_METERS and sp.get("s")]
    effort_pt = _build_effort_point(run_block, latest, day_entry, zone_secs, pacing_state, ctx)
    pace_pt = _build_pace_point(run_block, km_splits, ctx)
    heart_pt = _build_heart_point(run_block, runs, km_splits)
    tolerance_pt = _build_tolerance_point(run_block, runs, pacing_state, ctx)

    points = [pt for pt in (effort_pt, pace_pt, heart_pt, tolerance_pt) if pt]
    for pt in points:
        pt["sous"] = pt["sous"].replace(" :", "\u00a0:").replace(" ;", "\u00a0;")
    return RunReadingBlock(title=f"{title}\u00a0: {load} min au-dessus de {ceiling} bpm", points=points).to_dict()


def _symptom_cell(ctx: _RecoveryContext, journal_day: dict[str, Any]) -> dict[str, Any]:
    """Grid cell for the day's strongest logged symptom."""
    sym_levels = [journal_day[key] for key, _ in ctx.pacing_mod.PACING_SYMPTOMS if journal_day.get(key) is not None]
    sym_help = ", ".join(
        f"{label.lower()} {SYMPTOM_SEVERITY_LABELS[journal_day[key]].lower()}"
        for key, label in ctx.pacing_mod.PACING_SYMPTOMS
        if journal_day.get(key)
    )
    if not sym_levels:
        return EMPTY_RECOVERY_CELL.to_dict()
    return RecoveryCell(
        value=SYMPTOM_SEVERITY_LABELS[max(sym_levels)],
        ok=max(sym_levels) < SYMPTOM_OK_BELOW,
        help=sym_help,
        level=max(sym_levels),
    ).to_dict()


def _journal_filled(ctx: _RecoveryContext, journal_day: dict[str, Any]) -> bool:
    """True when the journal has any symptom level or a PEM entry for the day."""
    return any(journal_day.get(key) is not None for key, _ in ctx.pacing_mod.PACING_SYMPTOMS) or "mpe" in journal_day


def _pem_cell(journal_day: dict[str, Any], filled: bool) -> dict[str, Any]:
    """Grid cell for the day's post-exertional malaise (PEM) entry."""
    if journal_day.get("mpe"):
        return RecoveryCell(value="Noté", ok=False, tone="rouge").to_dict()
    if filled:
        return RecoveryCell(value="Non", ok=True).to_dict()
    return EMPTY_RECOVERY_CELL.to_dict()


def _append_recovery_day(ctx: _RecoveryContext, grid: _RecoveryGrid, offset: int) -> None:
    day_iso = ctx.day_iso(offset)
    today_iso = ctx.today.isoformat()
    seen = day_iso <= today_iso
    g_day, journal_day = (ctx.garmin_days.get(day_iso, {}), ctx.journal.get(day_iso, {})) if seen else ({}, {})
    night_base = ctx.pacing_mod.night_baselines(ctx.garmin_days, day_iso)
    markers = {item["cle"]: item for item in ctx.pacing_mod.morning_markers(g_day, ctx.base_fc, night_base)}
    if day_iso == today_iso and not (g_day.get("sommeil_h") or g_day.get("lever")):
        markers.pop("bb", None)
    day_date = datetime.date.fromisoformat(day_iso)
    grid.days.append(
        RecoveryGridDay(
            date=day_iso,
            label="sortie" if offset == 0 else "réveil" if offset == ctx.close_offset else f"J+{offset}",
            short_label=f"{SHORT_WEEKDAYS[day_date.weekday()]}. {day_date.day}",
            is_today=day_iso == today_iso,
        ).to_dict()
    )
    for key in ("fc", "vfc", "sommeil", "bb"):
        marker = markers.get(key)
        cell = (
            RecoveryCell(value=marker["valeur"].replace(" bpm", "").replace(" ms", ""), ok=marker["ok"])
            if marker
            else EMPTY_RECOVERY_CELL
        )
        grid.rows[key].append(cell.to_dict())
    mins, screen_h = g_day.get("min_plafond"), journal_day.get("ecran_h") or 0
    threshold, screen_threshold = ctx.cfg["seuil_charge_min"], ctx.cfg["seuil_ecran_h"]
    load_cell = (
        RecoveryCell(
            value=f"{mins} min",
            ok=(mins < threshold and screen_h < screen_threshold) if offset < ctx.close_offset else None,
        )
        if mins is not None
        else EMPTY_RECOVERY_CELL
    )
    grid.rows["charge"].append(load_cell.to_dict())
    grid.rows["symptomes"].append(_symptom_cell(ctx, journal_day))
    filled = _journal_filled(ctx, journal_day)
    grid.rows["mpe"].append(_pem_cell(journal_day, filled))
    if offset and seen:
        bad = [RECOVERY_BAD_LABELS[key] for key in RECOVERY_BAD_LABELS if grid.rows[key][-1]["ok"] is False]
        if bad:
            grid.out_of_range[day_iso] = bad
        grid.logged = grid.logged or filled
        grid.has_data = grid.has_data or bool(markers) or filled
        grid.pem_day = grid.pem_day or (day_iso if journal_day.get("mpe") else None)


def _build_recovery_verdict(ctx: _RecoveryContext, grid: _RecoveryGrid) -> tuple[str, str, str]:
    finished = ctx.today >= ctx.run_date + datetime.timedelta(days=ctx.close_offset)
    if grid.pem_day:
        tier_msg = "retour au palier précédent, et une semaine" if int(ctx.cfg["palier"]) > 1 else "une semaine"
        return (
            "rouge",
            "Mauvaise récupération",
            f"Malaise noté {ctx.pacing_mod.day_in_sentence(grid.pem_day)} : {tier_msg} sans journée chargée.",
        )
    if any(len(vals) >= 2 for vals in grid.out_of_range.values()):
        bad_day = next(day for day, vals in grid.out_of_range.items() if len(vals) >= 2)
        return (
            "rouge",
            "Récupération difficile",
            f"{ctx.pacing_mod.relative_day_label(bad_day).capitalize()} : {', '.join(grid.out_of_range[bad_day])}.",
        )
    if grid.out_of_range:
        bad_day = next(iter(grid.out_of_range))
        return (
            "orange",
            "À surveiller",
            f"{ctx.pacing_mod.relative_day_label(bad_day).capitalize()} : {grid.out_of_range[bad_day][0]}.",
        )
    if not grid.has_data and ctx.today <= ctx.run_date + datetime.timedelta(days=1):
        day1 = ctx.pacing_mod.relative_day_label(ctx.day_iso(1))
        day2 = ctx.pacing_mod.relative_day_label(ctx.day_iso(2))
        return (
            "",
            "Trop tôt pour le dire",
            f"Regarde surtout {day1} et {day2} : le malaise arrive souvent 24 à 48 h après.",
        )
    if not grid.has_data:
        return (
            "",
            "Rien de relevé depuis la sortie",
            "Ni la montre ni le journal : pas de verdict possible.",
        )
    if not finished:
        return (
            "",
            "Bons signes pour l'instant",
            f"À confirmer {ctx.pacing_mod.until_wake_label(ctx.day_iso(ctx.close_offset))} : "
            "un malaise peut encore arriver.",
        )
    if grid.logged:
        return (
            "vert",
            "Bonne récupération",
            f"Rien d'anormal jusqu'au réveil de J+{ctx.close_offset}, journal compris.",
        )
    return (
        "",
        "Bons chiffres, symptômes non notés",
        "La montre ne voit pas tout : sans journal, ce n'est pas un verdict.",
    )


def _compute_recovery_thresholds(
    ctx: _RecoveryContext,
    baselines: dict[str, Any],
) -> tuple[float | None, int]:
    g0 = next(
        (
            ctx.garmin_days[ctx.day_iso(off)]
            for off in (0, -1, -2)
            if ctx.garmin_days.get(ctx.day_iso(off), {}).get("hrv_bas")
        ),
        {},
    )
    vfc_threshold = max(
        g0.get("hrv_bas") or 0,
        math.ceil(VFC_WEEKLY_RATIO * (g0.get("hrv_semaine") or 0)),
        math.floor(max(VFC_FLOOR_MS, baselines["vfc"] - VFC_BASELINE_MARGIN_MS)) + 1 if baselines.get("vfc") else 0,
    )
    display_base_fc = ctx.base_fc
    if display_base_fc and baselines.get("fc_repos"):
        display_base_fc = min(
            display_base_fc,
            min(val for val in (baselines["fc_semaine"], baselines["fc_repos"]) if val),
        )
    return display_base_fc, vfc_threshold


def _raw_metric_value(ctx: _RecoveryContext, key: str, day_iso: str) -> Any:
    g_day = ctx.garmin_days.get(day_iso, {})
    today_iso = ctx.today.isoformat()
    if day_iso > today_iso:
        return None
    if key == "bb" and day_iso == today_iso and not (g_day.get("sommeil_h") or g_day.get("lever")):
        return None
    if key != "charge" and ctx.pacing_mod.classify_night(g_day) not in ctx.pacing_mod.CALCULATED_NIGHT_STATES:
        return None
    val = g_day.get(RECOVERY_GARMIN_FIELDS[key])
    return round(val, 2) if isinstance(val, float) else val


def _build_recovery_note(window_days: int) -> str:
    hours = window_days * HOURS_PER_DAY
    return (
        f"La fenêtre post-effort couvre les {window_days} jours qui suivent l'effort et se ferme "
        f"au réveil du suivant ({hours} h et une nuit) : "
        "le malaise arrive souvent 24 à 48 h après l'effort. Il peut encore arriver après, "
        "parfois jusqu'à 72 h : une fois la fenêtre fermée, l'indice de récupération du matin, "
        "ton journal (symptômes marqués ou malaise noté aujourd'hui ou hier : 30 au plus) "
        "et le kilomètre test prennent le relais. "
        f"Un malaise noté au journal ouvre à son tour une fenêtre post-effort de {hours} h et une nuit, "
        "comme une journée chargée. "
        "Les chiffres du soir même ne prouvent rien. Les bons signes : FC au repos et VFC dans tes "
        "habitudes, une nuit qui répare, de l'énergie au réveil, pas de symptôme qui monte. "
        "Les mauvais : FC au repos plus haute de 5 bpm, VFC sous ta plage, nuit courte ou mauvaise, "
        "Body Battery sous 50 au réveil, journée chargée pendant la fenêtre, symptômes marqués, malaise. "
        "Les repères sont ceux du feu de Traitement ; le jour de la sortie, pris le matin, sert de "
        "comparaison et n'entre pas dans le verdict. Les repères de la nuit se lisent "
        "ici dans l'indice de récupération du matin (celui de « Ta récupération »), de la semaine "
        "d'avant au réveil qui ferme la fenêtre, la sortie en pointillé : "
        "leurs valeurs, jour par jour, sont dans sa fiche et dans celle de chaque jour de la piste. "
        "Tes symptômes passent avant la montre. Les temps de récupération "
        "affichés par la montre sont calibrés sur des sportifs sans maladie : ils ne sont pas repris ici."
    )


def _resting_hr_baseline(garmin_days: dict[str, Any], run_date: datetime.date) -> float | None:
    """Median resting heart rate over the days before the run, or None when too few samples."""
    fcs = [
        garmin_days[(run_date - datetime.timedelta(days=offset)).isoformat()]["fc_repos"]
        for offset in range(1, BASELINE_LOOKBACK_DAYS + 1)
        if garmin_days.get((run_date - datetime.timedelta(days=offset)).isoformat(), {}).get("fc_repos")
    ]
    return statistics.median(fcs) if len(fcs) >= MIN_BASELINE_FC_SAMPLES else None


def _recovery_guides_and_thresholds(
    display_base_fc: float | None, vfc_threshold: int, charge_threshold: int
) -> tuple[dict[str, str], dict[str, Any]]:
    """Per-row 'good' hint texts and numeric thresholds for the recovery grid."""
    fc_limit = round(display_base_fc) + RESTING_HR_MARGIN_BPM if display_base_fc else None
    guides = {
        "fc": f"bon : sous {fc_limit} bpm" if display_base_fc else "",
        "vfc": f"bon : {vfc_threshold} ms et plus" if vfc_threshold else "bon : dans ta plage",
        "sommeil": "bon : 6 h et plus, score 60 et plus",
        "bb": "bon : 50 et plus",
        "charge": f"bon : sous {charge_threshold} min",
        "symptomes": "bon : léger au plus",
        "mpe": "bon : aucun",
    }
    thresholds = {
        "fc": fc_limit,
        "vfc": vfc_threshold or None,
        "sommeil": MIN_SLEEP_HOURS,
        "bb": MIN_BODY_BATTERY,
        "charge": charge_threshold,
    }
    return guides, thresholds


def _index_series_view(index_series: list[dict[str, Any] | None]) -> list[dict[str, Any] | None]:
    """Wire view of the daily recovery index series (None for future days)."""
    return [
        IndexSeriesPoint(
            value=item["valeur"],
            state=item["etat"],
            night_state=item["nuit"],
            cap_reason=item["plafond"]["raison"] if item["plafond"] else "",
        ).to_dict()
        if item
        else None
        for item in index_series
    ]


def _recovery_rows(
    ctx: _RecoveryContext,
    grid: _RecoveryGrid,
    guides: dict[str, str],
    thresholds: dict[str, Any],
    series_offsets: range,
) -> list[dict[str, Any]]:
    """Wire rows of the recovery grid, with raw series and thresholds where available."""
    rows = []
    for key in grid.rows:
        row = RecoveryRow(
            key=key, name=RECOVERY_ROW_NAMES[key], icon=RECOVERY_ROW_ICONS[key], guide=guides[key], cells=grid.rows[key]
        )
        if key in thresholds:
            row.series = [_raw_metric_value(ctx, key, ctx.day_iso(offset)) for offset in series_offsets]
            row.threshold = thresholds[key]
        rows.append(row.to_dict())
    return rows


def recovery_block(run_day_iso: str) -> dict[str, Any] | None:
    """Build post-effort recovery grid from the run day through the wake-up closing the PEM window."""
    from build import pacing as pacing_mod

    pacing_state = pacing_mod.cached_pacing_state() or pacing_mod.refresh_pacing_state()
    cfg = pacing_state["cfg"]
    close_offset = cfg["fenetre_jours"] + 1
    run_date, today = datetime.date.fromisoformat(run_day_iso), datetime.date.today()
    if (today - run_date).days > MAX_RECOVERY_AGE_DAYS:
        return None
    try:
        garmin_days = json.loads(store_path("garmin.json").read_text(encoding="utf-8")).get("jours", {})
    except FileNotFoundError:
        return None  # no Garmin pass yet: no recovery block for this run
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "sante", "garmin.json", "Récupération après la sortie", error)
        return None
    journal = pacing_mod.read_pacing_journal()
    base_fc = _resting_hr_baseline(garmin_days, run_date)
    ctx = _RecoveryContext(run_date, today, close_offset, garmin_days, journal, base_fc, cfg, pacing_mod)
    baselines = pacing_mod.night_baselines(garmin_days, min(today.isoformat(), ctx.day_iso(close_offset)))

    grid = _RecoveryGrid()
    for offset in range(close_offset + 1):
        _append_recovery_day(ctx, grid, offset)

    state, verdict, text = _build_recovery_verdict(ctx, grid)
    display_base_fc, vfc_threshold = _compute_recovery_thresholds(ctx, baselines)
    guides, thresholds = _recovery_guides_and_thresholds(display_base_fc, vfc_threshold, cfg["seuil_charge_min"])
    series_offsets = range(-SERIES_PRE_RUN_DAYS, close_offset + 1)
    today_iso = today.isoformat()
    index_series = [
        recovery_day_index(garmin_days, journal, ctx.day_iso(offset), cfg) if ctx.day_iso(offset) <= today_iso else None
        for offset in series_offsets
    ]
    plan = pacing_plan()
    return RecoveryBlock(
        state=state,
        verdict=verdict,
        text=text.replace(" :", "\u00a0:"),
        days=grid.days,
        today_column=min(close_offset + 1, (today - run_date).days),
        end_label=pacing_mod.relative_day_label(ctx.day_iso(close_offset), True),
        window_days=close_offset - 1,
        index_series=_index_series_view(index_series),
        rows=_recovery_rows(ctx, grid, guides, thresholds, series_offsets),
        watch_items=[[symptom.icon, symptom.sign] for symptom in plan.named(plan.watched)],
        watch_text=plan.signs_text,
        asks_journal=run_date <= today <= run_date + datetime.timedelta(days=close_offset)
        and not journal.get(today_iso),
        note=_build_recovery_note(close_offset - 1),
    ).to_dict()
