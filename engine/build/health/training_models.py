"""Typed wire shapes of the running, strength and energy builders of the Forme and Santé screens."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from build.wire_fields import OMITTED, add_set


@dataclass(slots=True)
class FitnessIndexWeek:
    """One week of the running fitness index: its best run brought back to 10 km and every run of the week."""

    monday: str
    index: int
    time_s: int
    day: str
    cut_short: bool
    runs: list[list[Any]]
    pace_s: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the pace at the reference heart rate when unknown."""
        out: dict[str, Any] = {
            "lundi": self.monday,
            "indice": self.index,
            "chrono_s": self.time_s,
            "jour": self.day,
            "coupee": self.cut_short,
            "sorties": self.runs,
        }
        add_set(out, ("allure_s", self.pace_s))
        return out


@dataclass(slots=True)
class RunningIndexBlock:
    """The 'Indice de forme' block (`type: "indice"`): weekly 10 km estimate, 100 = the prime month."""

    reference_bpm: Any
    prime_monday: str
    prime_month: str
    prime_s: int
    latest_monday: str
    pace_s: int | None
    current_month: str
    this_week: str
    years: list[int]
    weeks: list[dict[str, Any]]
    extras: dict[str, dict[str, Any]]
    note: str
    title: str = "Indice de forme"
    subtitle: str = "Temps estimé sur 10 km, par semaine, 100 = ton prime"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "indice",
            "titre": self.title,
            "sous_titre": self.subtitle,
            "ref": self.reference_bpm,
            "prime": self.prime_monday,
            "prime_mois": self.prime_month,
            "prime_s": self.prime_s,
            "dernier": self.latest_monday,
            "allure_s": self.pace_s,
            "courant": self.current_month,
            "cette_semaine": self.this_week,
            "annees": self.years,
            "semaines": self.weeks,
            "annexes": self.extras,
            "note": self.note,
        }


