"""Groceries, HelloFresh, Carrefour Drive, and weekly meal builders.

This module keeps the store readers (the tests patch `store_path` here) and the assembly of the tab; the pure
pieces live in `build/groceries/aisles.py`, `boxes.py`, `drive.py` and `meals.py`, and the names other modules and
the tests read are re-exported.
"""

from __future__ import annotations

import datetime
import json
from dataclasses import replace
from typing import Any

from build.budget.finances import assign_budget_category
from build.context import CONFIG, DAY_DATA, INCIDENTS, TITLES, date_fr
from build.formatters import (
    DAYS_PER_WEEK,
    DAYS_TO_NEXT_MONTH,
    ISO_DATE_LENGTH,
    ISO_MONTH_LENGTH,
    SUNDAY,
    plural,
)
from build.groceries.aisles import (
    AISLE_ORDER,
    aisle_of,
)
from build.groceries.boxes import (
    _build_hellofresh_items,
    _build_prepmymeal_items,
    _relative_days_fr,
    hellofresh_pause,
    hellofresh_stop,
)
from build.groceries.drive import (
    _compute_drive_rhythm_and_list,
    _drive_block_note,
    _drive_pickup_items,
    _drive_week_budget,
    _DriveContext,
    _last_order_contents,
    _make_drive_context,
    _next_drive_order_milestone,
    _order_item_count,
    _regulars_by_aisle,
    drive_amount,
    drive_euros,
    format_pickup_slot,
)
from build.groceries.meals import (
    _build_meal_costs_section,
    _build_weekly_meals_block,
    _WeeklyMealsContext,
)
from build.groceries.records import RecordedOrders, with_receipts, with_usual_products
from build.store_incidents import report_store_failure
from core.given_records import GROCERIES, GivenRecord, part_setting, records_of
from core.groceries_models import (
    CarrefourDriveBlock,
    DriveHistoryPoint,
    DriveLastOrder,
    DriveNextOrder,
    DriveRebuySummary,
    ShoppingListBlock,
)
from core.models import (
    AnalysisBlock,
    AnalysisPoint,
    KpiBlock,
    KpiItem,
    MilestoneItem,
    MilestonesBlock,
    NoteBlock,
    Theme,
)
from core.paths import store_path

MAX_ANALYSIS_POINTS = 4  # points shown in the grocery analysis block
MAX_DUE_ITEMS_IN_SHORT_TEXT = 3  # due items named in the short grocery text
MAX_DUE_ITEMS_IN_TEXT = 4  # due items named in the grocery text

# Rules of the groceries theme, coded with it: no instruction from the owner is recorded for them (CLAUDE.md,
# decisions.md, changelog), so change one only after asking them. Config keys (`courses.*`) override the defaults.
DRIVE_HISTORY_DAYS = 70  # Drive orders older than this before the last pickup are ignored
DRIVE_HISTORY_ORDERS = 8  # at most this many of the latest orders inside that window
HELLOFRESH_DEFAULT_DELIVERY_WEEKDAY = 5  # Monday = 0, so Saturday when `courses.hellofresh.livraison_jour` is unset
UBER_EATS_WINDOW_DAYS = 30
MILESTONE_HORIZON_DAYS = 10

__all__ = [
    "_compute_drive_rhythm_and_list",
    "aisle_of",
    "build_groceries_theme",
    "drive_amount",
    "drive_euros",
    "food_spending",
    "format_pickup_slot",
    "hellofresh_pause",
    "weekly_food_status",
]

_SOURCES_NOTE = (
    "Sources : confirmations de commande reçues par mail (Carrefour Drive, PrepMyMeal, Uber Eats) "
    "et relances HelloFresh, en lecture seule. Rien n'est commandé ni payé à ta place."
)


