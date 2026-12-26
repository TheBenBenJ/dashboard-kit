"""Weekly meals of the groceries tab: the 14 meals of the week, who covers them, and the cost per meal.

Reads no store: `build/groceries/__init__.py` reads them (the tests patch its `store_path`) and passes the data in.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from build.context import CONFIG, date_fr
from build.formatters import DAYS_PER_WEEK, ISO_DATE_LENGTH, euros
from build.groceries.aisles import aisle_of
from build.groceries.boxes import NEVER_HAD
from build.groceries.drive import drive_amount
from core.groceries_models import MealDay, MealSlot, WeeklyMealsBlock
from core.models import AnalysisPoint, BarsBlock, KpiItem

# Rules of the groceries theme (HelloFresh, PrepMyMeal, Carrefour Drive, Uber Eats). The values were coded with the
# theme; no instruction from the owner is recorded for them (CLAUDE.md, decisions.md, changelog), so change one only
# after asking them. Config keys (`courses.*`, `finances.budget.box_repas`) override the defaults.
MEALS_PER_WEEK = 14  # two meals a day: what the boxes and the Drive have to cover between them
HELLOFRESH_DEFAULT_MEALS = 4  # meals per HelloFresh box when `hellofresh.repas` is unset
PREPMYMEAL_DEFAULT_MEALS = 8  # meals per PrepMyMeal week when `prepmymeal.repas` is unset
DRIVE_ORDERS_FOR_FOOD_SHARE = 4  # latest Drive orders averaged for the food share of the cost per meal
UBER_EATS_PRICE_SAMPLE = 20  # latest orders averaged for the Uber Eats cost per meal
UBER_EATS_FREQUENT_ORDERS = 4  # orders in the window from which the analysis flags the habit

_MEAL_SOURCE_LABELS: dict[str | None, str] = {"prepmymeal": "PrepMyMeal", "hellofresh": "HelloFresh", "drive": "Drive"}


@dataclass(slots=True)
class _WeeklyMealsContext:
    """Bundled inputs for building the weekly meals grid and summary point."""

    tracking: dict[str, Any]
    drive: list[dict[str, Any]]
    cfg: dict[str, Any]
    pause_hf: datetime.date | None
    rhythm: int
    monday: datetime.date
    today: datetime.date


def _planned_meals(ctx: _WeeklyMealsContext) -> dict[tuple[int, str], str]:
    """Map `(weekday, moment)` to the box source planned for that meal."""
    plan: dict[tuple[int, str], str] = {}
    for source in ("prepmymeal",) + (() if ctx.pause_hf else ("hellofresh",)):
        for day_idx, moment in ctx.cfg.get(source, {}).get("repas", []):
            plan[(day_idx, moment)] = source
    return plan


def _actual_delivery_meals(ctx: _WeeklyMealsContext) -> dict[tuple[int, str], list[str]]:
    """Map `(weekday, moment)` to the Uber Eats merchants actually ordered this week."""
    actuals: dict[tuple[int, str], list[str]] = {}
    for entry in ctx.tracking.get("ubereats", []):
        day = datetime.date.fromisoformat(entry["date"])
        if ctx.monday <= day < ctx.monday + datetime.timedelta(days=DAYS_PER_WEEK):
            slot_key = (day.weekday(), "midi" if entry["heure"] < "16:00" else "soir")
            actuals.setdefault(slot_key, []).append(entry["enseigne"])
    return actuals


def _drive_order_covering(ctx: _WeeklyMealsContext, day: datetime.date) -> dict[str, Any] | None:
    """Drive order feeding `day` while HelloFresh is paused, else None."""
    if not ctx.pause_hf:
        return None
    parse_date = datetime.date.fromisoformat
    span = datetime.timedelta(days=max(ctx.rhythm, DAYS_PER_WEEK))
    return next(
        (c for c in reversed(ctx.drive) if parse_date(c["retrait"]) <= day < parse_date(c["retrait"]) + span),
        None,
    )


def _week_meal_days(ctx: _WeeklyMealsContext) -> list[MealDay]:
    """The seven days of the week with a lunch and a dinner slot each."""
    from build.health.shared import SHORT_WEEKDAYS

    plan = _planned_meals(ctx)
    actuals = _actual_delivery_meals(ctx)
    days: list[MealDay] = []
    for idx in range(DAYS_PER_WEEK):
        day = ctx.monday + datetime.timedelta(days=idx)
        slots: list[MealSlot] = []
        for moment in ("midi", "soir"):
            src = plan.get((idx, moment))
            ub = actuals.get((idx, moment))
            if not src and not ub and _drive_order_covering(ctx, day):
                src = "drive"
            slots.append(
                MealSlot(
                    moment=moment,
                    source="ubereats" if ub and not src else (src or "libre"),
                    label=ub[0] if ub else _MEAL_SOURCE_LABELS.get(src, "À prévoir"),
                    is_actual=bool(ub),
                )
            )
        days.append(MealDay(SHORT_WEEKDAYS[idx], day.day, day == ctx.today, day < ctx.today, slots))
    return days


def _free_meals_point(ctx: _WeeklyMealsContext, days: list[MealDay]) -> AnalysisPoint | None:
    """Point on meals still without a box this week (or covered only by a Drive order)."""
    parse_date = datetime.date.fromisoformat
    free_count = sum(1 for d in days if not d.is_past for slot in d.slots if slot.source == "libre")
    drive_days = [
        ctx.monday + datetime.timedelta(days=i)
        for i, d in enumerate(days)
        if not d.is_past
        for slot in d.slots
        if slot.source == "drive"
    ]
    if free_count:
        return AnalysisPoint(
            tone="info",
            title="Repas libres.",
            value=str(free_count),
            subtitle=(
                "repas sans box ni commande Drive d'ici dimanche" if ctx.pause_hf else "repas sans box d'ici dimanche"
            ),
            text=f"{free_count} repas sans box d'ici dimanche : "
            + ("aucune commande Drive ne les couvre encore." if ctx.pause_hf else "Drive ou Uber Eats."),
        )
    if not drive_days:
        return None
    order = _drive_order_covering(ctx, drive_days[0])
    assert order is not None
    ordered_label = date_fr(parse_date(order["commande_le"][:ISO_DATE_LENGTH]))
    pickup_label = date_fr(parse_date(order["retrait"]))
    return AnalysisPoint(
        tone="info",
        title="Repas au Drive.",
        value=str(len(drive_days)),
        subtitle=f"repas sans box d'ici dimanche · commande du {ordered_label}",
        text=(
            f"{len(drive_days)} repas sans box d'ici dimanche, "
            f"avec la commande Drive du {ordered_label}, retrait le {pickup_label}."
        ),
    )


def _weekly_meals_note(ctx: _WeeklyMealsContext) -> str:
    """Where the meals of the boxes are set, and what covers the others."""
    note = "Les repas de tes box se choisissent dans les réglages de cette carte."
    if ctx.pause_hf == NEVER_HAD:
        return note
    if ctx.pause_hf:
        return note + (
            f" HelloFresh en pause depuis le {date_fr(ctx.pause_hf)} : "
            "le Drive porte les repas sans PrepMyMeal, les jours qu'une commande nourrit."
        )
    has_fruits = ctx.cfg.get("hellofresh", {}).get("fruits")
    return note + (" Fruits de la semaine livrés avec HelloFresh." if has_fruits else "")


def _build_weekly_meals_block(ctx: _WeeklyMealsContext) -> tuple[WeeklyMealsBlock | None, AnalysisPoint | None]:
    """Build the typed `WeeklyMealsBlock` and any related analysis point; none in a week nothing is known of."""
    days = _week_meal_days(ctx)
    used = {slot.source for day in days for slot in day.slots}
    if used == {"libre"}:
        return None, None
    point = _free_meals_point(ctx, days) if ctx.drive or _planned_meals(ctx) else None
    has_prepmymeal = bool(ctx.cfg.get("prepmymeal", {}).get("repas") or ctx.tracking.get("prepmymeal"))
    block = WeeklyMealsBlock(
        title="Tes repas de la semaine",
        days=days,
        legend=[
            *([["prepmymeal", "PrepMyMeal"]] if has_prepmymeal else []),
            ["drive", "Drive"] if ctx.pause_hf else ["hellofresh", "HelloFresh"],
            ["ubereats", "Uber Eats"],
            ["libre", "À prévoir"],
        ],
        note=_weekly_meals_note(ctx),
    )
    return block, point


def _drive_food_share(order: dict[str, Any]) -> float | None:
    """Food part of a Drive order amount (excludes household and hygiene products)."""
    amount = drive_amount(order)[0]
    if not amount:
        return None
    lines = [((p.get("qte") or 1) * (p.get("pu") or 0), aisle_of(p["nom"])) for p in order.get("produits") or []]
    total = sum(v for v, _ in lines)
    return amount * (1 - sum(v for v, r in lines if r in ("Maison", "Hygiène et soin")) / total) if total else amount


def _collect_meal_costs(
    cfg: dict[str, Any],
    drive: list[dict[str, Any]],
    pause_hf: datetime.date | None,
    rhythm: int,
) -> tuple[list[tuple[str, float, str]], list[float], int]:
    """Return `(costs, food_orders, drive_meals)`: cost per meal of PrepMyMeal and Drive or HelloFresh."""
    box = CONFIG["finances"].get("budget", {}).get("box_repas", {})
    hfc = cfg.get("hellofresh", {})
    costs: list[tuple[str, float, str]] = []

    if box.get("prepmymeal", {}).get("semaine"):
        costs.append(
            (
                "PrepMyMeal",
                box["prepmymeal"]["semaine"]
                / max(1, len(cfg["prepmymeal"].get("repas", [])) or PREPMYMEAL_DEFAULT_MEALS),
                "prepmymeal",
            )
        )

    drive_meals = MEALS_PER_WEEK - len(cfg.get("prepmymeal", {}).get("repas", []))
    food_orders = [x for x in (_drive_food_share(c) for c in drive[-DRIVE_ORDERS_FOR_FOOD_SHARE:]) if x]
    if pause_hf and food_orders and drive_meals > 0:
        costs.append(("Drive", sum(food_orders) / len(food_orders) * DAYS_PER_WEEK / rhythm / drive_meals, "drive"))
    elif box.get("hellofresh", {}).get("semaine") and not pause_hf:
        costs.append(
            (
                "HelloFresh",
                box["hellofresh"]["semaine"] / max(1, len(hfc.get("repas", [])) or HELLOFRESH_DEFAULT_MEALS),
                "hellofresh",
            )
        )
    return costs, food_orders, drive_meals


def _drive_cost_note(
    costs: list[tuple[str, float, str]],
    drive: list[dict[str, Any]],
    food_orders: list[float],
    drive_meals: int,
) -> str:
    """Sentence explaining how the Drive cost per meal (or weekly average) was derived."""
    parse_date = datetime.date.fromisoformat
    drive_avg = None
    if drive:
        weeks = max(1, (parse_date(drive[-1]["retrait"]) - parse_date(drive[0]["retrait"])).days / DAYS_PER_WEEK)
        drive_avg = sum(drive_amount(c)[0] or 0 for c in drive) / weeks
    return (
        f"Drive : la part alimentaire de tes {len(food_orders)} dernières commandes "
        f"(hors maison et hygiène), sur une semaine à ton rythme, partagée entre les {drive_meals} "
        "repas que PrepMyMeal ne porte pas ; petits-déjeuners et en-cas compris. "
        if any(key == "drive" for _, _, key in costs)
        else f"Drive Carrefour : {euros(round(drive_avg))} par semaine en moyenne, "
        "pour le reste des repas et la maison. "
        if drive_avg is not None
        else ""
    )


def _build_meal_costs_section(
    cfg: dict[str, Any],
    drive: list[dict[str, Any]],
    ue: list[dict[str, Any]],
    m30: list[dict[str, Any]],
    pause_hf: datetime.date | None,
    rhythm: int,
) -> tuple[BarsBlock | None, KpiItem | None, AnalysisPoint | None]:
    """Build the cost-per-meal horizontal bar chart, KPI, and optional analysis point."""
    costs, food_orders, drive_meals = _collect_meal_costs(cfg, drive, pause_hf, rhythm)
    ue_prices = [x["total"] for x in ue if x.get("total")]
    if ue_prices:
        costs.append(
            (
                "Uber Eats",
                sum(ue_prices[-UBER_EATS_PRICE_SAMPLE:]) / len(ue_prices[-UBER_EATS_PRICE_SAMPLE:]),
                "ubereats",
            )
        )

    if not costs:
        return None, None, None

    worst, best = max(costs, key=lambda x: x[1]), min(costs, key=lambda x: x[1])
    drive_note = _drive_cost_note(costs, drive, food_orders, drive_meals)
    bar_block = BarsBlock(
        title="Ce que te coûte un repas",
        orientation="horizontale",
        as_numbers=True,
        unit="€",
        categories=[name for name, _, _ in costs],
        values=[round(val, 2) for _, val, _ in costs],
        notes=[
            "le moins cher" if val == best[1] else f"{val / best[1]:.1f} fois {best[0]}".replace(".", ",")
            for _, val, _ in costs
        ],
        note=drive_note + f"{worst[0]} coûte {worst[1] / best[1]:.1f} fois {best[0]} par repas.".replace(".", ",", 1),
    )
    kpi = KpiItem(
        label="Repas le moins cher",
        value=f"{best[0]} {best[1]:.2f} €".replace(".", ","),
        note=f"{worst[0]} à {worst[1]:.2f} €".replace(".", ","),
    )
    point = None
    if worst[2] == "ubereats" and len(m30) >= UBER_EATS_FREQUENT_ORDERS:
        ratio = str(round(worst[1] / best[1], 1)).replace(".", ",")
        spent_30 = euros(round(sum(x.get("total") or 0 for x in m30)))
        point = AnalysisPoint(
            tone="info",
            title="Repas.",
            value=f"{ratio} fois",
            subtitle=f"le prix d'un repas {best[0]} pour un Uber Eats · {spent_30} en 30 jours",
            text=(
                f"Un Uber Eats coûte {ratio} fois un repas {best[0]} : "
                f"{len(m30)} commandes en 30 jours, soit {spent_30}."
            ),
        )
    return bar_block, kpi, point
