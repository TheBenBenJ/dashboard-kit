"""Typed domain models for the Pacing / ME-CFS tab (`build/pacing/__init__.py`)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.models import serialize


@dataclass(slots=True)
class PacingBarVisual:
    """14-day mini-bar visual embedded in a Pacing KPI (`visuel.type = "barres"`); `tones` colours bars by light."""

    values: list[int | float | None]
    title: str
    titles: list[str]
    tones: list[str | None] | None = None
    dates: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        payload: dict[str, Any] = {"type": "barres", "vals": self.values, "titre": self.title, "titres": self.titles}
        if self.tones is not None:
            payload["tons"] = self.tones
        if self.dates is not None:
            payload["dates"] = self.dates
        return payload


@dataclass(slots=True)
class PacingWindowVisual:
    """Post-effort window bar embedded in a Pacing KPI (`visuel.type = "fenetre"`): its first day and its last wake."""

    start_iso: str
    end_iso: str
    cause: str = ""

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"type": "fenetre", "debut": self.start_iso, "fin": self.end_iso, "cause": self.cause}


@dataclass(slots=True)
class PacingForecastDay:
    """One day in the 3-day PEM risk outlook (`jours3`)."""

    date_iso: str
    label: str
    risk: bool

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"date": self.date_iso, "libelle": self.label, "risque": self.risk}


@dataclass(slots=True)
class PacingWindowSummary:
    """Active post-exertional malaise window summary."""

    text: str
    cause: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"texte": self.text, "cause": self.cause}


@dataclass(slots=True)
class PacingDayBlock:
    """Daily energy traffic-light card (`type: "pacing_jour"`)."""

    title: str
    light: str
    reason: str
    advice: str
    markers: list[dict[str, Any]]
    trends: dict[str, Any]
    window: PacingWindowSummary | None
    days3: list[PacingForecastDay]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "pacing_jour",
            "titre": self.title,
            "feu": self.light,
            "pourquoi": self.reason,
            "conseil": self.advice,
            "marqueurs": self.markers,
            "tendances": self.trends,
            "fenetre": self.window.to_dict() if self.window else None,
            "jours3": serialize(self.days3),
        }


@dataclass(slots=True)
class PacingHeartActivity:
    """Watch-recorded activity overlay under the 2-minute HR curve."""

    name: str
    start_time: str
    minutes: int | float | None
    km: float | None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"nom": self.name, "debut": self.start_time, "min": self.minutes, "km": self.km}


@dataclass(slots=True)
class PacingHeartDayBlock:
    """2-minute heart-rate curve vs ceiling (`type: "pacing_journee"`)."""

    title: str
    points: list[Any]
    ceiling: int
    minutes: int | None
    yesterday: int | None
    threshold: int
    zones: list[Any]
    sleep: dict[str, Any]
    activities: list[PacingHeartActivity]
    seven_day_minutes: list[int | None]
    seven_day_max_hr: list[int | None]
    note: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "pacing_journee",
            "titre": self.title,
            "points": self.points,
            "plafond": self.ceiling,
            "minutes": self.minutes,
            "hier": self.yesterday,
            "seuil": self.threshold,
            "zones": self.zones,
            "sommeil": self.sleep,
            "activites": serialize(self.activities),
            "sept": {"min": self.seven_day_minutes, "max": self.seven_day_max_hr},
            "note": self.note,
        }


@dataclass(slots=True)
class PacingJournalPayload:
    """Symptom journal editor payload embedded in `PacingTimelineBlock`."""

    title: str
    date_iso: str
    days: list[str]
    fields: list[list[str]]
    values: dict[str, Any]
    note: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "titre": self.title,
            "date": self.date_iso,
            "jours": self.days,
            "champs": self.fields,
            "valeurs": self.values,
            "note": self.note,
        }


@dataclass(slots=True)
class PacingTimelineBlock:
    """4-week load & PEM window timeline (`type: "pacing_frise"`)."""

    title: str
    load_title: str
    journal: PacingJournalPayload
    note: str
    days: list[dict[str, Any]]
    ceiling: int
    threshold: int
    screen_threshold: float
    symptoms: list[list[str]]
    window_days: int

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "pacing_frise",
            "titre": self.title,
            "titre_charge": self.load_title,
            "journal": self.journal.to_dict(),
            "note": self.note,
            "jours": self.days,
            "plafond": self.ceiling,
            "seuil": self.threshold,
            "seuil_ecran": self.screen_threshold,
            "symptomes": self.symptoms,
            "fenetre_jours": self.window_days,
        }


@dataclass(slots=True)
class PacingStepDay:
    """Daily step count entry inside `PacingStageBlock`."""

    date_iso: str
    steps: int

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"date": self.date_iso, "pas": self.steps}


@dataclass(slots=True)
class PacingLoadDay:
    """One day of the stage's 7-day load (`charge7`): minutes above the ceiling, and whether it was heavy."""

    date_iso: str
    minutes: int | float | None
    heavy: bool

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {"date": self.date_iso, "min": self.minutes, "lourd": self.heavy}


@dataclass(slots=True)
class PacingStageBlock:
    """Pacing progression stage card (`type: "pacing_palier"`)."""

    title: str
    stage: str
    name: str
    days_without: int
    target: int
    since: str | None
    last_pem: str | None
    week: list[Any]
    avoid: list[str]
    next_stage: str | None
    loaded: int
    loaded_max: int
    threshold: int
    threshold_min: int
    steps: list[PacingStepDay]
    zones_under_threshold: int
    rules: list[list[str]]
    note: str
    load7: list[PacingLoadDay] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "pacing_palier",
            "titre": self.title,
            "palier": self.stage,
            "nom": self.name,
            "jours_sans": self.days_without,
            "cible": self.target,
            "depuis": self.since,
            "dernier_mpe": self.last_pem,
            "semaine": self.week,
            "a_eviter": self.avoid,
            "suivant": self.next_stage,
            "chargees": self.loaded,
            "chargees_max": self.loaded_max,
            "seuil": self.threshold,
            "seuil_min": self.threshold_min,
            "pas": serialize(self.steps),
            "zones_sous_seuil": self.zones_under_threshold,
            "regles": self.rules,
            "note": self.note,
            "charge7": serialize(self.load7),
        }