def food_spending(start: str, end: str) -> tuple[float, dict[str, float]]:
    """Compute food expenses (Drive Carrefour, Uber Eats, meal boxes) between two ISO dates inclusive."""
    detail: dict[str, float] = {}
    carrefour_path = store_path("courses-carrefour.json")
    if carrefour_path.exists():
        drive = [
            c
            for c in json.loads(carrefour_path.read_text(encoding="utf-8"))["commandes"]
            if c.get("retrait") and start <= c["retrait"] <= end
        ]
        detail["Drive Carrefour"] = sum(drive_amount(c)[0] or 0 for c in drive)

    tracking_path = store_path("courses-suivi.json")
    if tracking_path.exists():
        tracking_data = json.loads(tracking_path.read_text(encoding="utf-8"))
        ue = [x for x in tracking_data.get("ubereats", []) if start <= x["date"] <= end and x.get("total")]
        detail["Uber Eats"] = sum(x["total"] for x in ue)

        box = CONFIG["finances"].get("budget", {}).get("box_repas", {})
        d0, d1 = datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)
        pmm = box.get("prepmymeal", {}).get("semaine")
        if pmm:
            deliveries = [x for x in tracking_data.get("prepmymeal", []) if start <= x["livraison"] <= end]
            detail["PrepMyMeal"] = sum(x.get("total") or pmm for x in deliveries)

        hf = box.get("hellofresh", {})
        if hf.get("semaine"):
            delivery_weekday = (
                CONFIG.get("courses", {})
                .get("hellofresh", {})
                .get("livraison_jour", HELLOFRESH_DEFAULT_DELIVERY_WEEKDAY)
            )
            hf_since = datetime.date.fromisoformat(hf.get("depuis", start))
            pause = hellofresh_pause()
            count = sum(
                1
                for k in range((d1 - d0).days + 1)
                if (d0 + datetime.timedelta(days=k)).weekday() == delivery_weekday
                and hf_since <= d0 + datetime.timedelta(days=k) < (pause or datetime.date.max)
            )
            detail["HelloFresh"] = count * hf["semaine"]
    return sum(detail.values()), detail


