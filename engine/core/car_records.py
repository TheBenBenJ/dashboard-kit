"""The car's papers written or imported in the program around this one, in the words of the logbook.

What the records say is added to `voiture.json`, never written in it: they are changed where they were written, which
`fiche` tells the page. Pure functions.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from core.given_records import GivenRecord, latest_first

DONE_EARLY_DAYS = 180  # a due date is behind once the same thing was done this long before it
VEHICLE_KEYS = {"plate": "immatriculation", "bought": "achat", "bought_km": "km_achat", "seller": "vendeur", "km": "km"}
MONTHLY = 1


@dataclass(frozen=True, slots=True)
class RecordedDue:
    """Something to plan; `at_km` is the mileage to reach. Wire keys: id, titre, date, a_km, note, fiche."""

    id: str
    title: str
    day: str = ""
    at_km: float = 0
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize as a due date of the logbook."""
        wire = {"id": self.id, "titre": self.title, "date": self.day or None, "fiche": True}
        return {**wire, **({"a_km": self.at_km} if self.at_km else {}), **({"note": self.note} if self.note else {})}


@dataclass(frozen=True, slots=True)
class RecordedService:
    """Something done to the car. Wire keys: uid, objet, date, garage, km, montant, note, fiche."""

    id: str
    subject: str
    day: str
    garage: str = ""
    km: float = 0
    price: float = 0
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize as a service of the logbook."""
        wire = {"uid": self.id, "objet": self.subject, "date": self.day, "garage": self.garage, "fiche": True}
        told = {"km": self.km, "montant": self.price, "note": self.note}
        return {**wire, **{key: value for key, value in told.items() if value}}


@dataclass(frozen=True, slots=True)
class RecordedCost:
    """What the car costs, brought back to a month."""

    label: str
    monthly: float
    company: str


def car_name(records: list[GivenRecord]) -> str:
    """The name of the car the last paper speaks of, "" without one."""
    cars = latest_first([item for item in records if item.kind == "car"], "km_day")
    return cars[0].text("name") if cars else ""


def _vehicle(records: list[GivenRecord]) -> dict[str, Any]:
    cars = latest_first([item for item in records if item.kind == "car"], "km_day")
    told = cars[0].values if cars else {}
    return {key: told[name] for name, key in VEHICLE_KEYS.items() if told.get(name)}


def _is_done(due: RecordedDue, services: list[dict[str, Any]]) -> bool:
    """Whether the logbook holds the same thing, done for that date."""
    if not due.day:
        return False
    since = f"{datetime.date.fromisoformat(due.day) - datetime.timedelta(days=DONE_EARLY_DAYS)}"
    title = due.title.casefold()
    return any(title in str(item.get("objet")).casefold() and str(item.get("date")) >= since for item in services)


def with_car_records(logbook: dict[str, Any], records: list[GivenRecord]) -> dict[str, Any]:
    """The logbook with what the records add; a due date of the same name takes the place of the older one."""
    if not records:
        return logbook
    done = [
        RecordedService(
            item.id,
            item.text("name"),
            item.text("day"),
            item.text("garage"),
            item.number("km"),
            item.number("price"),
            item.text("note"),
        ).to_dict()
        for item in records
        if item.kind == "service"
    ]
    services = sorted([*(logbook.get("entretiens") or []), *done], key=lambda item: str(item.get("date") or ""))
    planned = [
        RecordedDue(item.id, item.text("name"), item.text("day"), item.number("km"), item.text("note"))
        for item in records
        if item.kind == "due"
    ]
    dues = [due.to_dict() for due in planned if not _is_done(due, services)]
    named = {due.title.casefold() for due in planned}
    kept = [due for due in logbook.get("echeances") or [] if str(due.get("titre")).casefold() not in named]
    vehicle = {**(logbook.get("vehicule") or {}), **_vehicle(records)}
    return {**logbook, "vehicule": vehicle, "entretiens": services, "echeances": [*kept, *dues]}


def recorded_costs(records: list[GivenRecord], today: datetime.date) -> list[RecordedCost]:
    """What the car costs each month by its papers; a cost whose end is behind is left out."""
    costs = [item for item in records if item.kind == "cost"]
    going_on = [item for item in costs if not item.text("until") or item.text("until") >= f"{today}"]
    return [
        RecordedCost(
            item.text("name"),
            round(item.number("amount") / (item.number("every") or MONTHLY), 2),
            item.text("company"),
        )
        for item in going_on
    ]
