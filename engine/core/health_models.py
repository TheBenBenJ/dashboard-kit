"""Typed domain dataclasses for Health & Fitness chart and calendar blocks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.models import serialize


@dataclass(slots=True)
class PaceProgressionBlock:
    """12-week running pace scatter/trend chart (`type: "allure"`)."""

    title: str
    subtitle: str
    weeks: list[str]
    points: list[list[Any]]
    note: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "allure",
            "titre": self.title,
            "sous_titre": self.subtitle,
            "semaines": self.weeks,
            "points": self.points,
            "note": self.note,
        }


@dataclass(slots=True)
class CalendarDaySession:
    """Single session dot/badge displayed on a calendar day."""

    category: str
    label: str
    source: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"cat": self.category, "libelle": self.label}
        if self.source is not None:
            payload["src"] = self.source
        return payload


@dataclass(slots=True)
class CalendarActivityItem:
    """Recent Strava workout entry listed beside the sessions calendar."""

    title: str
    tag: str
    category: str
    source: str
    date_label: str
    iso_date: str
    time_str: str
    url: str
    trace: Any
    bullets: list[str]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "titre": self.title,
            "etiquette": self.tag,
            "cat": self.category,
            "source": self.source,
            "date": self.date_label,
            "iso": self.iso_date,
            "heure": self.time_str,
            "lien": self.url,
            "trace": self.trace,
            "puces": self.bullets,
        }


@dataclass(slots=True)
class SessionsCalendarBlock:
    """Monthly workouts calendar + recent Strava activities (`type: "calendrier"`)."""

    title: str
    month_iso: str
    min_month_iso: str
    today_iso: str
    days: dict[str, list[CalendarDaySession]]
    activities: list[CalendarActivityItem]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "calendrier",
            "titre": self.title,
            "mois": self.month_iso,
            "mois_min": self.min_month_iso,
            "aujourdhui": self.today_iso,
            "jours": {day: serialize(items) for day, items in self.days.items()},
            "activites": serialize(self.activities),
        }


@dataclass(slots=True)
class HeartRateMarker:
    """Workout interval overlay on the intraday heart-rate curve."""

    start: str
    end: str
    label: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"debut": self.start, "fin": self.end, "libelle": self.label}


@dataclass(slots=True)
class DailyHeartRateBlock:
    """Intraday heart-rate curve block (`type: "journee"`)."""

    title: str
    unit: str
    points: list[list[Any]]
    markers: list[HeartRateMarker]
    gap_minutes: int
    subtitle: str
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "journee",
            "titre": self.title,
            "unite": self.unit,
            "points": self.points,
            "reperes": serialize(self.markers),
            "trou_min": self.gap_minutes,
            "sous_titre": self.subtitle,
            "note": self.note,
        }


@dataclass(slots=True)
class DayActivity:
    """One activity done on a day of the weekly programme, with its figures for the day recap."""

    name: str
    kind: str
    minutes: float | None
    distance_km: float | None
    pace_s: int | None
    average_hr: int | None
    max_hr: int | None
    elevation_m: int | None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "nom": self.name,
            "type": self.kind,
            "duree_min": self.minutes,
            "distance_km": self.distance_km,
            "allure_s": self.pace_s,
            "fc_moy": self.average_hr,
            "fc_max": self.max_hr,
            "denivele_m": self.elevation_m,
        }