@dataclass(slots=True)
class RunningRecord:
    """One personal record of the records block (a timed distance, or the longest run)."""

    record_type: str
    value: str
    date: str
    source: str
    note: str = ""
    seconds: Any = OMITTED
    pace: Any = OMITTED
    prediction_s: Any = OMITTED
    goal_s: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the keys that do not apply to this record."""
        out: dict[str, Any] = {"type": self.record_type, "valeur": self.value}
        add_set(out, ("secondes", self.seconds))
        out.update({"date": self.date, "source": self.source})
        add_set(out, ("allure", self.pace), ("pred_s", self.prediction_s), ("objectif_s", self.goal_s))
        out["note"] = self.note
        return out


@dataclass(slots=True)
class RunningRecordsBlock:
    """The 'Tes records' block (`type: "records"`)."""

    items: list[dict[str, Any]]
    note: str
    title: str = "Tes records"
    subtitle: str = "Meilleurs temps relevés par la montre, améliorés par Strava quand il voit mieux"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "records",
            "titre": self.title,
            "sous_titre": self.subtitle,
            "items": self.items,
            "note": self.note,
        }


@dataclass(slots=True)
class StrengthWeek:
    """One week of the strength block."""

    monday: str
    kcal: int | None
    count: int
    minutes: int
    tonnage: int | None
    detail: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "lundi": self.monday,
            "kcal": self.kcal,
            "n": self.count,
            "min": self.minutes,
            "tonnage": self.tonnage,
            "detail": self.detail,
        }


@dataclass(slots=True)
class LoggedExercise:
    """An exercise read from the watch or from a Strava description, before display."""

    name: str
    reps: list[int]
    kg: Any
    tonnage: Any
    sets: Any = OMITTED
    assisted: Any = OMITTED
    unknown: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        out: dict[str, Any] = {}
        out["nom"] = self.name
        out["reps"] = self.reps
        add_set(out, ("series", self.sets))
        out["kg"] = self.kg
        add_set(out, ("aide", self.assisted))
        out["tonnage"] = self.tonnage
        add_set(out, ("inconnu", self.unknown))
        return out


@dataclass(slots=True)
class StrengthExercise:
    """One exercise of a recent strength session."""

    name: str
    sets: int
    reps: list[int]
    kg: Any
    assisted: Any
    unknown: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "nom": self.name,
            "series": self.sets,
            "reps": self.reps,
            "kg": self.kg,
            "aide": self.assisted,
            "inconnu": self.unknown,
        }


@dataclass(slots=True)
class StrengthSession:
    """One recent strength session, newest first in the block."""

    date: str
    day_label: str
    name: str
    minutes: int
    kcal: int | None
    average_hr: Any
    sets: int
    reps: int
    tonnage: Any
    exercises: list[StrengthExercise]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "date": self.date,
            "jour": self.day_label,
            "nom": self.name,
            "duree_min": self.minutes,
            "kcal": self.kcal,
            "fc_moy": self.average_hr,
            "series": self.sets,
            "reps": self.reps,
            "tonnage": self.tonnage,
            "exos": [exercise.to_dict() for exercise in self.exercises],
        }


@dataclass(slots=True)
class RecordedStrengthSession:
    """A merged Strava/Garmin strength session, before display."""

    session_id: Any
    date: str
    start: str
    name: str
    minutes: Any
    kcal: Any
    average_hr: Any
    exercises: list[dict[str, Any]]
    from_garmin: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "id": self.session_id,
            "date": self.date,
            "heure": self.start,
            "nom": self.name,
            "duree_min": self.minutes,
            "kcal": self.kcal,
            "fc_moy": self.average_hr,
            "exos": self.exercises,
            "garmin": self.from_garmin,
            "series": self.series,
            "reps": self.reps,
            "tonnage": self.tonnage,
        }

    @property
    def series(self) -> int:
        """Total number of sets across all exercises."""
        return sum(exercise.get("series") or len(exercise["reps"]) for exercise in self.exercises)

    @property
    def reps(self) -> int:
        """Total number of reps across all exercises."""
        return sum(sum(exercise["reps"]) for exercise in self.exercises)

    @property
    def tonnage(self) -> int | None:
        """Total tonnage in kg, rounded, or None when empty."""
        return round(sum(exercise["tonnage"] for exercise in self.exercises)) or None


@dataclass(slots=True)
class StrengthBlock:
    """The 'Ta musculation' block (`type: "muscu"`): weekly calories and the latest sessions."""

    weeks: list[dict[str, Any]]
    pages: list[str]
    current_monday: str
    count_4_weeks: int
    kcal_4_weeks: int
    kcal_median: int | None
    count_total: int
    since: str
    latest: list[StrengthSession]
    note: str
    title: str = "Ta musculation"
    subtitle: str = "Calories brûlées par semaine, et tes dernières séances jour par jour"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "muscu",
            "titre": self.title,
            "sous_titre": self.subtitle,
            "semaines": self.weeks,
            "pages": self.pages,
            "courant": self.current_monday,
            "n_4s": self.count_4_weeks,
            "kcal_4s": self.kcal_4_weeks,
            "kcal_moy": self.kcal_median,
            "n_total": self.count_total,
            "depuis": self.since,
            "dernieres": [session.to_dict() for session in self.latest],
            "note": self.note,
        }


@dataclass(slots=True)
class EnergyEstimate:
    """Estimated active energy of a day without full watch coverage."""

    kcal: int
    base: str
    detail: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"kcal": self.kcal, "base": self.base, "detail": self.detail}


@dataclass(slots=True)
class MonthlyEnergyBlock:
    """The 'Dépense d'activité moyenne par mois' chart (`type: "barres_mois"`)."""

    series: list[dict[str, Any]]
    months: list[dict[str, Any]]
    current_month: str
    years: list[int]
    note: str
    title: str = "Dépense d'activité moyenne par mois"
    subtitle: str = "Par jour, mois par mois"
    unit: str = "kcal"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "barres_mois",
            "titre": self.title,
            "sous_titre": self.subtitle,
            "unite": self.unit,
            "series": self.series,
            "mois": self.months,
            "courant": self.current_month,
            "annees": self.years,
            "note": self.note,
        }


@dataclass(slots=True)
class RecentRun:
    """A recent Strava run not yet in courses-historique.json."""

    run_id: Any
    date: str
    meters: float
    seconds: float
    total_seconds: float
    elevation_m: float
    average_hr: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "id": self.run_id,
            "date": self.date,
            "m": self.meters,
            "s": self.seconds,
            "s_tot": self.total_seconds,
            "deniv": self.elevation_m,
            "fc": self.average_hr,
        }
