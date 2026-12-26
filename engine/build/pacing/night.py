"""Night data and morning-check markers of the pacing plan: baselines, thresholds, marker rules.

Pure: the Garmin days are parameters. The night classification itself stays in `build/pacing/__init__.py` because it
reads the Paris clock through `paris_now`, which the tests patch there. `build.pacing` re-exports the public names.
"""

from __future__ import annotations

import datetime
import statistics
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from build.formatters import SECONDS_PER_HOUR
from build.pacing.state_models import MeasuredNightMarker, NightBaselines, NightMarker
from core.dates_fr import duration_fr
from core.pacing_plan import pacing_plan

# Thresholds below were coded with the pacing theme; no dated instruction from the owner is recorded for them
# (CLAUDE.md, decisions.md, changelog), so change one only after asking them.
SLEEP_SCORE_MAX = 100  # a night without a Garmin sleep score is treated as perfect, never as an alert
BODY_BATTERY_MAX = 100
SLEEP_HR_ALERT_ABOVE_BASELINE_BPM = 5  # sleeping heart rate this far above its baseline is a signal
SLEEP_HR_REST_ABOVE_BASELINE_BPM = 2  # ... and within this margin it counts as rested
MORNING_BASELINE_DAYS = 42  # rolling window of the morning-check baselines (six weeks)
MORNING_BASELINE_MIN_NIGHTS = 7  # qualifying nights needed inside that window before a baseline is used

# --- Morning-check rules --------------------------------------------------------------------------------------
# Thresholds of the pacing plan, calibrated on the watch readings of one person; each one flags a morning marker as
# "signal" (alert) or "repos" (rested). Units are in the name.
BASELINE_CLEAN_NIGHT_MAX_PREVIOUS_DAY_MIN_ABOVE_CEILING = (
    20  # a reference night follows a day under 20 min over the ceiling
)
BASELINE_CLEAN_NIGHT_MAX_RESPIRATION_PER_MIN = 15
BASELINE_CLEAN_NIGHT_MIN_HRV_MS = 40
BASELINE_MISSING_HRV_MS = 99  # a night without HRV is not excluded from the baseline
WEEK_RESTING_HR_DAYS = 7
HRV_ALERT_RATIO_OF_WEEKLY_AVERAGE = 0.85
HRV_ALERT_BELOW_BASELINE_MS = 10
HRV_RESTED_BELOW_BASELINE_MS = 4
RESTING_HR_ALERT_ABOVE_BASE_BPM = 5
RESTING_HR_RESTED_ABOVE_BASELINE_BPM = 2
SLEEP_ALERT_BELOW_SCORE = 60
SLEEP_ALERT_BELOW_HOURS = 6
SLEEP_LONG_ABOVE_BASELINE_HOURS = 1.5
WAKE_BODY_BATTERY_ALERT_BELOW = 50
FULL_WAKE_BODY_BATTERY = 95
RECHARGE_BEDTIME_HEADROOM = 5  # a recharge cannot exceed 100 minus the bedtime Body Battery, less this margin
DEEP_SLEEP_ALERT_BELOW_HOURS = 0.8
SLEEP_STRESS_ALERT_FROM = 20
SLEEP_RESPIRATION_ALERT_FROM_PER_MIN = 14
RECHARGE_ALERT_BELOW = 50
RECHARGE_RESTED_FROM = 60

# Night states whose markers are reliable enough to inform both the morning check and the traffic light.
CALCULATED_NIGHT_STATES = ("complète", "résumé en attente")
NIGHT_WITHOUT_MARKERS_TEXT: dict[str, str] = {
    "pas calculée": "nuit pas encore calculée",
    "incomplète": "nuit incomplète",
    "non portée": "pas de relevé cette nuit",
    "absente": "pas encore de relevé de la nuit",
}


@dataclass(slots=True)
class _NightMarkerSpec:
    """Specification for a single night-check morning marker."""

    key: str
    label: str
    value: Any
    text: str
    base: str | None
    is_signal: Callable[[Any], bool]
    is_rest: Callable[[Any], bool] | None = None


def night_recorded(a: dict[str, Any]) -> bool:
    """Return True when Garmin recorded sleep duration or any sleep stage for the night."""
    return any(a.get(k) for k in ("sommeil_h", "sommeil_profond_h", "sommeil_leger_h", "sommeil_rem_h"))


