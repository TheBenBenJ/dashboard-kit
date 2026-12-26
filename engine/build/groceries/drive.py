"""Carrefour Drive pieces of the groceries tab: amounts, pickup rhythm, recurring list, week budget, pickups.

Pure: the orders are read by `build/groceries/__init__.py` (the tests patch its `store_path`) and passed in.
`build.groceries` re-exports the names the tests read.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from build.context import date_fr
from build.formatters import DAYS_PER_WEEK, HH_MM_LENGTH, ISO_DATE_LENGTH, SUNDAY, euros, plural
from build.groceries.aisles import aisle_of
from core.groceries_models import DriveWeekBudget, ShoppingListItem
from core.models import AnalysisPoint, MilestoneItem
from core.owner import owner

# Rules of the groceries theme, coded with it: no instruction from the owner is recorded for them (CLAUDE.md,
# decisions.md, changelog), so change one only after asking them. Config keys (`courses.*`) override the defaults.
DRIVE_GAPS_CONSIDERED = 8  # most recent pickup gaps used for the median rhythm
DRIVE_MIN_GAPS_FOR_RHYTHM = 3  # below this the configured `cadence_jours` is used
DRIVE_RHYTHM_MIN_DAYS = 4
DRIVE_RHYTHM_MAX_DAYS = 21
PRODUCT_KEY_WORDS = 3  # words of a product name that identify it across orders
ITEM_DORMANT_AFTER_DAYS = 120  # a product not bought for this long leaves the recurring list
ITEM_RECENT_MIN_DAYS = 45
ITEM_RECENT_RHYTHM_MULTIPLE = 3
ITEM_RECENT_MIN_PURCHASES = 3
ITEM_DUE_MIN_DAYS = 6
ITEM_DUE_RHYTHM_SHARE = 0.85  # a product is due once 85 % of its usual rhythm has elapsed


@dataclass(slots=True)
class _DriveContext:
    """Bundled Carrefour Drive state used across drive widgets and theme assembly."""

    drive: list[dict[str, Any]]
    last_order: dict[str, Any] | None
    rhythm: int
    next_pickup: datetime.date
    shopping_list: list[ShoppingListItem]
    due_items: list[ShoppingListItem]
    car_cfg: dict[str, Any]
    monday: datetime.date
    today: datetime.date
    visible_fn: Callable[[str], bool]


def drive_amount(order: dict[str, Any]) -> tuple[float | None, bool]:
    """Return `(euros, estimated)` for a Drive order, falling back to sum of product prices."""
    if order.get("total"):
        return order["total"], False
    est = sum((p.get("qte") or 1) * (p.get("pu") or 0) for p in order.get("produits") or [])
    return (round(est, 2), True) if est > 0 else (None, False)


def drive_euros(amount: float, estimated: bool) -> str:
    """Format a confirmed or estimated Drive order amount in French currency."""
    return euros(round(amount)) if estimated else f"{amount:,.2f} €".replace(",", " ").replace(".", ",")


def format_pickup_slot(slot: str | None) -> str:
    """Format a Drive pickup slot (`14h00-14h30` -> `14 h – 14 h 30`)."""
    match = re.match(r"(\d{1,2})h(\d{2})\s*-\s*(\d{1,2})h(\d{2})", slot or "")
    return (
        f"{date_fr(match[1] + ':' + match[2], 'heure')} – {date_fr(match[3] + ':' + match[4], 'heure')}"
        if match
        else (slot or "")
    )


def _order_item_count(order: dict[str, Any]) -> int:
    """Return total article count in a Drive order."""
    return sum(p.get("qte") or 1 for p in order.get("produits") or [])


def _drive_rhythm_days(drive: list[dict[str, Any]], car_cfg: dict[str, Any]) -> int:
    """Median gap between the latest Drive pickups, bounded; the configured `cadence_jours` with too few pickups."""
    pickup_days = sorted({datetime.date.fromisoformat(c["retrait"]) for c in drive})
    gaps = [(b - a).days for a, b in zip(pickup_days, pickup_days[1:])][-DRIVE_GAPS_CONSIDERED:]
    if len(gaps) >= DRIVE_MIN_GAPS_FOR_RHYTHM:
        return min(DRIVE_RHYTHM_MAX_DAYS, max(DRIVE_RHYTHM_MIN_DAYS, sorted(gaps)[len(gaps) // 2]))
    return car_cfg.get("cadence_jours", DAYS_PER_WEEK)


def _expected_drive_pickup(
    last_order: dict[str, Any] | None,
    rhythm: int,
    car_cfg: dict[str, Any],
    monday: datetime.date,
    today: datetime.date,
) -> datetime.date:
    """The next pickup after today: the last one plus the rhythm, else the configured weekday of this week."""
    if last_order:
        next_pickup = datetime.date.fromisoformat(last_order["retrait"]) + datetime.timedelta(days=rhythm)
        while next_pickup < today + datetime.timedelta(days=1):
            next_pickup += datetime.timedelta(days=rhythm)
        return next_pickup
    next_pickup = monday + datetime.timedelta(days=car_cfg.get("retrait_jour") or 0)
    if next_pickup < today:
        next_pickup += datetime.timedelta(days=DAYS_PER_WEEK)
    return next_pickup


def _drive_product_history(drive: list[dict[str, Any]], visible_fn: Callable[[str], bool]) -> dict[str, dict[str, Any]]:
    """Pickup dates and quantities of each visible product, keyed by the first words of its name."""
    history: dict[str, dict[str, Any]] = {}
    for order in drive:
        for prod in order.get("produits", []):
            if visible_fn(prod["nom"]):
                key = " ".join(re.sub(r"[^\w'’ -]+", " ", prod["nom"].lower()).split()[:PRODUCT_KEY_WORDS])
                entry = history.setdefault(key, {"dates": [], "qte": [], "nom": prod["nom"]})
                entry["dates"].append(order["retrait"])
                entry["qte"].append(prod.get("qte") or 1)
                entry["nom"] = prod["nom"]
    return history


def _recurring_shopping_list(history: dict[str, dict[str, Any]], next_pickup: datetime.date) -> list[ShoppingListItem]:
    """Products bought at least twice and not dormant, due ones first, each with its own rhythm."""
    parse_date = datetime.date.fromisoformat
    shopping_list: list[ShoppingListItem] = []
    for entry in history.values():
        dates = sorted(set(entry["dates"]))
        if len(dates) < 2:
            continue
        item_gaps = [(parse_date(b) - parse_date(a)).days for a, b in zip(dates, dates[1:])]
        item_rhythm = sorted(item_gaps)[len(item_gaps) // 2]
        since_last = (next_pickup - parse_date(dates[-1])).days
        if since_last > ITEM_DORMANT_AFTER_DAYS:
            continue
        recent = (
            since_last <= max(ITEM_RECENT_MIN_DAYS, item_rhythm * ITEM_RECENT_RHYTHM_MULTIPLE)
            and len(dates) >= ITEM_RECENT_MIN_PURCHASES
        )
        shopping_list.append(
            ShoppingListItem(
                name=entry["nom"],
                aisle=aisle_of(entry["nom"]),
                count=len(dates),
                last_bought=date_fr(parse_date(dates[-1])),
                rhythm_days=item_rhythm,
                quantity=round(sum(entry["qte"]) / len(entry["qte"])),
                due=recent and since_last >= max(ITEM_DUE_MIN_DAYS, item_rhythm * ITEM_DUE_RHYTHM_SHARE),
                dormant=not recent,
            )
        )
    shopping_list.sort(key=lambda x: (not x.due, x.dormant, -x.count))
    return shopping_list


def _compute_drive_rhythm_and_list(
    drive: list[dict[str, Any]],
    car_cfg: dict[str, Any],
    monday: datetime.date,
    today: datetime.date,
    visible_fn: Callable[[str], bool],
    elsewhere: Sequence[dict[str, Any]] = (),
) -> tuple[dict[str, Any] | None, int, datetime.date, list[ShoppingListItem]]:
    """Compute Carrefour Drive pickup rhythm, expected next pickup, and recurring shopping list.

    `elsewhere`: receipts of other shops, which only tell what is bought and when.
    """
    last_order = drive[-1] if drive else None
    rhythm = _drive_rhythm_days(drive, car_cfg)
    next_pickup = _expected_drive_pickup(last_order, rhythm, car_cfg, monday, today)
    shopping_list = _recurring_shopping_list(_drive_product_history([*drive, *elsewhere], visible_fn), next_pickup)
    return last_order, rhythm, next_pickup, shopping_list


def _regulars_by_aisle(regulars: list[ShoppingListItem]) -> dict[str, list[int]]:
    """Count the regular products per aisle as `[due, not yet due]`."""
    by_aisle: dict[str, list[int]] = {}
    for item in regulars:
        by_aisle.setdefault(item.aisle, [0, 0])[0 if item.due else 1] += 1
    return by_aisle


def _last_order_contents(last_order: dict[str, Any], visible_fn: Callable[[str], bool]) -> dict[str, list[list[Any]]]:
    """Group the visible products of the last Drive order by aisle as `[name, quantity, unit price]`."""
    contents: dict[str, list[list[Any]]] = {}
    for prod in last_order.get("produits") or []:
        if visible_fn(prod["nom"]):
            contents.setdefault(aisle_of(prod["nom"]), []).append([prod["nom"], prod.get("qte") or 1, prod.get("pu")])
    return contents


def _drive_week_budget(
    ctx: _DriveContext, week_orders: list[dict[str, Any]], week_food: tuple[float, float] | None
) -> DriveWeekBudget:
    """Summarize this week's Drive pickups against the weekly food budget (`week_food` = other spend, budget)."""
    return DriveWeekBudget(
        monday_iso=ctx.monday.isoformat(),
        drive_spent=round(sum(drive_amount(c)[0] or 0 for c in week_orders), 2),
        estimated=any(drive_amount(c)[1] for c in week_orders),
        orders_count=len(week_orders),
        other_spent=round(week_food[0], 2) if week_food else None,
        budget=round(week_food[1], 2) if week_food else None,
        days_left=SUNDAY - ctx.today.weekday(),
    )


