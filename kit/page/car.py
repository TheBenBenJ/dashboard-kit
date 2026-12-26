"""« Voiture »: what is due, what the car costs each month and what was done to it, from the papers of the person.

A service that reads the car puts its levels and its place on top; without one, the last mileage written is said.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from kit.page.blocks import Point, Reading, Tile, Wire, documents_block
from kit.page.french import capital, euros, number, short_day

SCREEN = "voiture"
INSPECTION = "Contrôle technique"
FIRST_INSPECTION_YEARS, INSPECTION_YEARS = 4, 2  # for a private car, in France
DONE_EARLY_DAYS = 180  # what is done this long before its date is no longer due
REMINDER_DAYS, REMINDER_KM = 30, 1000
LEAP_DAY = (2, 29)
Data = dict[str, Any]


def _day(text: object) -> date | None:
    return date.fromisoformat(str(text)) if text else None


def _years_after(day: date, years: int) -> date:
    """The same day some years later; the 28th when there is no 29 February."""
    if (day.month, day.day) == LEAP_DAY:
        day -= timedelta(1)
    return day.replace(year=day.year + years)


def _same_words(one: str, other: str) -> bool:
    """Whether two names of a car share a word: « Zoé » and « Renault Zoé »."""
    return bool(set(one.casefold().split()) & set(other.casefold().split()))


@dataclass(frozen=True, slots=True)
class Car:
    """One car: its record, the last reading of a service, or both."""

    record: Data | None = None
    reading: Data = field(default_factory=dict)

    @property
    def values(self) -> Data:
        """What its record says."""
        return self.record["values"] if self.record else {}

    @property
    def name(self) -> str:
        """How the person calls it, else its service."""
        return str(self.values.get("name") or self.reading.get("name") or "Voiture")

    @property
    def mileage(self) -> int | None:
        """The figure of its service; without one, the last one written."""
        read = self.reading.get("mileage")
        return read if read is not None else self.values.get("km")

    def _state(self) -> Wire:
        """The reading, in the words of the page."""
        read = self.reading
        minutes, is_locked = read.get("charge_minutes"), read.get("locked")
        return {
            "km": self.mileage,
            "batterie": read.get("battery"),
            "autonomie_elec": read.get("electric_range"),
            "carburant": read.get("fuel"),
            "autonomie_carburant": read.get("fuel_range"),
            "branchee": read.get("plugged"),
            "charge": "InProgress" if read.get("charging") else None,
            "charge_reste": f"PT{minutes}M" if minutes else None,
            "clim": "Enabled" if read.get("climate") else None,
            "portes": None if is_locked is None else ["Locked" if is_locked else "Unlocked"],
            "lat": read.get("lat"),
            "lon": read.get("lon"),
            "releve": read.get("read_at") or self.values.get("km_day"),
        }

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        return {
            "id": self.record["id"] if self.record else "",
            "nom": self.name,
            "connexion": "service" if self.reading else "a_la_main",
            "etat": self._state(),
            "carnet": {"vehicule": {"immatriculation": self.values.get("plate", "")}},
        }


@dataclass(frozen=True, slots=True)
class Due:
    """Something to plan, on a day, at a mileage, or at the first of both; `id` is the record it comes from."""

    id: str
    title: str
    day: date | None = None
    km: int | None = None
    left: int | None = None  # the kilometres before it, when the mileage is known
    company: str = ""

    @property
    def distance(self) -> str:
        """« dans 3 200 km », or the figure to wait for when nobody knows where the car is at."""
        if self.km is None:
            return ""
        if self.left is None:
            return f"à {number(self.km)} km"
        return f"dans {number(self.left)} km" if self.left >= 0 else f"dépassé de {number(-self.left)} km"

    def when(self) -> str:
        """The first of the two, in words."""
        said = f"avant le {short_day(self.day)} {self.day.year}" if self.day else ""
        return ", ou ".join(filter(None, (said, self.distance)))

    def reminder(self, today: date) -> str:
        """The same, or since when it is late."""
        is_late = self.day is not None and self.day < today
        return f"depuis le {short_day(self.day)} {self.day.year}" if is_late and self.day else self.when()

    def is_near(self, today: date) -> bool:
        """Whether the home page reminds of it."""
        is_soon = self.day is not None and (self.day - today).days <= REMINDER_DAYS
        return is_soon or (self.left is not None and self.left <= REMINDER_KM)

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        return {
            "id": self.id,
            "titre": self.title,
            "date": f"{self.day}" if self.day else None,
            "km": self.left,
            "distance": self.distance,
            "organisme": self.company,
        }


def _cars(readings: list[Data], records: list[Data]) -> list[Car]:
    """Each car once: a reading goes to the record that shares its name, or to the only one there is."""
    left, cars = list(readings), []
    for record in records:
        named = (item for item in left if _same_words(item["name"], record["values"]["name"]))
        read = next(named, left[0] if len(records) == len(left) == 1 else None)
        if read is not None:
            left.remove(read)
        cars.append(Car(record, read or {}))
    return [*cars, *(Car(reading=item) for item in left)]


class Garage:
    """The cars of the person and their papers, seen from today."""

    def __init__(self, data: Data, today: date) -> None:
        self.today = today
        self._records: dict[str, list[Data]] = {}
        for record in data["records"]:
            self._records.setdefault(record["kind"], []).append(record)
        self.cars = _cars(data["read"], self.of("car"))
        self.dues = sorted(self._all_dues(), key=lambda due: (due.day or date.max, due.left or 0))

    def of(self, kind: str) -> list[Data]:
        """The records of a kind."""
        return self._records.get(kind, [])

    def _all_dues(self) -> Iterable[Due]:
        written = [self._written_due(record) for record in self.of("due")]
        yield from (due for due in written if not self._is_done(due))
        yield from self._ends()
        if not any(INSPECTION.casefold() in due.title.casefold() for due in written):
            yield from self._inspections()

    def _written_due(self, record: Data) -> Due:
        values = record["values"]
        km, mileage = values.get("km"), self.cars[0].mileage if len(self.cars) == 1 else None
        left = km - mileage if km is not None and mileage is not None else None
        return Due(record["id"], values["name"], _day(values.get("day")), km, left, values.get("company", ""))

    def _is_done(self, due: Due) -> bool:
        """Whether the log says that it was done since: its record can wait to be taken away."""
        if due.day is None:
            return False
        since = due.day - timedelta(DONE_EARLY_DAYS)
        done = (item["values"] for item in self.of("service"))
        name = due.title.casefold()
        return any(name in item["name"].casefold() and date.fromisoformat(item["day"]) >= since for item in done)

    def _ends(self) -> Iterable[Due]:
        """The contracts that end or are renewed."""
        for record in self.of("cost"):
            values, until = record["values"], _day(record["values"].get("until"))
            if until and until >= self.today:
                title = f"{values['name']}, fin du contrat"
                yield Due(record["id"], title, until, company=values.get("company", ""))

    def _inspections(self) -> Iterable[Due]:
        """The next one of the law, from the last one or from the age of the car, when there is one car to speak of."""
        passed = [item for item in self.of("service") if INSPECTION.casefold() in item["values"]["name"].casefold()]
        if passed:
            last = max(passed, key=lambda item: item["values"]["day"])
            yield Due(last["id"], INSPECTION, _years_after(date.fromisoformat(last["values"]["day"]), INSPECTION_YEARS))
            return
        for car in self.cars:
            first = _day(car.values.get("first"))
            day = _years_after(first, FIRST_INSPECTION_YEARS) if first else None
            if car.record and day and day >= self.today:
                title = INSPECTION if len(self.cars) == 1 else f"{INSPECTION}, {car.name}"
                yield Due(car.record["id"], title, day)

    def costs(self) -> list[Wire]:
        """What is paid regularly, brought back to one month; the biggest first."""
        lines = [
            {
                "id": record["id"],
                "libelle": record["values"]["name"],
                "montant": round(record["values"]["amount"] / int(record["values"].get("every", 1)), 2),
                "organisme": record["values"].get("company", ""),
            }
            for record in self.of("cost")
        ]
        return sorted(lines, key=lambda line: line["montant"], reverse=True)

    def _services(self) -> list[Wire]:
        return [
            {
                "id": record["id"],
                "objet": record["values"]["name"],
                "date": record["values"]["day"],
                "garage": record["values"].get("garage", ""),
                "montant": record["values"].get("price"),
            }
            for record in self.of("service")
        ]

    def block(self) -> Wire:
        """The whole screen."""
        return {
            "type": "voiture",
            "voitures": [car.to_dict() for car in self.cars],
            "echeances": [due.to_dict() for due in self.dues],
            "couts": self.costs(),
            "entretiens": self._services(),
        }

    def summary(self) -> Wire:
        """What the home page says of the screen."""
        car, costs = self.cars[0] if self.cars else Car(), self.costs()
        level = next((car.reading[key] for key in ("battery", "fuel") if car.reading.get(key) is not None), None)
        due = self.dues[0] if self.dues else None
        points = [
            Point("Niveau", f"{level} %") if level is not None else None,
            Point("Compteur", f"{number(car.mileage)} km") if car.mileage is not None else None,
            Point("Chaque mois", euros(sum(line["montant"] for line in costs), cents=False)) if costs else None,
        ]
        title = f"{due.title}, {due.when()}" if due and due.when() else "Rien à prévoir"
        return Reading(title, [point for point in points if point], eyebrow="Ta voiture", hidden=True).to_dict()

    def tiles(self) -> list[Tile]:
        """What is due soon, for the home page."""
        near = [due for due in self.dues if due.is_near(self.today)]
        return [Tile(due.title, capital(due.reminder(self.today)), "Voiture", SCREEN) for due in near]


def car_blocks(data: Data, now: datetime) -> list[Wire]:
    """The screen: nothing until a service or a first record is there."""
    if not data["read"] and not data["records"]:
        return []
    garage = Garage(data, now.date())
    return [garage.summary(), garage.block(), documents_block("car")]


def car_tiles(data: Data | None, now: datetime) -> list[Tile]:
    """What the home page reminds of."""
    return Garage(data, now.date()).tiles() if data else []
