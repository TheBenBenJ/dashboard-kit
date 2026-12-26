"""Pure computations of the pacing state: timeline days, post-effort window, traffic light, trends, streaks.

`compute_pacing_state` in `build/pacing/__init__.py` reads the stores and calls these with the data; the tests read
`_active_post_effort_window` and `_build_recovery_trends` on `build.pacing`, which re-exports them.
"""

from __future__ import annotations

import datetime
import statistics
from typing import Any

from build.context import date_fr
from build.pacing.labels import relative_day_label
from build.pacing.night import CALCULATED_NIGHT_STATES, NIGHT_WITHOUT_MARKERS_TEXT
from build.pacing.rules import PACING_SYMPTOMS
from build.pacing.state_models import (
    LastBodyBattery,
    PacingTimelineDay,
    PostEffortWindow,
    RecoveryTrends,
    TodayYesterdayFields,
)

LAST_NIGHT_SEARCH_DAYS = 8  # how far back to look for the latest night that has data

# --- Timeline windows -----------------------------------------------------------------------------------------
PACING_TIMELINE_DAYS = 28
TREND_DAYS = 7
RESTING_HR_BASE_DAYS = 14
RESTING_HR_BASE_MIN_VALUES = 5


def _opens_window(day: dict[str, Any]) -> bool:
    """Return True if a day's load or logged PEM opens a post-effort window."""
    return bool(day["lourd"] or day["journal"].get("mpe"))


def _build_pacing_days(
    garmin_days: dict[str, Any],
    journal: dict[str, Any],
    cfg: dict[str, Any],
    today: datetime.date,
) -> list[dict[str, Any]]:
    """Build the 28-day pacing timeline with heavy-day flags and post-effort risk markers."""
    symptom_keys = [k for k, _ in PACING_SYMPTOMS]
    days: list[dict[str, Any]] = []
    for offset in range(PACING_TIMELINE_DAYS - 1, -1, -1):
        day_iso = (today - datetime.timedelta(days=offset)).isoformat()
        g_day, journal_day = garmin_days.get(day_iso, {}), journal.get(day_iso, {})
        above_min = g_day.get("min_plafond")
        heavy_hr = above_min is not None and above_min >= cfg["seuil_charge_min"]
        heavy_screen = (journal_day.get("ecran_h") or 0) >= cfg["seuil_ecran_h"]
        days.append(
            PacingTimelineDay(
                date=day_iso,
                minutes_above_ceiling=above_min,
                steps=g_day.get("pas"),
                resting_hr=g_day.get("fc_repos"),
                max_hr=g_day.get("fc_max"),
                hrv=g_day.get("hrv_nuit"),
                heavy=heavy_hr or heavy_screen,
                cause="effort" if heavy_hr else "écran" if heavy_screen else None,
                journal={
                    k: journal_day[k]
                    for k in symptom_keys + ["mpe", "ecran_h", "note"]
                    if journal_day.get(k) is not None
                },
            ).to_dict()
        )

    window_days = cfg["fenetre_jours"]
    for idx, day in enumerate(days):
        trigger = next(
            (days[k] for k in range(idx - 1, max(0, idx - window_days) - 1, -1) if _opens_window(days[k])), None
        )
        day["risque"], day["fenetre_depuis"] = bool(trigger), trigger["date"] if trigger else None
    return days


def _active_post_effort_window(days: list[dict[str, Any]], window_days: int) -> dict[str, Any] | None:
    """Return the active post-effort window triggered by the most recent heavy day or PEM."""
    for offset in range(window_days + 1):
        day = days[-1 - offset]
        if _opens_window(day):
            start = datetime.date.fromisoformat(day["date"])
            return PostEffortWindow(
                since=day["date"],
                until=(start + datetime.timedelta(days=window_days)).isoformat(),
                end=(start + datetime.timedelta(days=window_days + 1)).isoformat(),
                cause=day["cause"] or "malaise",
                crash=bool(day["journal"].get("mpe")),
                minutes=day["min_plafond"],
                screen_hours=day["journal"].get("ecran_h"),
            ).to_dict()
    return None


def _evaluate_traffic_light(
    markers: list[dict[str, Any]],
    journal_today: dict[str, Any],
    journal_yesterday: dict[str, Any],
    in_risk_window: bool,
    night_state: str,
    window_days: int,
) -> tuple[str, str, list[str]]:
    """Compute the daily traffic light (`vert`/`orange`/`rouge`), reason text, and strong symptoms."""
    alerts = [m for m in markers if not m["ok"]]
    strong_symptoms = [label for key, label in PACING_SYMPTOMS if (journal_today.get(key) or 0) >= 2]
    has_pem = bool(journal_today.get("mpe") or journal_yesterday.get("mpe"))
    alert_count = len(alerts) + (1 if strong_symptoms else 0)

    if has_pem:
        return (
            "rouge",
            "malaise post-effort noté " + ("aujourd'hui" if journal_today.get("mpe") else "hier"),
            strong_symptoms,
        )
    if in_risk_window and alert_count:
        detail = ", ".join(m["nom"].lower() for m in alerts) or "symptômes marqués"
        return "rouge", "fenêtre post-effort et " + detail, strong_symptoms
    if alert_count >= 2:
        return "rouge", "plusieurs signaux en alerte", strong_symptoms
    if in_risk_window:
        return "orange", "fenêtre post-effort", strong_symptoms
    if alert_count:
        reason = (alerts[0]["nom"].lower() + " en alerte") if alerts else "symptômes marqués"
        return "orange", reason, strong_symptoms

    night_label = (
        "marqueurs dans ta norme"
        if night_state in CALCULATED_NIGHT_STATES
        else NIGHT_WITHOUT_MARKERS_TEXT.get(night_state, "pas de relevé de la nuit")
    )
    lookback = {1: "hier", 2: "hier ni avant-hier"}.get(window_days, f"ces {window_days} derniers jours")
    return "vert", f"{night_label}, pas d'effort chargé {lookback}", strong_symptoms


