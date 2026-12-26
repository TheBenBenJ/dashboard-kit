"""The medicines of the list kept around this program, as the content of `traitements.json`.

Run inside dashboard-kit, the person writes their medicines in a list of the kit instead of that file. One translation
here, and the same screen, reminders and forecasts serve both. It counts boxes and days, it never advises anything.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, fields
from typing import Any

TREATMENT = "treatment"  # the kind of data, for `core/given.py`
CHANGE_PATH = "/treatment"  # where a change of the list is asked, for `core/around.py`
EVERY = {1: "par jour", 7: "par semaine", 30: "par mois"}
SEVERAL = 2  # French counts « 1,5 comprimé » in the singular
NAMELESS_PRESCRIPTION = "Ordonnance"
NAMELESS_PHARMACY = "la pharmacie"
FORM_KEYS = ("name", "usage", "unit", "amount", "period", "box", "prescriber", "until", "stops")


def count_units(count: float, unit: str) -> str:
    """« 1 comprimé », « 2,5 gélules »."""
    plural = "s" if count >= SEVERAL and not unit.endswith("s") else ""
    return f"{count:g} {unit}{plural}".replace(".", ",", 1)


@dataclass(frozen=True, slots=True)
class ListedMedicine:
    """One line of the list: `amount` units every `period` days (None: as needed), `left` of them on `left_day`."""

    id: str
    name: str
    usage: str = ""
    unit: str = "comprimé"
    amount: float | None = None
    period: int = 1
    left: float | None = None
    left_day: str = ""
    box: int | None = None
    prescriber: str = ""
    until: str = ""  # last day of the prescription
    stops: str = ""  # last day of the treatment, when it has one
    who: str = ""

    @classmethod
    def from_given(cls, told: dict[str, Any]) -> ListedMedicine:
        """Read one line, whatever the program around adds to it later."""
        return cls(**{item.name: told[item.name] for item in fields(cls) if item.name in told})

    @property
    def label(self) -> str:
        """The name, with whom it is for when it is somebody else."""
        return f"{self.name} ({self.who})" if self.who else self.name

    @property
    def prescription(self) -> str | None:
        """What tells one prescription from another; None without an end, since nothing is then to renew."""
        return f"{self.until} {self.prescriber}".strip() if self.until else None

    def _posology(self) -> str:
        rhythm = f"{count_units(self.amount, self.unit)} {EVERY.get(self.period, '')}" if self.amount else "au besoin"
        return " · ".join(filter(None, (rhythm.strip(), self.usage)))

    def to_store(self) -> dict[str, Any]:
        """The entry of `traitements`, with the values of its form (`saisie`)."""
        counted = {} if self.left is None else {"stock": {"reste": self.left, "le": self.left_day}}
        return {
            "id": self.id,
            "nom": self.label,
            "court": self.label,
            "posologie": self._posology(),
            "par_jour": self.amount / self.period if self.amount else None,
            "periode_j": self.period,
            "au_besoin": not self.amount,
            "unite": self.unit,
            "boite": self.box,
            "ordonnance": self.prescription,
            "fin_traitement": self.stops or None,
            "saisie": {key: getattr(self, key) for key in FORM_KEYS},
            **counted,
        }


def _prescriptions(medicines: list[ListedMedicine], today: datetime.date) -> list[dict[str, Any]]:
    """One entry per end and prescriber, the nearest first; a finished treatment has nothing left to renew."""
    going_on = [item for item in medicines if item.prescription and not (item.stops and item.stops < f"{today}")]
    found = {item.prescription: item for item in going_on}
    return [
        {"id": ident, "prescripteur": item.prescriber or NAMELESS_PRESCRIPTION, "fin": item.until}
        for ident, item in sorted(found.items())
    ]


def treatments_store(told: dict[str, Any], today: datetime.date) -> dict[str, Any]:
    """What `traitements.json` would hold for this list."""
    medicines = [ListedMedicine.from_given(item) for item in told.get("medicines", [])]
    pharmacy = {"nom": told.get("pharmacy") or NAMELESS_PHARMACY, "tel": told["phone"]} if told.get("phone") else None
    return {
        "alertes": {"pharmacie_j": told["refill_days"], "medecin_j": told["renewal_days"]},
        "traitements": [item.to_store() for item in medicines],
        "ordonnances": _prescriptions(medicines, today),
        "pharmacie": pharmacy,
        "listes": [{"id": item["id"], "nom": item["name"]} for item in told.get("lists", [])],
    }


def list_change(body: dict[str, Any]) -> dict[str, Any]:
    """What the page asks of a medicine, in the words of the list: a count, a new box, or the form itself."""
    if isinstance(body.get("liste"), dict):
        return dict(body["liste"])
    if body.get("boite_neuve") is True:
        return {"action": "box", "id": body.get("id")}
    return {"action": "count", "id": body.get("id"), "left": body.get("reste")}