def night_traces(a: dict[str, Any]) -> list[str]:
    """Return overnight watch-worn indicators when Garmin has not yet computed sleep stages."""
    hours = [h for h, v in (a.get("fc_heures") or []) + (a.get("fc_2min") or []) if v]
    night_hr = any("01:00" <= h < "07:00" for h in hours)
    bb_vals = [v for h, v in a.get("bb_courbe") or [] if h < "07:00" and v is not None]
    daytime_only = not night_hr and any(h >= "07:00" for h in hours)
    traces = (
        (["cœur la nuit"] if night_hr else [])
        + (["Body Battery qui monte"] if any(y > x for x, y in zip(bb_vals, bb_vals[1:])) else [])
        + (["VFC"] if a.get("hrv_nuit") else [])
    )
    if not daytime_only:
        traces += (["recharge"] if (a.get("bb_recharge") or 0) > 0 else []) + (
            ["FC au repos"] if a.get("fc_repos") else []
        )
    return traces


def bedtime_body_battery(a: dict[str, Any]) -> int | float | None:
    """Estimate bedtime Body Battery as the pre-wake curve minimum, falling back to daily minimum."""
    pre_wake = [x for h, x in a.get("bb_courbe") or [] if h <= (a.get("lever") or "23:59") and x is not None]
    return min(pre_wake) if pre_wake else a.get("body_battery_min")


def night_baselines(garmin_days: dict[str, Any], day_iso: str) -> dict[str, Any]:
    """Compute rolling 42-day clean-night median baselines and 7-day lowest resting HR."""
    anchor = datetime.date.fromisoformat(day_iso)
    ref_nights: list[dict[str, Any]] = []
    for offset in range(1, MORNING_BASELINE_DAYS + 1):
        night = garmin_days.get((anchor - datetime.timedelta(days=offset)).isoformat()) or {}
        prev_day = garmin_days.get((anchor - datetime.timedelta(days=offset + 1)).isoformat()) or {}
        if (
            night_recorded(night)
            and (prev_day.get("min_plafond") or 0) < BASELINE_CLEAN_NIGHT_MAX_PREVIOUS_DAY_MIN_ABOVE_CEILING
            and (night.get("resp_sommeil") or 0) < BASELINE_CLEAN_NIGHT_MAX_RESPIRATION_PER_MIN
            and (night.get("hrv_nuit") or BASELINE_MISSING_HRV_MS) >= BASELINE_CLEAN_NIGHT_MIN_HRV_MS
        ):
            ref_nights.append(night)

    def median_metric(field: str) -> float | None:
        """Median of a field over the reference nights, once enough nights qualify."""
        vals = [g[field] for g in ref_nights if g.get(field)]
        return statistics.median(vals) if len(vals) >= MORNING_BASELINE_MIN_NIGHTS else None

    week_rhr = [
        g["fc_repos"]
        for g in (
            garmin_days.get((anchor - datetime.timedelta(days=k)).isoformat()) or {}
            for k in range(1, WEEK_RESTING_HR_DAYS + 1)
        )
        if night_recorded(g) and g.get("fc_repos")
    ]
    return NightBaselines(
        nights=len(ref_nights),
        sleep_hr=median_metric("fc_sommeil"),
        hrv=median_metric("hrv_nuit"),
        deep_sleep_h=median_metric("sommeil_profond_h"),
        recharge=median_metric("bb_recharge"),
        stress=median_metric("stress_sommeil"),
        respiration=median_metric("resp_sommeil"),
        sleep_h=median_metric("sommeil_h"),
        resting_hr=median_metric("fc_repos"),
        week_resting_hr=min(week_rhr) if week_rhr else None,
    ).to_dict()


def _format_hours_fr(hours: float) -> str:
    """Format fractional hours as French `H h MM` (rolling 60 minutes to the next hour)."""
    return duration_fr(hours * SECONDS_PER_HOUR)


def _build_night_marker(spec: _NightMarkerSpec) -> dict[str, Any]:
    """Build a morning-check night marker dictionary, handling pending daily-summary values."""
    if not spec.value:
        return NightMarker(
            key=spec.key,
            label=spec.label,
            value="",
            guide="",
            base=spec.base or "",
            ok=True,
            zone="attente",
            waiting=True,
        ).to_dict()
    signal = spec.is_signal(spec.value)
    zone = "signal" if signal else "repos" if spec.is_rest is None or spec.is_rest(spec.value) else "entre"
    return NightMarker(
        key=spec.key,
        label=spec.label,
        value=spec.text,
        guide=f"base {spec.base}" if spec.base else "",
        base=spec.base or "",
        ok=not signal,
        zone=zone,
    ).to_dict()