def _drive_block_note(rhythm_days: int) -> str:
    """Explain, under the Drive block, where each figure comes from."""
    return (
        "Dernière commande : sa confirmation par mail ; quand le mail ne donne pas encore le montant, "
        "la somme des produits commandés en tient lieu, arrondie à l'euro. "
        f"Prochaine commande : l'écart médian entre tes dernières commandes ({rhythm_days} jours), "
        "que des vacances ou une commande de rattrapage le lendemain ne déplacent pas ; "
        "chaque barre est une commande, à sa date et à la hauteur de son montant, "
        "plus pâle pour un montant estimé, la prochaine en pointillé. "
        "Cette semaine : les commandes retirées du lundi au dimanche, face au budget Alimentation "
        "de la semaine (celui du mois au prorata des jours, comme dans le Budget) ; "
        f"les autres dépenses de l'enveloppe viennent des mails de {owner().banks.reporter}, "
        "Carrefour mis à part pour ne pas compter le Drive deux fois. "
        "À racheter : les produits achetés au moins trois fois dont le rythme habituel sera atteint "
        "à la prochaine commande, une part par rayon sur le total des produits habituels."
    )


def _drive_pickup_items(
    ctx: _DriveContext, last_order: dict[str, Any], m_last: float | None, est_last: bool
) -> tuple[MilestoneItem, AnalysisPoint]:
    """Pickup milestone and reading point of a Drive order still waiting to be collected."""
    parse_date = datetime.date.fromisoformat
    slot = format_pickup_slot(last_order.get("creneau"))
    time_str = (last_order.get("creneau") or "")[:HH_MM_LENGTH].replace("h", ":") if last_order.get("creneau") else None
    summary = plural(_order_item_count(last_order), "article") + (
        f", {drive_euros(m_last, est_last)}" if m_last else ""
    )
    ordered_label = date_fr(parse_date(last_order["commande_le"][:ISO_DATE_LENGTH]))
    pickup_label = date_fr(parse_date(last_order["retrait"]))
    milestone = MilestoneItem(
        date=last_order["retrait"],
        when=pickup_label,
        time=time_str,
        title="Retrait Drive Carrefour" + (f" {slot}" if slot else ""),
        detail=f"Commande du {ordered_label} : {summary}"
        + (f" · {last_order['magasin']}" if last_order.get("magasin") else ""),
        category="carrefour",
        state="livraison",
        url=last_order.get("lien"),
    )
    point = AnalysisPoint(
        tone="bon",
        title="Drive.",
        value=pickup_label,
        subtitle="retrait" + (f" {slot}" if slot else "") + f" · {summary}",
        text=(
            f"Commande passée le {ordered_label}, retrait {pickup_label}"
            + (f" {slot}" if slot else "")
            + f" : {summary}"
            + (
                " (estimé d'après les produits : le mail de confirmation ne donne pas encore le montant)"
                if m_last and est_last
                else ""
            )
            + f". {len(ctx.due_items)} habituels manquent déjà pour la prochaine, "
            f"vers le {date_fr(ctx.next_pickup)}."
        ),
    )
    return milestone, point


