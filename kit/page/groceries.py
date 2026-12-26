"""« Courses »: the products the person buys again and when, from those they wrote and from their orders.

The rhythm of a product is the usual gap between two purchases; the next order comes at the usual gap between two.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from itertools import pairwise
from statistics import median_low
from typing import Any

from kit.page.aisles import AISLES, aisle_of
from kit.page.blocks import Point, Reading, Tile, Wire, documents_block
from kit.page.french import euros, long_day, short_day
from kit.wording import counted

SCREEN = "courses"
GAPS_CONSIDERED = 8  # the last ones: a rhythm changes
MIN_RHYTHM, MAX_RHYTHM = 2, 60  # days between two orders
USUAL_RHYTHM = 7  # days, while neither the orders nor the person say it
KEY_WORDS = 3  # what tells a product from another: a shop writes its weight or its brand after them
DORMANT_DAYS = 120  # what has not been bought for so long is no longer usual
DUE_SHARE = 0.85  # of the rhythm of a product: one waits for the next order, not for the empty shelf
MIN_PURCHASES = 2
SHOWN_ORDERS = 24
LINE = re.compile(
    r"(?:(?P<count>\d+(?:[.,]\d+)?)\s*[x×*]\s+)?(?P<name>.+?)(?:\s*[=:]\s*(?P<price>\d+(?:[.,]\d{1,2})?)\s*€?)?"
)
Data = dict[str, Any]


def _figure(text: str | None) -> float | None:
    return float(text.replace(",", ".")) if text else None


def _key(name: str) -> str:
    """The first words of a name, without its signs."""
    return " ".join(re.sub(r"[^\w'’ -]+", " ", name.lower()).split()[:KEY_WORDS])


def _usual_gap(days: list[date]) -> int | None:
    gaps = [(after - before).days for before, after in pairwise(sorted(set(days)))]
    return median_low(gaps[-GAPS_CONSIDERED:]) if gaps else None


@dataclass(frozen=True, slots=True)
class Line:
    """One product of an order; `price` is what was paid for all of it."""

    name: str
    count: float = 1
    price: float | None = None

    @classmethod
    def read(cls, text: str) -> Line | None:
        """« 2 x Lait = 2,30 »; None for an empty line."""
        found = LINE.fullmatch(text.strip(" -•\t"))
        if not found or not found["name"].strip():
            return None
        return cls(found["name"].strip(), _figure(found["count"]) or 1, _figure(found["price"]))


@dataclass(frozen=True, slots=True)
class Order:
    """What was bought on one day in one shop."""

    id: str
    store: str
    day: date
    total: float | None
    lines: tuple[Line, ...]

    @classmethod
    def of(cls, record: Data) -> Order:
        """The order a record tells."""
        values = record["values"]
        lines = (Line.read(text) for text in values.get("products", "").splitlines())
        day = date.fromisoformat(values["day"])
        return cls(record["id"], values["store"], day, values.get("total"), tuple(filter(None, lines)))

    @property
    def amount(self) -> float | None:
        """What was paid, else the sum of the prices known."""
        return self.total or round(sum(line.price or 0 for line in self.lines), 2) or None

    @property
    def count(self) -> int:
        """How many articles; one bought by weight is one."""
        return sum(int(line.count) if line.count >= 1 else 1 for line in self.lines)

    def to_dict(self) -> Wire:
        """One bar of the history."""
        return {
            "retrait": f"{self.day}",
            "montant": self.amount,
            "estime": self.amount is not None and not self.total,
            "articles": self.count,
        }

    def in_full(self, today: date) -> Wire:
        """The last order, with its products by aisle."""
        aisles: dict[str, list[list[Any]]] = {}
        for line in self.lines:
            unit = None if line.price is None else round(line.price / line.count, 4)
            aisles.setdefault(aisle_of(line.name), []).append([line.name, line.count, unit])
        return {
            **self.to_dict(),
            "commande_le": f"{self.day}",
            "magasin": self.store,
            "produits": len(self.lines),
            "a_retirer": self.day > today,
            "rayons": [[aisle, aisles[aisle]] for aisle in AISLES if aisle in aisles],
        }


@dataclass(slots=True)
class Habit:
    """A product bought again and again: written by the person, seen in the orders, or both."""

    name: str
    written: Data | None = None
    ident: str = ""
    days: list[date] = field(default_factory=list)
    counts: list[float] = field(default_factory=list)

    @property
    def rhythm(self) -> int | None:
        """The days between two purchases: what the person says, else what the orders tell."""
        return (self.written or {}).get("every") or _usual_gap(self.days)

    @property
    def count(self) -> int:
        """How many are taken at a time."""
        usual = sum(self.counts) / len(self.counts) if self.counts else 1
        return round((self.written or {}).get("qty") or usual) or 1

    @property
    def aisle(self) -> str:
        """Where it is found."""
        return (self.written or {}).get("aisle") or aisle_of(self.name)

    def is_due(self, then: date) -> bool:
        """Whether it will be missing at the next order."""
        if not self.days or not self.rhythm:
            return True
        return (then - max(self.days)).days >= self.rhythm * DUE_SHARE

    def is_usual(self, then: date, orders: int) -> bool:
        """What the person wrote is; a product of the orders must come back, unless there is only one order."""
        if self.written is not None:
            return True
        is_recent = (then - max(self.days)).days <= DORMANT_DAYS
        return is_recent and len(set(self.days)) >= min(MIN_PURCHASES, orders)

    def _history(self) -> str:
        if not self.days:
            return f"tous les {self.rhythm} jours" if self.rhythm else ""
        return f"{len(set(self.days))} fois · dernier {short_day(max(self.days))}"

    def to_dict(self, then: date) -> Wire:
        """Serialize for the page."""
        return {
            "id": self.ident,
            "rayon": self.aisle,
            "nom": self.name,
            "qte": self.count,
            "note": self._history(),
            "du": self.is_due(then),
        }


class Basket:
    """The orders and the habits of the person, seen from today."""

    def __init__(self, data: Data, today: date) -> None:
        self.today = today
        records = data["records"]
        orders = (Order.of(record) for record in records if record["kind"] == "order")
        self.orders = sorted(orders, key=lambda order: order.day)
        gap = _usual_gap([order.day for order in self.orders]) or data["settings"].get("every")
        self.rhythm = min(MAX_RHYTHM, max(MIN_RHYTHM, int(gap or USUAL_RHYTHM)))
        self.next_day = self._next_day()
        self.habits = self._habits([record for record in records if record["kind"] == "product"])

    def _next_day(self) -> date:
        """The first day after today that the rhythm falls on."""
        if not self.orders:
            return self.today + timedelta(1)
        last = self.orders[-1].day
        turns = max(1, -(-((self.today - last).days + 1) // self.rhythm))
        return last + timedelta(turns * self.rhythm)

    def _habits(self, written: list[Data]) -> list[Habit]:
        """What is due first, then what is bought most often."""
        found = {_key(item["values"]["name"]): self._written_habit(item) for item in written}
        for order in self.orders:
            for line in order.lines:
                habit = found.setdefault(_key(line.name), Habit(line.name))
                habit.days.append(order.day)
                habit.counts.append(line.count)
        usual = [habit for habit in found.values() if habit.is_usual(self.next_day, len(self.orders))]
        return sorted(usual, key=lambda habit: (not habit.is_due(self.next_day), -len(habit.days), habit.name))

    @staticmethod
    def _written_habit(record: Data) -> Habit:
        return Habit(record["values"]["name"], record["values"], record["id"])

    @property
    def due(self) -> list[Habit]:
        """What to buy at the next order."""
        return [habit for habit in self.habits if habit.is_due(self.next_day)]

    @property
    def average(self) -> int | None:
        """The usual amount of an order."""
        amounts = [order.amount for order in self.orders[-GAPS_CONSIDERED:] if order.amount]
        return round(sum(amounts) / len(amounts)) if amounts else None

    def _by_aisle(self) -> list[list[Any]]:
        counts = {aisle: [0, 0] for aisle in AISLES}
        for habit in self.habits:
            counts[habit.aisle][0 if habit.is_due(self.next_day) else 1] += 1
        return [[aisle, *both] for aisle, both in counts.items() if any(both)]

    def orders_block(self) -> Wire:
        """The week of the next order, the last one and what is usually paid."""
        return {
            "type": "commandes",
            "titre": "Tes commandes",
            "derniere": self.orders[-1].in_full(self.today),
            "prochaine": {
                "date": f"{self.next_day}",
                "rythme": self.rhythm,
                "moyenne": self.average,
                "historique": [order.to_dict() for order in self.orders[-SHOWN_ORDERS:]],
            },
            "racheter": {"n": len(self.due), "habituels": len(self.habits), "rayons": self._by_aisle()},
        }

    def list_block(self) -> Wire:
        """The shopping list: its ticks start again after each order."""
        return {
            "type": "liste",
            "titre": "Ta liste",
            "lot": self.orders[-1].id if self.orders else "",
            "items": [habit.to_dict(self.next_day) for habit in self.habits],
        }

    def summary(self) -> Wire:
        """What the home page says of the screen."""
        due = len(self.due)
        title = f"{counted(due, 'produit', 'produits')} à racheter" if due else "Rien à racheter"
        points = [Point("Prochaine commande", long_day(self.next_day))] if self.orders else []
        if self.average:
            points.append(Point("Panier moyen", euros(self.average, cents=False)))
        return Reading(title, points, eyebrow="Tes courses", hidden=True).to_dict()

    def tiles(self) -> list[Tile]:
        """The reminder of the home page, the day before the next order."""
        if not self.orders or not self.due or self.next_day > self.today + timedelta(1):
            return []
        title = f"{counted(len(self.due), 'produit', 'produits')} à racheter"
        return [Tile(title, f"Courses prévues {long_day(self.next_day)}", "Courses", SCREEN)]


def groceries_blocks(data: Data, now: datetime) -> list[Wire]:
    """The screen: nothing until a first product or order is there."""
    if not data["records"]:
        return []
    basket = Basket(data, now.date())
    orders = [basket.orders_block()] if basket.orders else []
    habits = [basket.list_block()] if basket.habits else []
    return [basket.summary(), *orders, *habits, documents_block("groceries")]


def groceries_tiles(data: Data | None, now: datetime) -> list[Tile]:
    """What the home page reminds of."""
    return Basket(data, now.date()).tiles() if data else []
