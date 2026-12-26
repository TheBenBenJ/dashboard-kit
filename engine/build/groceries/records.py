"""The till receipts and the usual products of the program around this one, in the words of the groceries screen.

A receipt of Carrefour is an order of the Drive like those read in the mails; one of another shop only tells what is
bought and when, so that it does not move the rhythm of the Drive. Pure functions.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from typing import Any

from build.context import date_fr
from build.formatters import DAYS_PER_WEEK
from build.groceries.aisles import aisle_of
from core.given_records import GivenRecord
from core.groceries_models import ShoppingListItem

DRIVE_STORE = "carrefour"
LINE = re.compile(
    r"(?:(?P<count>\d+(?:[.,]\d+)?)\s*[x\u00d7*]\s+)?(?P<name>.+?)(?:\s*[=:]\s*(?P<price>\d+(?:[.,]\d{1,2})?)\s*€?)?"
)


@dataclass(frozen=True, slots=True)
class BoughtProduct:
    """One line of a receipt; `paid` is the price of the whole line."""

    name: str
    count: float
    paid: float

    def to_dict(self) -> dict[str, Any]:
        """Serialize as a product of an order: nom, qte, pu (the price of one)."""
        price = {"pu": round(self.paid / self.count, 2)} if self.paid and self.count else {}
        return {"nom": self.name, "qte": max(1, round(self.count)), **price}


@dataclass(frozen=True, slots=True)
class RecordedOrders:
    """The orders of the Drive, those of the records among them, and the receipts of the other shops."""

    drive: list[dict[str, Any]]
    elsewhere: list[dict[str, Any]]


def _figure(text: str | None) -> float:
    return float(text.replace(",", ".")) if text else 0


def _product(line: str) -> BoughtProduct | None:
    """« 2 x Lait = 2,30 »; None for an empty line."""
    found = LINE.fullmatch(line.strip(" -•\t"))
    if not found or not found["name"].strip():
        return None
    return BoughtProduct(found["name"].strip(), _figure(found["count"]) or 1, _figure(found["price"]))


def _order(record: GivenRecord) -> dict[str, Any]:
    """A receipt in the shape of `courses-carrefour.json`."""
    products = [product.to_dict() for line in record.text("products").splitlines() if (product := _product(line))]
    day = record.text("day")
    total = record.number("total") or None
    base = {"numero": record.id, "commande_le": day, "retrait": day, "magasin": record.text("store")}
    return {**base, "total": total, "produits": products}


def with_receipts(drive: list[dict[str, Any]], records: list[GivenRecord]) -> RecordedOrders:
    """The orders with the receipts; one of the Drive the mails already told that day is not counted twice."""
    receipts = [_order(record) for record in records if record.kind == "order"]
    if not receipts:
        return RecordedOrders(drive, [])
    known = {order["retrait"] for order in drive}
    is_drive = [DRIVE_STORE in order["magasin"].casefold() for order in receipts]
    added = [order for order, here in zip(receipts, is_drive, strict=True) if here and order["retrait"] not in known]
    elsewhere = [order for order, here in zip(receipts, is_drive, strict=True) if not here]
    return RecordedOrders(sorted([*drive, *added], key=lambda order: str(order["retrait"])), elsewhere)


def _last_bought(name: str, orders: list[dict[str, Any]]) -> str:
    """The last day a product whose name begins like this one was bought, "" for none."""
    wanted = name.casefold()
    days = [
        order["retrait"]
        for order in orders
        if any(product["nom"].casefold().startswith(wanted) for product in order.get("produits") or [])
    ]
    return max(days, default="")


def with_usual_products(
    listed: list[ShoppingListItem],
    records: list[GivenRecord],
    orders: list[dict[str, Any]],
    next_order: datetime.date,
) -> list[ShoppingListItem]:
    """The list with the products somebody wrote: theirs, with their rhythm, comes before what the orders suggest."""
    written = []
    for record in (item for item in records if item.kind == "product"):
        name, every = record.text("name"), int(record.number("every")) or DAYS_PER_WEEK
        last = _last_bought(name, orders)
        is_due = not last or (next_order - datetime.date.fromisoformat(last)).days >= every
        written.append(
            ShoppingListItem(
                name=name,
                aisle=record.text("aisle") or aisle_of(name),
                count=sum(1 for order in orders if _last_bought(name, [order])),
                last_bought=date_fr(datetime.date.fromisoformat(last)) if last else "",
                rhythm_days=every,
                quantity=round(record.number("qty")) or 1,
                due=is_due,
                dormant=False,
            )
        )
    names = tuple(item.name.casefold() for item in written)
    others = [item for item in listed if not item.name.casefold().startswith(names)] if names else listed
    return sorted([*written, *others], key=lambda item: (not item.due, item.dormant)) if written else listed
