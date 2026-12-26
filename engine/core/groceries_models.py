"""Typed domain dataclasses for Groceries, Carrefour Drive, and Weekly Meals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from core.models import serialize


@dataclass(slots=True)
class DriveHistoryPoint:
    """Historical Drive order point plotted in the rhythm sparkline."""

    pickup_iso: str
    amount: float | None
    estimated: bool
    items_count: int

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "retrait": self.pickup_iso,
            "montant": self.amount,
            "estime": self.estimated,
            "articles": self.items_count,
        }


@dataclass(slots=True)
class DriveLastOrder:
    """Latest Carrefour Drive order card details."""

    pickup_iso: str
    ordered_iso: str
    slot: str
    store: str | None
    amount: float | None
    estimated: bool
    items_count: int
    products_count: int
    to_pick_up: bool
    url: str | None
    aisles: list[list[Any]]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "retrait": self.pickup_iso,
            "commande_le": self.ordered_iso,
            "creneau": self.slot,
            "magasin": self.store,
            "montant": self.amount,
            "estime": self.estimated,
            "articles": self.items_count,
            "produits": self.products_count,
            "a_retirer": self.to_pick_up,
            "lien": self.url,
            "rayons": self.aisles,
        }


@dataclass(slots=True)
class DriveNextOrder:
    """Projected next Carrefour Drive order and recent order history."""

    date_iso: str
    rhythm_days: int
    order_before: str
    average_amount: int | None
    history: list[DriveHistoryPoint]
    url: str | None

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "date": self.date_iso,
            "rythme": self.rhythm_days,
            "avant": self.order_before,
            "moyenne": self.average_amount,
            "historique": serialize(self.history),
            "lien": self.url,
        }


@dataclass(slots=True)
class DriveWeekBudget:
    """Current week's Drive spend against the Alimentation budget envelope."""

    monday_iso: str
    drive_spent: float
    estimated: bool
    orders_count: int
    other_spent: float | None
    budget: float | None
    days_left: int

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "lundi": self.monday_iso,
            "drive": self.drive_spent,
            "estime": self.estimated,
            "commandes": self.orders_count,
            "autres": self.other_spent,
            "budget": self.budget,
            "jours": self.days_left,
        }


@dataclass(slots=True)
class DriveRebuySummary:
    """Summary of recurring grocery products due for rebuy by aisle."""

    due_count: int
    regular_count: int
    date_iso: str
    aisles: list[list[Any]]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "n": self.due_count,
            "habituels": self.regular_count,
            "date": self.date_iso,
            "rayons": self.aisles,
        }


@dataclass(slots=True)
class CarrefourDriveBlock:
    """Complete Carrefour Drive overview widget (`type: "drive_carrefour"`)."""

    title: str
    last_order: DriveLastOrder
    next_order: DriveNextOrder
    week: DriveWeekBudget
    rebuy: DriveRebuySummary
    note: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "drive_carrefour",
            "titre": self.title,
            "derniere": self.last_order.to_dict(),
            "prochaine": self.next_order.to_dict(),
            "semaine": self.week.to_dict(),
            "racheter": self.rebuy.to_dict(),
            "note": self.note,
        }


@dataclass(slots=True)
class MealSlot:
    """Single lunch or dinner slot inside a `MealDay`."""

    moment: str
    source: str
    label: str
    is_actual: bool

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "moment": self.moment,
            "source": self.source,
            "libelle": self.label,
            "reel": self.is_actual,
        }


@dataclass(slots=True)
class MealDay:
    """One day column inside `WeeklyMealsBlock`."""

    weekday_short: str
    day_num: int
    is_today: bool
    is_past: bool
    slots: list[MealSlot]

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "jour": self.weekday_short,
            "num": self.day_num,
            "auj": self.is_today,
            "passe": self.is_past,
            "cases": serialize(self.slots),
        }


@dataclass(slots=True)
class WeeklyMealsBlock:
    """Weekly meal planner matrix (`type: "repas"`)."""

    title: str
    days: list[MealDay]
    legend: list[list[str]]
    note: str

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "repas",
            "titre": self.title,
            "jours": serialize(self.days),
            "legende": self.legend,
            "note": self.note,
        }


@dataclass(slots=True)
class ShoppingListItem:
    """Single recurring product row in `ShoppingListBlock`."""

    name: str
    aisle: str
    count: int
    last_bought: str
    rhythm_days: int
    quantity: int
    due: bool
    dormant: bool

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "nom": self.name,
            "rayon": self.aisle,
            "fois": self.count,
            "dernier": self.last_bought,
            "rythme_j": self.rhythm_days,
            "qte": self.quantity,
            "du": self.due,
            "endormi": self.dormant,
        }


@dataclass(slots=True)
class ShoppingListBlock:
    """Interactive Carrefour shopping checklist (`type: "liste"`)."""

    title: str
    batch_id: str
    subtitle: str
    note: str
    items: list[ShoppingListItem]
    url: str | None
    link_label: str = "Ouvrir Carrefour"

    def to_dict(self) -> dict[str, Any]:
        """The wire form read by the front: French JSON keys, built from the English attributes."""
        return {
            "type": "liste",
            "titre": self.title,
            "lot": self.batch_id,
            "sous_titre": self.subtitle,
            "note": self.note,
            "items": serialize(self.items),
            "lien": self.url,
            "lien_libelle": self.link_label,
        }
