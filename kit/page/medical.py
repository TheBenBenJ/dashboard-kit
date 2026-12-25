"""« Dossier santé »: what a person shows in a consultation, from the records they wrote or imported.

It arranges what their papers say. It never says whether a result is good or bad, nor what to do about it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from kit.page.blocks import Point, Reading, Tile, Wire, documents_block
from kit.page.french import capital, long_day, short_day
from kit.page.treatment import rhythm_of
from kit.shapes import Medicine
from kit.wording import counted

SCREEN = "dossier"
POINT_CHARS = 42  # on the button of a question; its sheet has the whole of it
REMINDER_DAYS = 3  # before a consultation
BOOSTER_DAYS = 30  # before a vaccine is due
TYPES = {"allergy": "Allergie", "illness": "Maladie", "surgery": "Opération", "other": ""}
FIRST_TYPES = ("allergy", "illness", "surgery", "other")
Data = dict[str, Any]


def _day(text: object) -> date | None:
    return date.fromisoformat(str(text)) if text else None


def _dated(text: object) -> str:
    """« 24 déc. 2026 »: a medical file goes back years."""
    day = _day(text)
    return f"{short_day(day)} {day.year}" if day else ""


def _joined(*parts: object) -> str:
    return ", ".join(str(part) for part in parts if part)


@dataclass(frozen=True, slots=True)
class Line:
    """One record in its section: `value` ends the line, `note` is under the name."""

    id: str
    title: str
    note: str = ""
    value: str = ""

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        return {"id": self.id, "titre": self.title, "note": self.note, "valeur": self.value}

    def in_words(self) -> str:
        """The same line in the whole file, to read or to show."""
        said = " : ".join(filter(None, (self.title, self.value)))
        return f"{said} ({self.note})" if self.note else said


@dataclass(frozen=True, slots=True)
class Section:
    """One part of the file."""

    title: str
    icon: str
    lines: list[Line] = field(default_factory=list)

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        points = [line.in_words() for line in self.lines]
        return {
            "titre": self.title,
            "icone": self.icon,
            "points": points,
            "lignes": [line.to_dict() for line in self.lines],
        }


def _condition(record: Data) -> Line:
    values = record["values"]
    kind = TYPES[values.get("type", "other")]
    is_said = kind.casefold() in values["name"].casefold()  # « Allergie au pollen » needs no « Allergie »
    return Line(record["id"], values["name"], _joined("" if is_said else kind, values.get("since")))


def _vaccine(record: Data) -> Line:
    values = record["values"]
    booster = f"rappel le {_dated(values['next'])}" if values.get("next") else ""
    return Line(record["id"], values["name"], booster, _dated(values.get("day")))


def _visit(record: Data) -> Line:
    values = record["values"]
    note = _joined(values.get("role"), values.get("reason"))
    return Line(record["id"], values["who"], note, _dated(values["day"]))


def _carer(record: Data) -> Line:
    values = record["values"]
    return Line(record["id"], values["name"], _joined(values.get("role"), values.get("place")), values.get("phone", ""))


def _results(records: list[Data]) -> list[Line]:
    """The last value of each measure, with the one before it."""
    by_name: dict[str, list[Data]] = {}
    for record in sorted(records, key=lambda item: item["values"].get("day", ""), reverse=True):
        by_name.setdefault(record["values"]["name"].casefold(), []).append(record)
    lines = []
    for last, *before in by_name.values():
        values = last["values"]
        reference = f"référence {values['range']}" if values.get("range") else ""
        earlier = f"avant {before[0]['values']['value']}" if before else ""
        note = _joined(_dated(values.get("day")), reference, earlier)
        lines.append(Line(last["id"], values["name"], note, values["value"]))
    return lines


def _medicines(treatment: Data | None, today: date) -> list[Line]:
    """What the person takes, from their « Traitement » screen: not what they follow for somebody else."""
    medicines = [Medicine(**item) for item in (treatment or {}).get("medicines", [])]
    current = [item for item in medicines if not item.who and not (item.stops and item.stops < f"{today}")]
    return [Line("", item.name, _joined(rhythm_of(item), item.usage)) for item in current]


@dataclass(frozen=True, slots=True)
class Visit:
    """The next consultation, with what the person wants to raise."""

    values: Data
    day: date

    @property
    def questions(self) -> list[str]:
        """One per line of the record."""
        return [line.strip(" -*•\t") for line in self.values.get("ask", "").splitlines() if line.strip(" -*•\t")]

    def to_dict(self, today: date) -> Wire:
        """Serialize for the page."""
        values, time = self.values, self.values.get("time")
        role = _joined(values.get("role"), values.get("reason"))
        points = [{"court": _short(text), "texte": text, "icone": "checks"} for text in self.questions]
        return {
            "date": f"{self.day}",
            "heure": f"{self.day}T{time}" if time else "",
            "quand": capital(long_day(self.day)),
            "nom": values["who"],
            "titre": values["who"],
            "role": role,
            "lieu": values.get("place", ""),
            "dans": (self.day - today).days,
            "points": points,
        }


def _short(text: str) -> str:
    return text if len(text) <= POINT_CHARS else f"{text[:POINT_CHARS].rsplit(' ', 1)[0]}…"


class MedicalFile:
    """The records, seen from today."""

    def __init__(self, data: Data, treatment: Data | None, today: date) -> None:
        self.today = today
        self._records: dict[str, list[Data]] = {}
        for record in data["records"]:
            self._records.setdefault(record["kind"], []).append(record)
        self._medicines = _medicines(treatment, today)

    def of(self, kind: str) -> list[Data]:
        """The records of a kind."""
        return self._records.get(kind, [])

    def next_visit(self) -> Visit | None:
        """The nearest consultation, today included."""
        dated = [Visit(item["values"], date.fromisoformat(item["values"]["day"])) for item in self.of("visit")]
        ahead = [visit for visit in dated if visit.day >= self.today]
        return min(ahead, key=lambda visit: (visit.day, visit.values.get("time", "")), default=None)

    def sections(self) -> list[Section]:
        """The parts that hold something, what a doctor asks first on top."""
        conditions = sorted(
            self.of("condition"), key=lambda item: FIRST_TYPES.index(item["values"].get("type", "other"))
        )
        found = (
            Section("Traitement", "rk-pilule", self._medicines),
            Section("Antécédents et allergies", "rk-alerte", _lines(_condition, conditions)),
            Section("Résultats", "activite", _results(self.of("result"))),
            Section("Vaccins", "rk-bouclier", _lines(_vaccine, _latest(self.of("vaccine")))),
            Section("Consultations", "agenda", _lines(_visit, _latest(self.of("visit")))),
            Section("Soignants", "rk-stetho", _lines(_carer, self.of("carer"))),
        )
        return [section for section in found if section.lines]

    def block(self) -> Wire:
        """The card."""
        visit = self.next_visit()
        return {
            "type": "dossier",
            "titre": "À montrer en consultation",
            "rdv": visit.to_dict(self.today) if visit else None,
            "sections": [section.to_dict() for section in self.sections()],
        }

    def summary(self) -> Wire:
        """What the home page says of the screen."""
        visit = self.next_visit()
        title = f"{visit.values['who']}, {long_day(visit.day)}" if visit else "Pas de consultation prévue"
        points = [Point(section.title, f"{len(section.lines)}") for section in self.sections()]
        return Reading(title, points, eyebrow="Ton dossier santé", hidden=True).to_dict()

    def tiles(self) -> list[Tile]:
        """The reminders of the home page: a consultation in a few days, a vaccine that is due."""
        found, visit = [], self.next_visit()
        if visit and (visit.day - self.today).days <= REMINDER_DAYS:
            asked = len(visit.questions)
            reason = (
                counted(asked, "point à aborder", "points à aborder") if asked else "Prépare ce que tu veux aborder"
            )
            title = f"{visit.values['who']}, {long_day(visit.day)}"
            found.append(Tile(title, reason, "Consultation", SCREEN))
        due = [item["values"] for item in self.of("vaccine") if self._is_due(item["values"])]
        return [
            *found,
            *(Tile("Rappel de vaccin", f"{item['name']}, {_dated(item['next'])}", "Vaccin", SCREEN) for item in due),
        ]

    def _is_due(self, values: Data) -> bool:
        booster = _day(values.get("next"))
        return booster is not None and booster - self.today <= timedelta(BOOSTER_DAYS)


def _latest(records: Iterable[Data]) -> list[Data]:
    return sorted(records, key=lambda item: item["values"].get("day", ""), reverse=True)


def _lines(line: Callable[[Data], Line], records: Iterable[Data]) -> list[Line]:
    return [line(record) for record in records]


def medical_blocks(data: Data, treatment: Data | None, now: datetime) -> list[Wire]:
    """The screen: nothing until a first record is there."""
    if not data["records"]:
        return []
    file = MedicalFile(data, treatment, now.date())
    return [file.summary(), file.block(), documents_block("medical")]


def medical_tiles(data: Data | None, now: datetime) -> list[Tile]:
    """What the home page reminds of."""
    return MedicalFile(data, None, now.date()).tiles() if data else []
