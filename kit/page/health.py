"""« Santé »: the nights, the days and the sessions. It shows what was measured; it sets no goal and gives no advice."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from kit.page.blocks import Figure, Point, Reading, Wire
from kit.page.french import NARROW_SPACE, SPACE, short_day
from kit.sport import name_of
from kit.wording import counted

CHART_DAYS, WEEK_DAYS, NIGHTS, TREND_DAYS = 14, 7, 30, 60
MIN_TREND_POINTS = 4  # fewer make no line
MIN_SESSION_KM = 0.1
Data = dict[str, Any]


def number(value: float, decimals: int = 0) -> str:
    """« 8 412 », « 71,4 »."""
    return f"{value:,.{decimals}f}".replace(",", NARROW_SPACE).replace(".", ",")


def duration(minutes: float) -> str:
    """« 7 h 05 », « 45 min »."""
    hours, rest = divmod(round(minutes), 60)
    return f"{hours}{SPACE}h{SPACE}{rest:02d}" if hours else f"{rest}{SPACE}min"


@dataclass(frozen=True, slots=True)
class Bars:
    """One measure drawn day by day; `scale` divides what the services give (minutes, for hours)."""

    title: str
    key: str
    name: str
    colour: str
    unit: str
    scale: float = 1


DAILY = (
    Bars("Durée de sommeil", "sleep_minutes", "Sommeil", "kit-nuit", "h", scale=60),
    Bars("Pas par jour", "steps", "Pas", "kit-pas", "pas"),
    Bars("Calories actives par jour", "active_kcal", "Actives", "kit-energie", "kcal"),
)


class Measures:
    """The days of a person, seen from today."""

    def __init__(self, days: list[Data], today: date) -> None:
        self._days = {day["day"]: day for day in days}
        self.today = today

    def last(self, count: int, key: str) -> list[tuple[date, float | None]]:
        """The measure of each of the last days, the oldest first."""
        days = [self.today - timedelta(days=back) for back in range(count - 1, -1, -1)]
        return [(day, self._days.get(day.isoformat(), {}).get(key)) for day in days]

    def known(self, count: int, key: str) -> list[tuple[date, float]]:
        """The same, without the days nothing measured."""
        return [(day, value) for day, value in self.last(count, key) if value is not None]

    def mean(self, count: int, key: str, *, with_today: bool = False) -> float | None:
        """The average of the last days; the day under way would lower a count of steps."""
        values = [value for day, value in self.known(count + 1, key) if with_today or day < self.today]
        return sum(values) / len(values) if values else None


def _bars(measures: Measures, bars: Bars) -> list[Wire]:
    found = measures.last(CHART_DAYS, bars.key)
    missing = [index for index, (_, value) in enumerate(found) if value is None]
    if len(missing) == len(found):
        return []
    without = f", {len(missing)} sans relevé" if missing else ""
    values = [round((value or 0) / bars.scale, 1 if bars.scale > 1 else None) for _, value in found]
    return [
        {
            "type": "barres",
            "titre": bars.title,
            "sous_titre": f"{CHART_DAYS} derniers jours{without}",
            "unite": bars.unit,
            "categories": [f"{day.day:02d}" for day, _ in found],
            "manquants": missing,
            "series": [{"nom": bars.name, "couleur": bars.colour, "valeurs": values}],
        }
    ]


def _line(measures: Measures, title: str, key: str, name: str, colour: str, days: int) -> list[Wire]:
    points = [[day.isoformat(), value] for day, value in measures.known(days, key)]
    if len(points) < MIN_TREND_POINTS:
        return []
    series = [{"nom": name, "couleur": colour, "points": points}]
    subtitle = f"{len(points)} relevés sur {days} jours, en {name}"
    return [{"type": "lignes", "titre": title, "sous_titre": subtitle, "series": series, "axe_jours": True}]


def _average(measures: Measures, days: int, key: str, label: str, say: Callable[[float], str]) -> list[Figure]:
    value = measures.mean(days, key, with_today=key != "steps")
    return [] if value is None else [Figure(label, say(value), note=f"moyenne sur {days} jours")]


def _figures(measures: Measures) -> list[Figure]:
    weights = measures.known(TREND_DAYS, "weight_kg")
    weighed = [Figure("Poids", f"{number(kilos, 1)}{SPACE}kg", f"le {short_day(day)}") for day, kilos in weights[-1:]]
    return [
        *_average(measures, NIGHTS, "sleep_minutes", "Sommeil moyen", duration),
        *_average(measures, WEEK_DAYS, "steps", "Pas par jour", number),
        *_average(measures, WEEK_DAYS, "resting_bpm", "Cœur au repos", lambda value: f"{number(value)}{SPACE}bpm"),
        *_average(measures, WEEK_DAYS, "hrv_ms", "Variabilité cardiaque", lambda value: f"{number(value)}{SPACE}ms"),
        *weighed,
    ]


def _session(session: Data) -> Wire:
    begun = datetime.fromisoformat(session["start"])
    facts = [
        duration(session["minutes"]),
        f"{number(session['km'], 1)}{SPACE}km" if (session["km"] or 0) >= MIN_SESSION_KM else "",
        f"{session['bpm']}{SPACE}bpm" if session["bpm"] else "",
    ]
    return {
        "titre": session["name"] or name_of(session["kind"]),
        "sous": " · ".join(filter(None, facts)),
        "quand": short_day(begun.date()),
    }


def _sessions(health: Data) -> list[Wire]:
    lines = [_session(session) for session in health["workouts"]]
    return [{"type": "seances", "titre": "Séances", "items": lines}] if lines else []


def health_blocks(health: Data, now: datetime) -> list[Wire]:
    """The cards that have something to show; `web/seams/health.js` lays them out by their titles."""
    measures = Measures(health["days"], now.date())
    figures = [figure.to_dict() for figure in _figures(measures)]
    return [
        *([{"type": "kpis", "items": figures}] if figures else []),
        *(block for bars in DAILY for block in _bars(measures, bars)),
        *_line(measures, "Cœur au repos", "resting_bpm", "battements par minute", "kit-coeur", TREND_DAYS),
        *_line(measures, "Variabilité cardiaque, 30 nuits", "hrv_ms", "millisecondes", "kit-variabilite", NIGHTS),
        *_sessions(health),
    ]


def health_summary(health: Data, now: datetime) -> Wire:
    """What the home page says: the last night, then the last session."""
    measures = Measures(health["days"], now.date())
    points = [Point(figure.label, figure.value) for figure in _figures(measures)[:2]]
    for session in health["workouts"][:1]:
        line = _session(session)
        points.append(Point(line["titre"], line["sous"]))
    nights = measures.known(1, "sleep_minutes")
    title = f"Nuit de {duration(nights[0][1])}" if nights else counted(len(health["workouts"]), "séance", "séances")
    if not nights and not health["workouts"]:
        title = "Tes dernières mesures"
    return Reading(title, points, eyebrow="Lecture de la santé", hidden=True).to_dict()