def _build_recovery_trends(
    garmin_days: dict[str, Any],
    base_fc: float | None,
    today: datetime.date,
) -> dict[str, Any]:
    """Build 7-night recovery series and 7-day Body Battery curve for 'Ton énergie'."""

    def iso_back(offset: int) -> str:
        """ISO date `offset` days before today."""
        return (today - datetime.timedelta(days=offset)).isoformat()

    end_offset = next(
        (
            n
            for n in range(LAST_NIGHT_SEARCH_DAYS)
            if any(garmin_days.get(iso_back(n), {}).get(k) is not None for k in ("hrv_nuit", "fc_repos", "sommeil_h"))
        ),
        0,
    )
    nights = [iso_back(n) for n in range(end_offset + TREND_DAYS - 1, end_offset - 1, -1)]
    bb_days = [
        [iso_back(n), garmin_days.get(iso_back(n), {}).get("bb_courbe") or []] for n in range(TREND_DAYS - 1, -1, -1)
    ]
    bb_last = next(((day, curve[-1]) for day, curve in reversed(bb_days) if curve), None)
    return RecoveryTrends(
        names=[relative_day_label(d) for d in nights],
        hrv=[garmin_days.get(d, {}).get("hrv_nuit") for d in nights],
        resting_hr=[garmin_days.get(d, {}).get("fc_repos") for d in nights],
        sleep_h=[garmin_days.get(d, {}).get("sommeil_h") for d in nights],
        reference_hr=base_fc,
        hrv_range=next(
            (
                [garmin_days[d]["hrv_bas"], garmin_days[d]["hrv_haut"]]
                for d in reversed(nights)
                if garmin_days.get(d, {}).get("hrv_bas") and garmin_days[d].get("hrv_haut")
            ),
            None,
        ),
        hrv_average=next(
            (garmin_days[d]["hrv_semaine"] for d in reversed(nights) if garmin_days.get(d, {}).get("hrv_semaine")),
            None,
        ),
        sleep_score=next(
            (garmin_days[d]["score_sommeil"] for d in reversed(nights) if garmin_days.get(d, {}).get("score_sommeil")),
            None,
        ),
        body_battery=bb_days,
        last_body_battery=(
            LastBodyBattery(value=bb_last[1][1], when=relative_day_label(bb_last[0]) + ", " + date_fr(bb_last[1][0]))
            if bb_last
            else None
        ),
    ).to_dict()


def _crash_free_streak(
    journal: dict[str, Any], stage_since: str | None, today: datetime.date
) -> tuple[list[str], str, int, int]:
    """Return `(pem_days, streak_start_iso, crash_free_days, logged_days)` from the symptom journal."""
    today_iso = today.isoformat()
    pems = sorted(d for d, e in journal.items() if e.get("mpe"))
    since = stage_since or today_iso
    if pems and pems[-1] >= since:
        since = (datetime.date.fromisoformat(pems[-1]) + datetime.timedelta(days=1)).isoformat()
    days_without = max(0, (today - datetime.date.fromisoformat(since)).days)
    logged_count = sum(1 for d in journal if since <= d < today_iso)
    return pems, since, days_without, logged_count


def _resting_hr_baseline(garmin_days: dict[str, Any], today: datetime.date) -> float | None:
    """Median resting heart rate of the previous 14 days (needs at least 5 values), else None."""
    previous = [
        garmin_days[iso]
        for iso in ((today - datetime.timedelta(days=n)).isoformat() for n in range(1, RESTING_HR_BASE_DAYS + 1))
        if iso in garmin_days
    ]
    values = [x["fc_repos"] for x in previous if x.get("fc_repos")]
    return statistics.median(values) if len(values) >= RESTING_HR_BASE_MIN_VALUES else None


def _today_and_yesterday_fields(
    garmin_days: dict[str, Any], today_garmin: dict[str, Any], yesterday_iso: str
) -> TodayYesterdayFields:
    """Pick the heart curve, sleep window, minutes above ceiling, and steps of today and yesterday."""
    yesterday = garmin_days.get(yesterday_iso, {})
    sleep_keys = ("coucher", "lever", "sommeil_h")
    return TodayYesterdayFields(
        curve=today_garmin.get("fc_2min") or [],
        yesterday_curve=yesterday.get("fc_2min") or [],
        sleep_today={k: today_garmin.get(k) for k in sleep_keys},
        sleep_yesterday={k: yesterday.get(k) for k in sleep_keys},
        minutes_today=today_garmin.get("min_plafond"),
        minutes_yesterday=yesterday.get("min_plafond"),
        steps_today=today_garmin.get("pas"),
    )
