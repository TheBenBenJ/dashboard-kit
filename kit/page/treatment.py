"""« Traitement »: what is left of each medicine, when to buy the next box, and which prescription ends.

It counts boxes and days. It never says whether to take, stop or change anything.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any

from kit.page.blocks import Point, Reading, Tile, Wire, documents_block
from kit.page.french import SPACE, long_day, short_day
from kit.shapes import Medicine
from kit.treatment import last_dose, left_on
from kit.wording import counted

SCREEN = "traitement"
TINTS = ("rk-c-violet", "rk-c-sarcelle", "rk-c-cyan", "rk-c-rose", "rk-c-indigo")
URGENT_DAYS = 2
SUMMARY_POINTS = 3
FAR_DAYS = 300
NAMES_SHOWN = 3
EVERY = {1: "par jour", 7: "par semaine", 30: "par mois"}
SAVED = ("name", "usage", "unit", "amount", "period", "box", "prescriber", "until", "stops", "paper")
Data = dict[str, Any]


def far_day(day: date, today: date) -> str:
    """« mercredi 3 mars », with its year when it is almost a year away: some prescriptions last that long."""
    is_far = abs((day - today).days) > FAR_DAYS
    return f"{long_day(day)}{f' {day.year}' if is_far else ''}"


def units(count: float, unit: str) -> str:
    """« 1 comprimé », « 2,5 gélules »."""
    text = f"{count:g}".replace(".", ",")
    return f"{text}{SPACE}{unit}{'s' if count >= 2 and not unit.endswith('s') else ''}"


def rhythm_of(medicine: Medicine) -> str:
    """« 1 gélule par jour », or that it is taken as needed."""
    return f"{units(medicine.amount, medicine.unit)} {EVERY[medicine.period]}" if medicine.amount else "au besoin"


@dataclass(frozen=True, slots=True)
class Stock:
    """One medicine seen from today; `warning` is how many days before its end the next box is to be bought."""

    medicine: Medicine
    today: date
    warning: int

    @property
    def left(self) -> float | None:
        """What is left today."""
        return left_on(self.medicine, self.today)

    @property
    def last(self) -> date | None:
        """The day of the last dose."""
        return last_dose(self.medicine)

    @property
    def is_over(self) -> bool:
        """Whether the treatment itself is finished."""
        return bool(self.medicine.stops) and self.medicine.stops < f"{self.today}"

    @property
    def is_enough(self) -> bool:
        """Whether what is left goes to the end of the treatment."""
        last, stops = self.last, self.medicine.stops
        return self.is_over or bool(last and stops and f"{last}" >= stops)

    @property
    def deadline(self) -> date | None:
        """The first day without a dose: the next box is to be bought before it."""
        return self.last + timedelta(days=1) if self.last else None

    @property
    def state(self) -> str:
        """In the words of the page: `epuise`, `urgent`, `pharmacie`, `ok`, or `inconnu`."""
        last = self.last
        if self.is_enough:
            return "ok"
        if self.left == 0:
            return "epuise"
        if last is None:
            return "inconnu"
        days = (last - self.today).days
        if days <= URGENT_DAYS:
            return "urgent"
        return "pharmacie" if days < self.warning else "ok"

    @property
    def is_to_buy(self) -> bool:
        """Whether a box is to be bought soon."""
        return self.state in ("epuise", "urgent", "pharmacie")

    @property
    def label(self) -> str:
        """The name, with whom it is for when it is somebody else."""
        return f"{self.medicine.name} ({self.medicine.who})" if self.medicine.who else self.medicine.name

    def figure(self) -> tuple[str, str]:
        """What the line says at its end, and the date under it."""
        left, last = self.left, self.last
        if self.is_over:
            return "Terminé", ""
        if left is None:
            return "À compter" if self.medicine.amount else "Au besoin", ""
        if left == 0:
            return "Plus rien", ""
        if last is None:
            return units(left, self.medicine.unit), ""
        days = (last - self.today).days
        return counted(days, "jour", "jours") if days else "Dernier jour", short_day(last)

    def until(self) -> str:
        """« dernière prise le vendredi 1er janvier »; the exact day is only known of what is taken each day."""
        if self.last is None:
            return ""
        words = "dernière prise le" if self.medicine.period == 1 else "de quoi tenir jusqu’au"
        return f"{words} {far_day(self.last, self.today)}"

    def _facts(self) -> list[tuple[str, str]]:
        medicine, left, deadline = self.medicine, self.left, self.deadline
        stock = ", ".join(filter(None, (units(left, medicine.unit), self.until()))) if left else ""
        until = f"valable jusqu'au {far_day(date.fromisoformat(medicine.until), self.today)}" if medicine.until else ""
        return [
            ("Pour", medicine.who),
            ("Comment", medicine.usage),
            ("Rythme", rhythm_of(medicine)),
            ("Stock", "plus rien" if left == 0 else stock),
            ("Racheter", f"avant le {far_day(deadline, self.today)}" if deadline and self.is_to_buy and left else ""),
            ("Ordonnance", ", ".join(filter(None, (medicine.prescriber, until)))),
            ("Fin du traitement", far_day(date.fromisoformat(medicine.stops), self.today) if medicine.stops else ""),
        ]

    def to_dict(self, tint: str) -> Wire:
        """Serialize for the page: a line, its sheet, and the values of the form."""
        value, note = self.figure()
        saved = asdict(self.medicine)
        return {
            "id": self.medicine.id,
            "nom": self.label,
            "court": self.label,
            "valeur": value,
            "note": note,
            "teinte": tint,
            "etat": self.state,
            "unite": self.medicine.unit,
            "boite": self.medicine.box,
            "lignes": [{"label": label, "value": text} for label, text in self._facts() if text],
            "saisie": {**{key: saved[key] for key in SAVED}, "left": self.left},
        }


@dataclass(frozen=True, slots=True)
class Prescription:
    """The medicines that end with the same prescription."""

    prescriber: str
    until: date
    medicines: tuple[str, ...]
    today: date
    warning: int

    @property
    def is_to_renew(self) -> bool:
        """Whether its end is near, or behind."""
        return self.today >= self.until - timedelta(days=self.warning)

    @property
    def name(self) -> str:
        """Who wrote it, when it is known."""
        return self.prescriber or "Ordonnance"

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        is_past = self.today > self.until
        end = f"{'finie depuis le' if is_past else 'jusqu’au'} {far_day(self.until, self.today)}"
        facts = [("Médicaments", ", ".join(self.medicines)), ("Valable", end)]
        return {
            "prescripteur": self.name,
            "traitements": list(self.medicines),
            "a_renouveler": self.is_to_renew,
            "expiree": is_past,
            "lignes": [{"label": label, "value": text} for label, text in facts],
        }

    def to_alert(self) -> Wire:
        """The line of « À faire »."""
        is_past = self.today > self.until
        end = f"{'finie le' if is_past else 'fin le'} {short_day(self.until)}"
        return {
            "ton": "urgent" if is_past else "bientot",
            "icone": "rk-ordo",
            "titre": "Ordonnance à renouveler",
            "sous": " · ".join(filter(None, (self.prescriber, end))),
            "texte": [f"Elle couvre : {', '.join(self.medicines)}."],
        }


class Cabinet:
    """Everything the screen, the home page and the reminders say, computed once."""

    def __init__(self, treatment: Data, today: date) -> None:
        medicines = [Medicine(**item) for item in treatment["medicines"]]
        self.stocks = [Stock(item, today, treatment["refill_days"]) for item in medicines]
        self.to_buy = [stock for stock in self.stocks if stock.is_to_buy]
        self.pharmacy = {"nom": treatment["pharmacy"] or "la pharmacie", "tel": treatment["phone"]}
        self.prescriptions = self._prescriptions(today, treatment["renewal_days"])
        self.to_renew = [item for item in self.prescriptions if item.is_to_renew]

    def _prescriptions(self, today: date, warning: int) -> list[Prescription]:
        groups: dict[tuple[str, str], list[str]] = {}
        for stock in self.stocks:
            if stock.medicine.until and not stock.is_over:
                groups.setdefault((stock.medicine.until, stock.medicine.prescriber), []).append(stock.label)
        return [
            Prescription(prescriber, date.fromisoformat(until), tuple(names), today, warning)
            for (until, prescriber), names in sorted(groups.items())
        ]

    @property
    def deadline(self) -> str:
        """« au plus vite », « avant le 3 janv. »: when to go to the pharmacy; empty when nothing is to buy."""
        if not self.to_buy:
            return ""
        if any(stock.state in ("epuise", "urgent") for stock in self.to_buy):
            return "au plus vite"
        return f"avant le {short_day(min(stock.deadline for stock in self.to_buy if stock.deadline))}"

    def _header(self) -> Wire | None:
        if not self.to_buy:
            return None
        lines = [f"{stock.label} : {stock.until() if stock.left else 'plus rien'}." for stock in self.to_buy]
        is_urgent = self.deadline == "au plus vite"
        return {
            "ton": "rouge" if is_urgent else "ambre",
            "titre": self.deadline.capitalize(),
            "fiche": f"Pharmacie {self.deadline}",
            "ids": [stock.medicine.id for stock in self.to_buy],
            "texte": lines,
        }

    def block(self) -> Wire:
        """The card of the screen, in the form of the exported page."""
        return {
            "type": "pacing_traitements",
            "titre": "Pharmacie",
            "tete": self._header(),
            "alertes": [item.to_alert() for item in self.to_renew],
            "meds": [stock.to_dict(TINTS[index % len(TINTS)]) for index, stock in enumerate(self.stocks)],
            "ordonnances": [item.to_dict() for item in self.prescriptions],
            "pharmacie": self.pharmacy if self.pharmacy["tel"] else None,
        }

    def summary(self) -> Wire:
        """What the home page says of the screen."""
        dated = [stock.deadline for stock in self.stocks if stock.deadline and not stock.is_enough]
        title = f"Rien à racheter avant le {short_day(min(dated))}" if dated else "Rien à racheter"
        if self.to_buy:
            title = f"Pharmacie {self.deadline}"
        nearest = sorted(self.stocks, key=lambda stock: stock.last or date.max)
        points = [Point(stock.label, stock.figure()[0]) for stock in nearest[:SUMMARY_POINTS]]
        return Reading(title, points, eyebrow="Lecture du traitement", hidden=True).to_dict()

    def tiles(self) -> list[Tile]:
        """The reminders of the home page: a box to buy, a prescription to renew."""
        boxes = [Tile(f"Pharmacie {self.deadline}", _names(self.to_buy), "Pharmacie", SCREEN)] if self.to_buy else []
        renewals = [
            Tile("Ordonnance à renouveler", item.to_alert()["sous"], "Ordonnance", SCREEN) for item in self.to_renew
        ]
        return [*boxes, *renewals]


def _names(stocks: Iterable[Stock]) -> str:
    names = [stock.label for stock in stocks]
    others = len(names) - NAMES_SHOWN
    return " · ".join([*names[:NAMES_SHOWN], *([counted(others, "autre", "autres")] if others > 0 else [])])


def treatment_blocks(treatment: Data, now: datetime) -> list[Wire]:
    """The summary, when there is something to sum up, the card, then the prescriptions."""
    cabinet = Cabinet(treatment, now.date())
    return [*([cabinet.summary()] if cabinet.stocks else []), cabinet.block(), documents_block("treatment")]


def treatment_tiles(treatment: Data | None, now: datetime) -> list[Tile]:
    """What the home page reminds of."""
    return Cabinet(treatment, now.date()).tiles() if treatment else []
