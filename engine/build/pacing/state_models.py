"""Typed shapes of the pacing state computed by `build/pacing/__init__.py` once per build."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from build.wire_fields import OMITTED, add_set


@dataclass(slots=True)
class NightBaselines:
    """Medians of the clean nights of the 42 days before a day, and the lowest resting heart rate of its week."""

    nights: int
    sleep_hr: float | None
    hrv: float | None
    deep_sleep_h: float | None
    recharge: float | None
    stress: float | None
    respiration: float | None
    sleep_h: float | None
    resting_hr: float | None
    week_resting_hr: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "nuits": self.nights,
            "fc_sommeil": self.sleep_hr,
            "vfc": self.hrv,
            "profond": self.deep_sleep_h,
            "recharge": self.recharge,
            "stress": self.stress,
            "respiration": self.respiration,
            "sommeil": self.sleep_h,
            "fc_repos": self.resting_hr,
            "fc_semaine": self.week_resting_hr,
        }


@dataclass(slots=True)
class NightMarker:
    """A morning marker judged against a threshold (night-check markers and the wake Body Battery)."""

    key: str
    label: str
    value: Any
    guide: str
    ok: bool
    base: Any = OMITTED
    zone: Any = OMITTED
    waiting: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the keys that were never set."""
        out: dict[str, Any] = {"cle": self.key, "nom": self.label, "valeur": self.value, "repere": self.guide}
        add_set(out, ("base", self.base))
        out["ok"] = self.ok
        add_set(out, ("zone", self.zone), ("attente", self.waiting))
        return out


@dataclass(slots=True)
class MeasuredNightMarker:
    """The HRV, resting heart-rate or sleep marker: it writes `base` after `ok`, unlike `NightMarker`."""

    key: str
    label: str
    value: str
    guide: str
    ok: bool
    base: Any = OMITTED
    zone: Any = OMITTED
    long: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the keys that were never set."""
        out: dict[str, Any] = {
            "cle": self.key,
            "nom": self.label,
            "valeur": self.value,
            "repere": self.guide,
            "ok": self.ok,
        }
        add_set(out, ("base", self.base), ("zone", self.zone), ("long", self.long))
        return out


@dataclass(slots=True)
class PacingTimelineDay:
    """One day of the 28-day pacing timeline, before the risk flags are added."""

    date: str
    minutes_above_ceiling: Any
    steps: Any
    resting_hr: Any
    max_hr: Any
    hrv: Any
    heavy: bool
    cause: str | None
    journal: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "date": self.date,
            "min_plafond": self.minutes_above_ceiling,
            "pas": self.steps,
            "fc_repos": self.resting_hr,
            "fc_max": self.max_hr,
            "vfc": self.hrv,
            "lourd": self.heavy,
            "cause": self.cause,
            "journal": self.journal,
        }


@dataclass(slots=True)
class PostEffortWindow:
    """The post-effort window opened by the most recent heavy day or logged crash."""

    since: str
    until: str
    end: str
    cause: str
    crash: bool
    minutes: Any
    screen_hours: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "depuis": self.since,
            "jusqua": self.until,
            "fin": self.end,
            "cause": self.cause,
            "malaise": self.crash,
            "min": self.minutes,
            "ecran_h": self.screen_hours,
        }


@dataclass(slots=True)
class LastBodyBattery:
    """Latest Body Battery reading of the 7-day curve."""

    value: Any
    when: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"valeur": self.value, "quand": self.when}


@dataclass(slots=True)
class RecoveryTrends:
    """Seven-night recovery series and 7-day Body Battery curve of 'Ton énergie'."""

    names: list[str]
    hrv: list[Any]
    resting_hr: list[Any]
    sleep_h: list[Any]
    reference_hr: float | None
    hrv_range: list[Any] | None
    hrv_average: Any
    sleep_score: Any
    body_battery: list[list[Any]]
    last_body_battery: LastBodyBattery | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "noms": self.names,
            "vfc": self.hrv,
            "fc": self.resting_hr,
            "sommeil": self.sleep_h,
            "fc_ref": self.reference_hr,
            "vfc_plage": self.hrv_range,
            "vfc_moyenne": self.hrv_average,
            "score": self.sleep_score,
            "bb": self.body_battery,
            "bb_dernier": self.last_body_battery.to_dict() if self.last_body_battery else None,
        }


@dataclass(slots=True)
class TodayYesterdayFields:
    """Heart curve, sleep window, minutes above the ceiling and steps of today and yesterday."""

    curve: list[Any]
    yesterday_curve: list[Any]
    sleep_today: dict[str, Any]
    sleep_yesterday: dict[str, Any]
    minutes_today: Any
    minutes_yesterday: Any
    steps_today: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "courbe": self.curve,
            "courbe_hier": self.yesterday_curve,
            "sommeil_auj": self.sleep_today,
            "sommeil_hier": self.sleep_yesterday,
            "min_auj": self.minutes_today,
            "min_hier": self.minutes_yesterday,
            "pas_auj": self.steps_today,
        }


@dataclass(slots=True)
class PacingState:
    """Today's pacing state: light, markers, timeline, window, trends, journal and baselines."""

    cfg: dict[str, Any]
    light: str
    reason: str
    advice: str
    markers: list[dict[str, Any]]
    days: list[dict[str, Any]]
    window: dict[str, Any] | None
    in_risk: bool
    trends: dict[str, Any]
    strong_symptoms: Any
    journal_today: dict[str, Any]
    journal_yesterday: dict[str, Any]
    days_without_crash: int
    since: str
    logged_days: int
    last_crash: str | None
    heavy_days_7: list[str]
    today_fields: TodayYesterdayFields
    baselines: dict[str, Any]
    night_state: str
    provisional: dict[str, str]
    average_steps_7: int | None
    hrv: Any
    hrv_week: Any
    light_history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "cfg": self.cfg,
            "feu": self.light,
            "pourquoi": self.reason,
            "conseil": self.advice,
            "marqueurs": self.markers,
            "jours": self.days,
            "fenetre": self.window,
            "risque": self.in_risk,
            "tendances": self.trends,
            "symptomes_forts": self.strong_symptoms,
            "journal_auj": self.journal_today,
            "journal_hier": self.journal_yesterday,
            "jours_sans": self.days_without_crash,
            "depuis": self.since,
            "renseignes": self.logged_days,
            "dernier_mpe": self.last_crash,
            "chargees7": self.heavy_days_7,
            **self.today_fields.to_dict(),
            "bases": self.baselines,
            "nuit": self.night_state,
            "provisoires": self.provisional,
            "pas_moy7": self.average_steps_7,
            "vfc": self.hrv,
            "vfc_semaine": self.hrv_week,
            "feux": self.light_history,
        }


@dataclass(slots=True)
class LightHistoryDay:
    """Traffic light of one past day; `light` is None for a green that no night reading backs."""

    date: str
    light: str | None
    reason: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "date": self.date,
            "feu": self.light,
            "pourquoi": self.reason,
        }
