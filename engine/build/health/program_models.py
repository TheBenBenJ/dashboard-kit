"""Typed wire shapes of the workout program of the Forme screen: latest run, today's card, session cards, timeline.

Wire keys stay French because `src/js` reads them; the attributes are English. Each `to_dict()` writes the keys in
the order the former hand-built dicts did (a field left at `OMITTED` is not written), so `brief-data.json` stays
byte for byte the same. The builders keep adding keys to some of these dicts after `to_dict()` (the latest run gets
its map, Garmin training effect and previous similar run), which is why they return dicts and not the dataclasses.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from build.wire_fields import OMITTED, add_set


@dataclass(slots=True)
class LatestRunBlock:
    """The 'Ta dernière sortie' block (`type: "sortie"`): Strava data first, the matching Garmin activity as fallback.

    Wire keys in order: type, titre, sous_titre, lieu, nom, date, heure, distance_km, duree_min, allure_s, fc_moy,
    fc_max, denivele_m, kcal, trace, splits, efforts, lien, records, serie, note.
    """

    subtitle: str
    place: str | None
    name: Any
    date: str
    time: Any
    distance_km: Any
    duration_min: Any
    pace_s: int
    avg_hr: Any
    max_hr: Any
    elevation_m: Any
    kcal: Any
    trace: Any
    splits: list[Any]
    efforts: list[dict[str, Any]]
    url: Any
    records: Any
    series: list[Any]
    note: str
    title: str = "Ta dernière sortie"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "sortie",
            "titre": self.title,
            "sous_titre": self.subtitle,
            "lieu": self.place,
            "nom": self.name,
            "date": self.date,
            "heure": self.time,
            "distance_km": self.distance_km,
            "duree_min": self.duration_min,
            "allure_s": self.pace_s,
            "fc_moy": self.avg_hr,
            "fc_max": self.max_hr,
            "denivele_m": self.elevation_m,
            "kcal": self.kcal,
            "trace": self.trace,
            "splits": self.splits,
            "efforts": self.efforts,
            "lien": self.url,
            "records": self.records,
            "serie": self.series,
            "note": self.note,
        }


@dataclass(slots=True)
class TodayProgramCard:
    """The 'aujourdhui' card of the weekly program: today's session and its state (fait, a_faire, repos).

    Wire keys in order: libelle, cat, etat, texte, then adapte when today's session was adapted to the recovery.
    """

    label: str
    category: str | None
    state: str
    text: str
    adapted: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        out: dict[str, Any] = {"libelle": self.label, "cat": self.category, "etat": self.state, "texte": self.text}
        add_set(out, ("adapte", self.adapted))
        return out


@dataclass(slots=True)
class TimelineSegment:
    """One segment of a running session's timeline, in minutes, with its heart rate band in bpm.

    Wire keys in order: t (segment type), min, label, bpm (`[low, high]`, low None outside the blocks).
    """

    segment_type: str | None
    minutes: float
    label: str
    bpm: list[Any]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"t": self.segment_type, "min": self.minutes, "label": self.label, "bpm": self.bpm}


@dataclass(slots=True)
class SessionTimeline:
    """Minute-by-minute plan of the current step of a running session, with its time above the HR ceiling.

    Wire keys in order: etape, nom, segments, total_min, au_dessus_min, chargee, seuil, seuil_min, bpm_bloc,
    allure_facile_s.
    """

    step: int
    name: str
    segments: list[dict[str, Any]]
    total_min: int
    above_ceiling_min: int
    heavy: bool
    ceiling_bpm: int
    heavy_threshold_min: int
    block_bpm: list[Any] | None
    easy_pace_s: float

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "etape": self.step,
            "nom": self.name,
            "segments": self.segments,
            "total_min": self.total_min,
            "au_dessus_min": self.above_ceiling_min,
            "chargee": self.heavy,
            "seuil": self.ceiling_bpm,
            "seuil_min": self.heavy_threshold_min,
            "bpm_bloc": self.block_bpm,
            "allure_facile_s": self.easy_pace_s,
        }


@dataclass(slots=True)
class SessionSummary:
    """The last time a program session was done, Strava first and the paired Garmin activity for the rest.

    Wire keys in order: date, duree_min, kcal, fc_moy, distance_km, nom, lien, te_libelle, blocs.
    """

    date: str
    duration_min: Any
    kcal: Any
    avg_hr: Any
    distance_km: Any
    name: Any
    url: Any
    training_effect_label: Any
    blocks: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "date": self.date,
            "duree_min": self.duration_min,
            "kcal": self.kcal,
            "fc_moy": self.avg_hr,
            "distance_km": self.distance_km,
            "nom": self.name,
            "lien": self.url,
            "te_libelle": self.training_effect_label,
            "blocs": self.blocks,
        }


@dataclass(slots=True)
class StrengthMeta:
    """Muscles, equipment and usual duration of a strength session card (merged into the card's dict).

    Wire keys in order: muscles (`{principaux, secondaires}`), materiel, duree_type (minutes, or None).
    """

    primary_muscles: list[str]
    secondary_muscles: list[str]
    equipment: list[str]
    typical_duration_min: int | float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "muscles": {"principaux": self.primary_muscles, "secondaires": self.secondary_muscles},
            "materiel": self.equipment,
            "duree_type": self.typical_duration_min,
        }


@dataclass(slots=True)
class PastWeekTotals:
    """Totals of one past week of workouts."""

    monday: str
    strength: int
    cardio: int
    km: float
    minutes: int

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "lundi": self.monday,
            "muscu": self.strength,
            "cardio": self.cardio,
            "km": self.km,
            "minutes": self.minutes,
        }