def _hrv_marker(entry: dict[str, Any], baselines: dict[str, Any]) -> dict[str, Any]:
    """Build the overnight HRV marker, judged against the Garmin weekly range and the personal baseline."""
    ref, low, val = entry.get("hrv_semaine"), entry.get("hrv_bas"), entry["hrv_nuit"]
    ko = bool((low and val < low) or (ref and val < HRV_ALERT_RATIO_OF_WEEKLY_AVERAGE * ref))
    marker = MeasuredNightMarker(
        key="vfc",
        label="VFC de la nuit",
        value=f"{val} ms",
        guide=f"moyenne {ref} ms" if ref else "",
        ok=not ko,
    )
    if baselines.get("vfc"):
        ko = ko or val <= max(pacing_plan().hrv_floor_ms, baselines["vfc"] - HRV_ALERT_BELOW_BASELINE_MS)
        marker.ok = not ko
        marker.base = f"{round(baselines['vfc'])} ms"
        marker.zone = "signal" if ko else "repos" if val >= baselines["vfc"] - HRV_RESTED_BELOW_BASELINE_MS else "entre"
    return marker.to_dict()


def _resting_hr_marker(
    entry: dict[str, Any], base_fc: float | None, baselines: dict[str, Any], has_sleep: bool
) -> dict[str, Any]:
    """Build the resting heart-rate marker against the 14-day habit and, once slept, the 42-night baseline."""
    val = entry["fc_repos"]
    ok = val < base_fc + RESTING_HR_ALERT_ABOVE_BASE_BPM if base_fc else True
    marker = MeasuredNightMarker(
        key="fc",
        label="FC au repos",
        value=f"{val} bpm",
        guide=f"habituelle {round(base_fc)} bpm" if base_fc else "",
        ok=ok,
    )
    if has_sleep and baselines.get("fc_repos"):
        ok = (
            ok
            and val
            < min(x for x in (baselines["fc_semaine"], baselines["fc_repos"]) if x) + RESTING_HR_ALERT_ABOVE_BASE_BPM
        )
        rested = val <= baselines["fc_repos"] + RESTING_HR_RESTED_ABOVE_BASELINE_BPM
        marker.ok = ok
        marker.base = f"{round(baselines['fc_repos'])} bpm"
        marker.zone = "signal" if not ok else "repos" if rested else "entre"
    return marker.to_dict()


def _sleep_duration_marker(entry: dict[str, Any], baselines: dict[str, Any]) -> dict[str, Any]:
    """Build the sleep-duration marker (short or low-score nights are alerts)."""
    marker = MeasuredNightMarker(
        key="sommeil",
        label="Sommeil",
        value=_format_hours_fr(entry["sommeil_h"]),
        guide=f"score {entry['score_sommeil']}" if entry.get("score_sommeil") else "",
        ok=not (
            (entry.get("score_sommeil") or SLEEP_SCORE_MAX) < SLEEP_ALERT_BELOW_SCORE
            or entry["sommeil_h"] < SLEEP_ALERT_BELOW_HOURS
        ),
    )
    if baselines.get("sommeil"):
        marker.base = _format_hours_fr(baselines["sommeil"])
        marker.long = entry["sommeil_h"] >= baselines["sommeil"] + SLEEP_LONG_ABOVE_BASELINE_HOURS
    return marker.to_dict()


def _build_core_markers(
    entry: dict[str, Any],
    base_fc: float | None,
    baselines: dict[str, Any],
    has_sleep: bool,
) -> list[dict[str, Any]]:
    """Build HRV, resting HR, sleep duration, and wake Body Battery markers."""
    markers: list[dict[str, Any]] = []
    if entry.get("hrv_nuit"):
        markers.append(_hrv_marker(entry, baselines))
    if entry.get("fc_repos") and (base_fc or (has_sleep and baselines.get("fc_repos"))):
        markers.append(_resting_hr_marker(entry, base_fc, baselines, has_sleep))
    if entry.get("sommeil_h"):
        markers.append(_sleep_duration_marker(entry, baselines))
    if entry.get("body_battery_max") is not None:
        markers.append(
            NightMarker(
                key="bb",
                label="Body Battery au réveil",
                value=str(entry["body_battery_max"]),
                guide="sur 100",
                ok=entry["body_battery_max"] >= WAKE_BODY_BATTERY_ALERT_BELOW,
            ).to_dict()
        )
    return markers