def _next_drive_order_milestone(ctx: _DriveContext) -> MilestoneItem:
    """Build the "order the Drive before ..." milestone for the next expected pickup."""
    due_label = "habituels" if len(ctx.due_items) > 1 else "habituel"
    return MilestoneItem(
        date=ctx.next_pickup.isoformat(),
        when=date_fr(ctx.next_pickup),
        title=f"Commander le Drive avant {date_fr(ctx.car_cfg.get('commander_avant', '15:00'))}",
        detail=(
            f"{plural(len(ctx.due_items), 'produit')} {due_label} à racheter"
            if ctx.due_items
            else f"tous les {ctx.rhythm} jours"
        ),
        category="carrefour",
        state="a_faire",
        url=ctx.car_cfg.get("lien"),
    )


def _make_drive_context(
    drive: list[dict[str, Any]],
    car_cfg: dict[str, Any],
    monday: datetime.date,
    today: datetime.date,
    elsewhere: Sequence[dict[str, Any]] = (),
) -> _DriveContext:
    """Compute the Drive rhythm and recurring list, hiding the products excluded in the Carrefour config."""
    excluded = [m.lower() for m in car_cfg.get("exclus", [])]

    def visible(name: str) -> bool:
        """False for products the configuration excludes from the recurring list."""
        return not any(m in name.lower() for m in excluded)

    last_order, rhythm, next_pickup, shopping_list = _compute_drive_rhythm_and_list(
        drive, car_cfg, monday, today, visible, elsewhere
    )
    return _DriveContext(
        drive=drive,
        last_order=last_order,
        rhythm=rhythm,
        next_pickup=next_pickup,
        shopping_list=shopping_list,
        due_items=[x for x in shopping_list if x.due],
        car_cfg=car_cfg,
        monday=monday,
        today=today,
        visible_fn=visible,
    )
