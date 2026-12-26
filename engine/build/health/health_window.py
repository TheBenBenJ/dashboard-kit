"""The data window and output buffers of the Santé reading, with its date and number helpers.

`build.health.theme_health` re-exports `_HealthWindow` and `_HealthAccumulator`, which the tests read there.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from typing import Any

from build.formatters import SECONDS_PER_HOUR, SECONDS_PER_MINUTE
from core.dates_fr import duration_fr
from core.models import AnalysisPoint, KpiItem

_CARDIO_TYPES = ("Course", "Foot", "Cardio", "Vélo", "Marche", "Natation", "Randonnée")
_STRENGTH_TYPES = ("Musculation", "Renforcement")


@dataclass(slots=True)
class _HealthWindow:
    """Normalized health dataset and rolling day windows for `build_health_theme`."""

    data: dict[str, Any]
    days: list[dict[str, Any]]
    week_days: list[dict[str, Any]]
    prev_days: list[dict[str, Any]]
    sessions: list[dict[str, Any]]
    today: datetime.date


@dataclass(slots=True)
class _HealthAccumulator:
    """Mutable output buffers collected across health sections."""

    points: list[AnalysisPoint] = field(default_factory=list)
    kpis: list[KpiItem] = field(default_factory=list)
    charts: list[Any] = field(default_factory=list)


DAYS_PER_WEEK = 7


def _fmt_num(val: float, dec: int = 0) -> str:
    return f"{val:,.{dec}f}".replace(",", " ").replace(".", ",")


def _fmt_hours_min(hours: float) -> str:
    return duration_fr(hours * SECONDS_PER_HOUR)


def _fmt_mmss(pace_min: float) -> str:
    return duration_fr(pace_min * SECONDS_PER_MINUTE, precise=True)


def _workout_category(activity_type: str) -> str:
    if activity_type in _STRENGTH_TYPES:
        return "muscu"
    if activity_type in _CARDIO_TYPES:
        return "cardio"
    return "autre"


def _days_ago(today: datetime.date, n: int) -> str:
    return (today - datetime.timedelta(days=n)).isoformat()


def _between(batch: list[dict[str, Any]], today: datetime.date, start_ago: int, end_ago: int) -> list[dict[str, Any]]:
    return [x for x in batch if _days_ago(today, start_ago) <= x["date"] < _days_ago(today, end_ago)]


def _mean_field(key: str, batch: list[dict[str, Any]]) -> float | None:
    vals = [j[key] for j in batch if j.get(key)]
    return sum(vals) / len(vals) if vals else None


def _is_partial_shortcut(day_entry: dict[str, Any]) -> bool:
    return day_entry.get("appareil_pas") == "raccourci" and day_entry.get("releve_a", "23:59") < "22:00"