def _night_marker_specs(entry: dict[str, Any], baselines: dict[str, Any]) -> list[_NightMarkerSpec]:
    """Describe the sleep HR, deep sleep, Body Battery recharge, sleep stress, and respiration markers."""
    bedtime_bb = bedtime_body_battery(entry)
    full_wake = (entry.get("body_battery_max") or 0) >= FULL_WAKE_BODY_BATTERY

    def capped_threshold(target: int) -> float:
        """Cap a recharge target by what the bedtime Body Battery still allows."""
        return (
            min(target, BODY_BATTERY_MAX - bedtime_bb - RECHARGE_BEDTIME_HEADROOM) if bedtime_bb is not None else target
        )

    specs = [
        _NightMarkerSpec(
            key="fc_sommeil",
            label="Cœur pendant le sommeil",
            value=entry.get("fc_sommeil"),
            text=f"{round(entry.get('fc_sommeil') or 0)} bpm",
            base=f"{round(baselines['fc_sommeil'])} bpm" if baselines.get("fc_sommeil") else None,
            is_signal=lambda v: (
                bool(baselines.get("fc_sommeil")) and v >= baselines["fc_sommeil"] + SLEEP_HR_ALERT_ABOVE_BASELINE_BPM
            ),
            is_rest=lambda v: (
                not baselines.get("fc_sommeil") or v <= baselines["fc_sommeil"] + SLEEP_HR_REST_ABOVE_BASELINE_BPM
            ),
        ),
        _NightMarkerSpec(
            key="profond",
            label="Sommeil profond",
            value=entry.get("sommeil_profond_h"),
            text=_format_hours_fr(entry.get("sommeil_profond_h") or 0),
            base=_format_hours_fr(baselines["profond"]) if baselines.get("profond") else None,
            is_signal=lambda v: v < DEEP_SLEEP_ALERT_BELOW_HOURS,
        ),
        _NightMarkerSpec(
            key="recharge",
            label="Recharge de la Body Battery",
            value=entry.get("bb_recharge"),
            text=f"+{entry.get('bb_recharge')}",
            base=f"+{round(baselines['recharge'])}" if baselines.get("recharge") else None,
            is_signal=lambda v: not full_wake and v < capped_threshold(RECHARGE_ALERT_BELOW),
            is_rest=lambda v: full_wake or v >= capped_threshold(RECHARGE_RESTED_FROM),
        ),
        _NightMarkerSpec(
            key="stress",
            label="Stress pendant le sommeil",
            value=entry.get("stress_sommeil"),
            text=f"{round(entry.get('stress_sommeil') or 0)}",
            base=f"{round(baselines['stress'])}" if baselines.get("stress") else None,
            is_signal=lambda v: v >= SLEEP_STRESS_ALERT_FROM,
        ),
        _NightMarkerSpec(
            key="respiration",
            label="Respiration pendant le sommeil",
            value=entry.get("resp_sommeil"),
            text=f"{round(entry.get('resp_sommeil') or 0)} /min",
            base=f"{round(baselines['respiration'])} /min" if baselines.get("respiration") else None,
            is_signal=lambda v: v >= SLEEP_RESPIRATION_ALERT_FROM_PER_MIN,
        ),
    ]
    return specs


def _note_capped_recharge(marker: dict[str, Any], entry: dict[str, Any]) -> None:
    """Explain a recharge zone that the wake-up Body Battery ceiling moved away from the raw 50/60 thresholds."""
    recharge = entry.get("bb_recharge")
    raw_zone = (
        "signal"
        if (recharge or 0) < RECHARGE_ALERT_BELOW
        else "repos"
        if (recharge or 0) >= RECHARGE_RESTED_FROM
        else "entre"
    )
    if recharge and entry.get("body_battery_max") is not None and marker["zone"] != raw_zone:
        marker["note"] = f"{entry['body_battery_max']} au réveil"


def _append_night_check_markers(
    markers: list[dict[str, Any]],
    entry: dict[str, Any],
    baselines: dict[str, Any],
) -> None:
    """Append sleep HR, deep sleep, Body Battery recharge, sleep stress, and respiration markers."""
    for spec in _night_marker_specs(entry, baselines):
        marker = _build_night_marker(spec)
        if spec.key == "recharge":
            _note_capped_recharge(marker, entry)
        markers.append(marker)