def weekly_food_status(monday: datetime.date, today: datetime.date) -> tuple[float, float] | None:
    """Return `(non_carrefour_spent, weekly_budget)` for the Alimentation envelope, or None."""
    budget_cfg = CONFIG["finances"].get("budget", {})
    tracking = budget_cfg.get("suivi") or {}
    env = next(
        (e for e in tracking.get("enveloppes", []) if e.get("nom") == "Alimentation" and not e.get("sans_limite")),
        None,
    )
    if not env:
        return None
    since = tracking.get("depuis", "2000-01-01")

    def days_in_month(day: datetime.date) -> int:
        """Number of days of the month of `day`."""
        return (
            (day.replace(day=1) + datetime.timedelta(days=DAYS_TO_NEXT_MONTH)).replace(day=1)
            - datetime.timedelta(days=1)
        ).day

    budget = sum(
        env.get("mois", 0) / days_in_month(day)
        for day in (monday + datetime.timedelta(days=k) for k in range(DAYS_PER_WEEK))
        if day.isoformat() >= since
    )
    try:
        movements = list(
            json.loads(store_path("banque-historique.json").read_text(encoding="utf-8"))["mouvements"].values()
        )
    except FileNotFoundError:
        movements = []
    except (OSError, ValueError, KeyError) as error:
        report_store_failure(INCIDENTS, "courses", "banque-historique.json", "Budget courses de la semaine", error)
        movements = []
    try:
        reports = json.loads(store_path("depenses-reports.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        reports = {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "courses", "depenses-reports.json", "Budget courses de la semaine", error)
        reports = {}

    others = 0.0
    for tx in movements:
        if not since <= tx["date"] <= today.isoformat() or "carrefour" in tx["libelle"].lower():
            continue
        deferred = reports.get(tx.get("id"))
        if deferred and deferred > tx["date"][:ISO_MONTH_LENGTH]:
            first = datetime.date.fromisoformat(deferred + "-01")
            effective = first + datetime.timedelta(days=(DAYS_PER_WEEK - first.weekday()) % DAYS_PER_WEEK)
        else:
            effective = datetime.date.fromisoformat(tx["date"])
        if monday <= effective <= monday + datetime.timedelta(days=SUNDAY) and assign_budget_category(
            tx, tracking, budget_cfg.get("postes", [])
        ) == ("enveloppe", "Alimentation"):
            others -= tx["montant"]
    return others, budget


def _build_drive_block(ctx: _DriveContext) -> CarrefourDriveBlock:
    """Build the typed `CarrefourDriveBlock` summary widget."""
    parse_date = datetime.date.fromisoformat
    last_order = ctx.last_order
    assert last_order is not None
    in_progress = bool(last_order.get("retrait", "") >= ctx.today.isoformat())
    m_last, est_last = drive_amount(last_order)
    cutoff = parse_date(last_order["retrait"]) - datetime.timedelta(days=DRIVE_HISTORY_DAYS)
    hist = [c for c in ctx.drive if parse_date(c["retrait"]) >= cutoff][-DRIVE_HISTORY_ORDERS:]
    known_amounts = [amount for c in hist if (amount := drive_amount(c)[0])]
    week_orders = [
        c for c in ctx.drive if ctx.monday <= parse_date(c["retrait"]) <= ctx.monday + datetime.timedelta(days=SUNDAY)
    ]
    week_food = weekly_food_status(ctx.monday, ctx.today)
    regulars = [x for x in ctx.shopping_list if not x.dormant]

    by_aisle = _regulars_by_aisle(regulars)
    contents = _last_order_contents(last_order, ctx.visible_fn)

    return CarrefourDriveBlock(
        title="Ton Drive",
        last_order=DriveLastOrder(
            pickup_iso=last_order["retrait"],
            ordered_iso=last_order["commande_le"][:ISO_DATE_LENGTH],
            slot=format_pickup_slot(last_order.get("creneau")),
            store=last_order.get("magasin") or ctx.car_cfg.get("magasin"),
            amount=m_last,
            estimated=est_last,
            items_count=_order_item_count(last_order),
            products_count=len(last_order.get("produits") or []),
            to_pick_up=in_progress,
            url=last_order.get("lien"),
            aisles=[[r, contents[r]] for r in AISLE_ORDER if r in contents],
        ),
        next_order=DriveNextOrder(
            date_iso=ctx.next_pickup.isoformat(),
            rhythm_days=ctx.rhythm,
            order_before=date_fr(ctx.car_cfg.get("commander_avant", "15:00")),
            average_amount=round(sum(known_amounts) / len(known_amounts)) if known_amounts else None,
            history=[
                DriveHistoryPoint(
                    pickup_iso=c["retrait"],
                    amount=drive_amount(c)[0],
                    estimated=drive_amount(c)[1],
                    items_count=_order_item_count(c),
                )
                for c in hist
            ],
            url=ctx.car_cfg.get("lien"),
        ),
        week=_drive_week_budget(ctx, week_orders, week_food),
        rebuy=DriveRebuySummary(
            due_count=len(ctx.due_items),
            regular_count=len(regulars),
            date_iso=ctx.next_pickup.isoformat(),
            aisles=[[r, *by_aisle[r]] for r in AISLE_ORDER if r in by_aisle],
        ),
        note=_drive_block_note(ctx.rhythm),
    )


def _append_drive_items(
    ctx: _DriveContext,
    points: list[AnalysisPoint],
    milestones: list[MilestoneItem],
    kpis: list[KpiItem],
) -> tuple[bool, CarrefourDriveBlock | None]:
    """Append Carrefour Drive KPI, milestones, analysis point, and return `(in_progress, drive_block)`."""
    parse_date = datetime.date.fromisoformat
    last_order = ctx.last_order
    in_progress = bool(last_order and last_order.get("retrait", "") >= ctx.today.isoformat())

    m_last: float | None = None
    est_last = False
    if last_order:
        m_last, est_last = drive_amount(last_order)
        kpis.append(
            KpiItem(
                label="Dernier Drive",
                value=date_fr(parse_date(last_order["retrait"])),
                note=" · ".join(
                    x
                    for x in (
                        drive_euros(m_last, est_last) if m_last else "",
                        plural(_order_item_count(last_order), "article"),
                    )
                    if x
                ),
            )
        )
    if in_progress and last_order is not None:
        milestone, point = _drive_pickup_items(ctx, last_order, m_last, est_last)
        milestones.append(milestone)
        points.append(point)
    if last_order or ctx.car_cfg.get("magasin"):  # who never ordered there has nothing to order again
        milestones.append(_next_drive_order_milestone(ctx))
    drive_block = _build_drive_block(ctx) if last_order else None
    if ctx.due_items and not in_progress:
        points.append(
            AnalysisPoint(
                tone="alerte" if (ctx.next_pickup - ctx.today).days <= 2 else "info",
                title="Drive.",
                value=date_fr(ctx.next_pickup),
                subtitle=f"{plural(len(ctx.due_items), 'habituel')} à racheter : "
                + ", ".join(x.name.split(" ")[0].lower() for x in ctx.due_items[:MAX_DUE_ITEMS_IN_SHORT_TEXT]),
                text=f"{plural(len(ctx.due_items), 'habituel')} à racheter pour {date_fr(ctx.next_pickup)} : "
                + ", ".join(x.name.split(" ")[0].lower() for x in ctx.due_items[:MAX_DUE_ITEMS_IN_TEXT])
                + ".",
            )
        )
    return in_progress, drive_block


def _append_ubereats_summary(
    tracking: dict[str, Any],
    monday: datetime.date,
    today: datetime.date,
    points: list[AnalysisPoint],
    kpis: list[KpiItem],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Append 30-day Uber Eats analysis point and KPI, returning `(ue_orders, last_30d_orders)`."""
    parse_date = datetime.date.fromisoformat
    ue = [x for x in tracking.get("ubereats", []) if not x.get("courses")]
    week_ue = [x for x in ue if monday <= parse_date(x["date"]) <= today]
    m30 = [x for x in ue if 0 <= (today - parse_date(x["date"])).days < UBER_EATS_WINDOW_DAYS]
    p30 = [x for x in ue if UBER_EATS_WINDOW_DAYS <= (today - parse_date(x["date"])).days < 2 * UBER_EATS_WINDOW_DAYS]
    if m30:
        top = max({x["enseigne"] for x in m30}, key=lambda e: sum(1 for x in m30 if x["enseigne"] == e))
        trend = "" if not p30 else f" ({len(p30)} le mois d'avant)"
        points.append(
            AnalysisPoint(
                tone="alerte" if p30 and len(m30) > len(p30) else "info",
                title="Uber Eats.",
                value=f"{len(m30)} repas",
                subtitle="en 30 jours" + (f", {len(p30)} le mois d'avant" if p30 else "") + f" · surtout {top}",
                text=f"{len(m30)} commandes en 30 jours{trend}, surtout {top}.",
            )
        )
        kpis.append(
            KpiItem(
                label="Uber Eats, 30 jours",
                value=f"{len(m30)} repas",
                note=f"{len(week_ue)} cette semaine, surtout {top}",
            )
        )
    return ue, m30


def _groceries_headline(
    drive_ctx: _DriveContext,
    in_progress: bool,
    unpaid: list[dict[str, Any]],
    delivered: int,
) -> str:
    """Build the editorial headline for the Groceries reading block; `delivered`: the meals of the last 30 days."""
    if in_progress and drive_ctx.last_order is not None:
        base = f"Drive commandé, retrait {date_fr(datetime.date.fromisoformat(drive_ctx.last_order['retrait']))}"
    elif drive_ctx.due_items:
        products = plural(len(drive_ctx.due_items), "produit")
        base = f"{products} à racheter pour le Drive de {date_fr(drive_ctx.next_pickup)}"
    elif not drive_ctx.last_order and not drive_ctx.car_cfg.get("magasin"):  # who never ordered there
        base = f"{delivered} repas livrés en {UBER_EATS_WINDOW_DAYS} jours" if delivered else "Tes courses"
    else:
        base = f"Prochain Drive {date_fr(drive_ctx.next_pickup)}"
    return base + (", et HelloFresh à régulariser" if unpaid else "")


def _finalize_milestones(milestones: list[MilestoneItem], today: datetime.date) -> list[MilestoneItem]:
    """Sort milestones, keep those within MILESTONE_HORIZON_DAYS, and fill their relative `in_text` labels."""
    parse_date = datetime.date.fromisoformat
    milestones.sort(key=lambda m: (m.date, m.state != "alerte"))
    upcoming = [m for m in milestones if (parse_date(m.date) - today).days <= MILESTONE_HORIZON_DAYS]
    for item in upcoming:
        item.in_text = _relative_days_fr(parse_date(item.date), today) if item.state != "alerte" else "en retard"
    return upcoming


def _shopping_list_block(
    shopping_list: list[Any],
    last_order: dict[str, Any] | None,
    next_pickup: datetime.date,
    order_count: int,
    car_cfg: dict[str, Any],
) -> ShoppingListBlock:
    """Carrefour shopping list of habitual products, keyed by the last order to reset ticks."""
    origin = f"Produits achetés au moins deux fois, d'après {plural(order_count, 'commande')} Drive"
    return ShoppingListBlock(
        title="Ta liste Carrefour",
        batch_id=(last_order or {}).get("numero") or DAY_DATA["date"],
        subtitle=f"Commande attendue vers le {date_fr(next_pickup)}",
        note=(
            f"{origin if order_count else 'Tes produits habituels'} ; "
            "cochés d'office quand leur rythme habituel est atteint, les autres habituels "
            "repliés dessous. Tes coches tiennent jusqu'à la commande suivante."
        ),
        items=shopping_list,
        url=car_cfg.get("lien"),
    )


def _read_groceries_stores(records: list[GivenRecord]) -> tuple[dict[str, Any], RecordedOrders] | None:
    """Read the order tracking and the Carrefour Drive orders that have a pickup date; None when nothing was ordered."""
    tracking_path, carrefour_path = store_path("courses-suivi.json"), store_path("courses-carrefour.json")
    tracking = json.loads(tracking_path.read_text(encoding="utf-8")) if tracking_path.exists() else {}
    raw_drive = json.loads(carrefour_path.read_text(encoding="utf-8"))["commandes"] if carrefour_path.exists() else []
    orders = with_receipts([c for c in raw_drive if c.get("retrait")], records)
    is_known = (
        records
        or orders.drive
        or tracking.get("ubereats")
        or tracking.get("prepmymeal")
        or any((tracking.get("hellofresh") or {}).values())
    )
    return (tracking, orders) if is_known else None


def build_groceries_theme() -> dict[str, Any] | None:
    """Build the Courses tab: weekly meals, upcoming deliveries/orders, Drive stats, and shopping list."""
    cfg = CONFIG.get("courses")
    records = records_of(GROCERIES)
    stores = _read_groceries_stores(records) if cfg else None
    if not cfg or stores is None:
        return None

    tracking, orders = stores
    drive = orders.drive
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    monday = today - datetime.timedelta(days=today.weekday())
    pause_hf = hellofresh_stop(tracking, cfg.get("hellofresh", {}))
    car_cfg = cfg.get("carrefour", {})
    if every := part_setting(GROCERIES, "every"):
        car_cfg = {**car_cfg, "cadence_jours": int(every)}
    points, milestones, unpaid = _build_hellofresh_items(tracking, cfg.get("hellofresh", {}), pause_hf, today)
    pmm_pts, pmm_milestones, kpis = _build_prepmymeal_items(tracking, cfg, today)
    points += pmm_pts
    milestones += pmm_milestones

    drive_ctx = _make_drive_context(drive, car_cfg, monday, today, orders.elsewhere)
    usual = with_usual_products(drive_ctx.shopping_list, records, [*drive, *orders.elsewhere], drive_ctx.next_pickup)
    drive_ctx = replace(drive_ctx, shopping_list=usual, due_items=[item for item in usual if item.due])
    last_order, rhythm, next_pickup, shopping_list = (
        drive_ctx.last_order,
        drive_ctx.rhythm,
        drive_ctx.next_pickup,
        drive_ctx.shopping_list,
    )
    in_progress, drive_block = _append_drive_items(drive_ctx, points, milestones, kpis)
    ue, m30 = _append_ubereats_summary(tracking, monday, today, points, kpis)

    meals_ctx = _WeeklyMealsContext(tracking, drive, cfg, pause_hf, rhythm, monday, today)
    meals_block, meals_point = _build_weekly_meals_block(meals_ctx)
    if meals_point:
        points.append(meals_point)

    milestones = _finalize_milestones(milestones, today)
    headline = _groceries_headline(drive_ctx, in_progress, unpaid, len(m30))

    cost_block, cost_kpi, cost_point = _build_meal_costs_section(cfg, drive, ue, m30, pause_hf, rhythm)
    if cost_kpi:
        kpis.append(cost_kpi)
    if cost_point:
        points.append(cost_point)

    blocks: list[Any] = [
        AnalysisBlock(eyebrow="Lecture des courses", title=headline, points=points[:MAX_ANALYSIS_POINTS])
    ]
    if drive_block:
        blocks.append(drive_block)
    blocks += [MilestonesBlock("À recevoir, à commander", milestones)] if milestones else []
    blocks += [block for block in (meals_block, cost_block) if block]
    if shopping_list:
        blocks.append(_shopping_list_block(shopping_list, last_order, next_pickup, len(drive), car_cfg))
    blocks += [KpiBlock(items=kpis)] if kpis else []
    blocks.append(NoteBlock(_SOURCES_NOTE))
    return Theme(id="courses", title=TITLES["courses"], blocks=blocks).to_dict()
