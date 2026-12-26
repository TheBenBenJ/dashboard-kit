"""Monthly budget, Budget tab, and Finances/Markets theme builders (with bank/tracking re-exports)."""

from __future__ import annotations

import datetime
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from build.budget.bank import (
    BUDGET_COLORS,
    DATA_COLORS,
    SAVINGS_ENVELOPE,
    assign_budget_category,
    bankin_movements,
    category_overrides,
    display_name_of,
    merchant_key,
    merchant_name,
    merchant_registry_entry,
    monthly_recurrence_since,
    months_per_invoice,
    recognized_merchants,
)
from build.budget.market_periods import basket_periods, drawdown_periods, performance_periods, quote_cards
from build.budget.portfolio import (
    MARKET_CLASS_COLORS,
    enrich_market_quotes,
    market_lines_table,
    portfolio_charts_block,
    portfolio_date_label,
    portfolio_point,
    quote_unit,
    revalue_portfolio,
)
from build.budget.tracking import is_debited_in, month_savings_kpi, track_expenses
from build.context import CONFIG, DAY_DATA, TITLES, WEB_DATA, date_fr
from build.formatters import (
    DAYS_TO_NEXT_MONTH,
    INDEX_BASE,
    ISO_TIME_HHMM,
    LAST_COMMON_MONTH_DAY,
    MONTH_ABBREVIATIONS,
    MONTH_NAMES,
    MONTHS_PER_YEAR,
    NO_DAY_SORTS_LAST,
    PERCENT,
    basket,
    euros,
    percent,
    simulation,
)
from core.budget_models import GroupLegendItem, RecurringDebitItem, RecurringTimelineBlock
from core.models import (
    AnalysisBlock,
    AnalysisPoint,
    BarsBlock,
    BarSeries,
    BreakdownBlock,
    ChartSegment,
    DeadlineItem,
    DonutBlock,
    KpiBlock,
    KpiItem,
    LinesBlock,
    LineSeries,
    NoteBlock,
    QuotesBlock,
    TableBlock,
    TableColumn,
    Theme,
    TwoColumnBlock,
    serialize,
)
from core.owner import owner

UNRANKED_BLOCK_RANK = 3  # blocks of a type missing from the rank table sort after the ranked ones
MAX_LOW_LINES_SHOWN = 3  # funds listed in the "lowest" finance alert
MAX_NEAR_HIGH_LINES = 4  # funds listed as close to their high
MAX_LOANS_SHOWN = 4  # loans listed by monthly payment

__all__ = [
    "BUDGET_COLORS",
    "DATA_COLORS",
    "build_monthly_budget_blocks",
    "merchant_key",
    "merchant_registry_entry",
    "recognized_merchants",
    "monthly_recurrence_since",
    "months_per_invoice",
    "bankin_movements",
    "merchant_name",
    "display_name_of",
    "is_debited_in",
    "debit_home_card",
    "quote_unit",
    "assign_budget_category",
    "category_overrides",
    "track_expenses",
    "theme_budget",
    "theme_finances",
]

WEEKS_PER_YEAR = 52
FOOD_PROJECTION_MIN_DAY = 5
FOOD_HISTORY_MONTHS = 3
MAX_READING_POINTS = 4
DRAWDOWN_ALERT_RATIO = 0.92
NEAR_HIGH_RATIO = 0.97
NO_VALUE_NOTE = "Seules les mensualités des plans sont connues : aucune valorisation réelle du portefeuille. "


@dataclass(slots=True)
class _MonthlyIncomeContext:
    """Inputs for the monthly net-income breakdown and margin KPIs."""

    today: datetime.date
    fixed_total: float
    savings: float
    food: float
    food_proj: float | None
    food_basis: str
    box_monthly: float
    days_month: int
    income: float
    is_forecast: bool
    pause_hf: Any
    fixed_donut: DonutBlock
    month_savings: KpiItem | None = None


@dataclass(slots=True)
class _MarketReadingContext:
    """Computed market summary metrics used to render the Finances editorial reading block."""

    perf: dict[str, float]
    part: dict[str, float]
    total: float
    invested: float
    value: float
    lows: list[dict[str, Any]]
    near_high: list[dict[str, Any]]
    valued_lines: list[dict[str, Any]]


def _days_in_month(day: datetime.date) -> int:
    """Number of days in the month of `day`."""
    return (
        (day.replace(day=1) + datetime.timedelta(days=DAYS_TO_NEXT_MONTH)).replace(day=1) - datetime.timedelta(days=1)
    ).day


def debit_home_card(item: dict[str, Any]) -> tuple[str, str]:
    """Return `(title, detail)` for an upcoming debit card on the home screen."""
    label = item["libelle"] if item["libelle"][:2].isupper() else item["libelle"][:1].lower() + item["libelle"][1:]
    return f"Prélèvement {label}", f"{euros(item['montant'])}, {item['groupe'].lower()}" + (
        f" · {item['organisme']}" if item.get("organisme") else ""
    )


def _compute_upcoming_debits(items: list[dict[str, Any]], today: datetime.date) -> tuple[list[DeadlineItem], float]:
    """Compute upcoming dated debits over a rolling month and already-debited total for `today.month`."""
    upcoming: list[DeadlineItem] = []
    passed = 0.0
    for item in items:
        if not item.get("jour"):
            continue
        day = datetime.date(today.year, today.month, min(item["jour"], LAST_COMMON_MONTH_DAY))
        if day < today:
            if is_debited_in(item, today.month):
                passed += item["montant"]
            day = (day.replace(day=1) + datetime.timedelta(days=DAYS_TO_NEXT_MONTH)).replace(
                day=min(item["jour"], LAST_COMMON_MONTH_DAY)
            )
        if not is_debited_in(item, day.month):
            continue
        upcoming.append(
            DeadlineItem(
                label=f"{item['libelle']} · {item['groupe']}",
                amount_text=euros(item["montant"]),
                value=item["montant"],
                days=(day - today).days,
                date_label=f"le {day.day} {MONTH_NAMES[day.month - 1]}",
                organization=item.get("organisme"),
            )
        )
    upcoming.sort(key=lambda entry: entry.days)
    return upcoming, passed


def _project_monthly_food(
    today: datetime.date,
    pause_hf: Any,
    food_spend_fn: Callable[[str, str], tuple[float, dict[str, float]]],
) -> tuple[float, float | None, str, float, int]:
    """Project current month's food spending using month-to-date pace or 3-month average."""
    start = today.replace(day=1).isoformat()
    food, food_detail = food_spend_fn(start, today.isoformat())
    days_month = _days_in_month(today)
    box = CONFIG["finances"].get("budget", {}).get("box_repas", {})
    box_monthly = (
        sum(
            val.get("semaine", 0)
            for key, val in box.items()
            if isinstance(val, dict) and not (key == "hellofresh" and pause_hf)
        )
        * WEEKS_PER_YEAR
        / MONTHS_PER_YEAR
    )
    food_free = food - food_detail.get("PrepMyMeal", 0) - food_detail.get("HelloFresh", 0)
    food_proj = (food_free / today.day * days_month + box_monthly) if today.day >= FOOD_PROJECTION_MIN_DAY else None

    prev_months: list[float] = []
    prev_end = today.replace(day=1) - datetime.timedelta(days=1)
    for _ in range(FOOD_HISTORY_MONTHS):
        total_m, detail_month = food_spend_fn(prev_end.replace(day=1).isoformat(), prev_end.isoformat())
        if detail_month.get("Uber Eats") and detail_month.get("Drive Carrefour"):
            prev_months.append(total_m)
        prev_end = prev_end.replace(day=1) - datetime.timedelta(days=1)
    avg_food = sum(prev_months) / len(prev_months) if prev_months else None
    basis = "projetée"
    if avg_food and (food_proj or food) < avg_food:
        food_proj, basis = avg_food, "moyenne des mois précédents"
    return food, food_proj, basis, box_monthly, days_month


def _minus(text: str) -> str:
    """Replace the first ASCII hyphen with a typographic minus sign."""
    return text.replace("-", "−", 1)


def _income_kpi_block(
    ctx: _MonthlyIncomeContext, food_month: float, daily_margin: float, remaining: float, days_left: int
) -> KpiBlock:
    """Daily margin, the month's savings (bank income minus spending), fixed charges and food."""
    savings = [ctx.month_savings] if ctx.month_savings is not None else []
    if ctx.income > 0:
        parts = savings + [
            KpiItem(
                "Charges fixes",
                f"{ctx.fixed_total / ctx.income * PERCENT:.0f} % du net",
                euros(ctx.fixed_total) + " par mois",
            ),
            KpiItem("Alimentation", f"{food_month / ctx.income * PERCENT:.0f} % du net", ctx.food_basis),
        ]
    else:
        parts = savings + [
            KpiItem("Charges fixes", euros(ctx.fixed_total), "par mois"),
            KpiItem("Alimentation", euros(round(food_month)), ctx.food_basis),
        ]
    kpi_block = KpiBlock(
        items=[
            KpiItem(
                "Marge par jour",
                euros(round(daily_margin)),
                f"{euros(round(remaining))} sur {days_left} jours restants",
            )
        ]
        + parts
    )
    return kpi_block


def _build_monthly_income_blocks(ctx: _MonthlyIncomeContext) -> tuple[list[Any], AnalysisPoint]:
    """Build the two-column monthly income split, KPI strip, and editorial point."""
    food_month = ctx.food_proj or ctx.food
    remaining = ctx.income - ctx.fixed_total - ctx.savings - food_month
    month_name = MONTH_NAMES[ctx.today.month - 1]
    segments = [
        ChartSegment("Charges fixes", ctx.fixed_total, BUDGET_COLORS["Charges fixes"]),
        ChartSegment(SAVINGS_ENVELOPE, ctx.savings, BUDGET_COLORS[SAVINGS_ENVELOPE]),
        ChartSegment(
            "Alimentation" + (f" ({ctx.food_basis})" if ctx.food_proj else ""),
            round(food_month),
            BUDGET_COLORS["Alimentation"],
        ),
        ChartSegment("Reste", max(0, round(remaining)), BUDGET_COLORS["Reste"]),
    ]
    month_block = BreakdownBlock(
        title=f"Ton {month_name} : {euros(ctx.income)} net" + (" prévus" if ctx.is_forecast else ""),
        subtitle="Revenu net du tableau Freelance, réparti entre charges, épargne et alimentation",
        unit="€",
        decimals=0,
        segments=segments,
        note=(
            "Alimentation : box "
            + ("PrepMyMeal" if ctx.pause_hf else "PrepMyMeal et HelloFresh")
            + f" ({euros(round(ctx.box_monthly))} par mois), Drive Carrefour et Uber Eats, "
            + (
                "moyenne des 3 mois précédents, plus prudente que la projection du mois en cours"
                if ctx.food_basis != "projetée"
                else f"projetés sur {ctx.days_month} jours"
            )
            + "."
        ),
    )
    days_left = ctx.days_month - ctx.today.day + 1
    daily_margin = remaining / days_left if days_left else remaining
    kpi_block = _income_kpi_block(ctx, food_month, daily_margin, remaining, days_left)

    point = AnalysisPoint(
        tone="bon" if remaining > 0 else "mauvais",
        title="Ce mois.",
        value=_minus(euros(round(remaining))),
        subtitle=(
            f"après fixes, épargne et alimentation · {euros(round(daily_margin))} par jour"
            if remaining > 0
            else f"revenu net {_minus(euros(ctx.income))}, moins fixes, épargne et alimentation"
        ),
        headline=f"{_minus(euros(round(remaining)))} en {month_name} après fixes, épargne et alimentation",
        text=(
            f"{_minus(euros(ctx.income))} net en {month_name}, {euros(ctx.fixed_total + ctx.savings)} "
            f"de fixes et d'épargne : reste {_minus(euros(round(remaining)))} après l'alimentation, "
            f"{_minus(euros(round(daily_margin)))} par jour jusqu'à la fin du mois."
        ),
    )
    return [TwoColumnBlock([ctx.fixed_donut, month_block]), kpi_block], point


def _timeline_debit_items(dated: list[dict[str, Any]], today: datetime.date, days_m: int) -> list[RecurringDebitItem]:
    """Turn the dated recurring debits into timeline items (debits past this month are flagged as passed)."""
    return [
        RecurringDebitItem(
            day=min(item["jour"], days_m),
            label=item["libelle"],
            group=item["groupe"],
            amount=item["montant"],
            color=BUDGET_COLORS.get(item["groupe"], "serie-1"),
            passed=item["jour"] < today.day and is_debited_in(item, today.month),
            is_today=item["jour"] == today.day and is_debited_in(item, today.month),
            months=item.get("mois"),
            organization=item.get("organisme"),
            excluded_from_total=bool(item.get("hors_total")),
        )
        for item in sorted(dated, key=lambda item: item["jour"])
    ]


def _variable_debits_note(variables: list[dict[str, Any]]) -> str | None:
    """List the monthly debits that have no fixed day, with their invoice rhythm when they have one."""
    if not variables:
        return None
    return (
        "Sans date fixe : "
        + ", ".join(
            f"{item['libelle'].lower()} {euros(item['montant'])}"
            + (f" (moyenne mensuelle, factures {item['rythme']})" if item.get("rythme") else "")
            for item in variables
        )
        + "."
    )


def _build_recurring_timeline(
    today: datetime.date,
    items: list[dict[str, Any]],
    passed_total: float,
    first_upcoming: DeadlineItem,
) -> tuple[RecurringTimelineBlock, AnalysisPoint]:
    """Build the monthly recurring-debit `RecurringTimelineBlock` and analysis point."""
    days_m = _days_in_month(today)
    dated = [item for item in items if item.get("jour")]
    timeline_items = _timeline_debit_items(dated, today, days_m)
    variables = [item for item in items if not item.get("jour")]
    month_name = MONTH_NAMES[today.month - 1]
    prefix = "d’" if month_name[0] in "aeiou" else "de "
    note = _variable_debits_note(variables)
    block = RecurringTimelineBlock(
        title=f"Tes prélèvements {prefix}{month_name}",
        today_day=today.day,
        days_in_month=days_m,
        items=timeline_items,
        groups=[
            GroupLegendItem(group, BUDGET_COLORS.get(group, "serie-1"))
            for group in dict.fromkeys(item["groupe"] for item in dated)
        ],
        debited_so_far=passed_total,
        total=sum(item["montant"] for item in dated if is_debited_in(item, today.month)),
        note=note,
    )
    next_name = first_upcoming.label.split(" · ")[0]
    point = AnalysisPoint(
        tone="info",
        title="Prélèvements.",
        value=first_upcoming.amount_text,
        subtitle=f"prochain : {next_name}, {first_upcoming.date_label} · {euros(passed_total)} déjà prélevés",
        brand=first_upcoming.organization or first_upcoming.label,
        text=(
            f"{euros(passed_total)} déjà prélevés ce mois. "
            f"Prochain : {next_name}, {first_upcoming.amount_text} {first_upcoming.date_label}."
        ),
    )
    return block, point


def _build_recurring_table(today: datetime.date, items: list[dict[str, Any]], fixed_total: float) -> TableBlock:
    """Build the interactive recurring-debits detail table with toggle metadata."""
    ordered = sorted(items, key=lambda item: item.get("jour") or NO_DAY_SORTS_LAST)

    def when_label(item: dict[str, Any]) -> str:
        """Display label of when a recurring item is debited (day and months, or its rhythm)."""
        if item.get("jour"):
            return f"le {item['jour']}" + (
                f", {MONTH_ABBREVIATIONS[item['mois'][0] - 1]} à {MONTH_ABBREVIATIONS[item['mois'][-1] - 1]}"
                if item.get("mois")
                else ""
            )
        return item.get("rythme") or "variable"

    reasons: dict[str | None, list[str]] = {}
    for item in items:
        if item.get("hors_total"):
            reasons.setdefault(item.get("motif"), []).append(item["libelle"])

    def join_fr(labels: list[str]) -> str:
        """Join items with commas and a final French 'et'."""
        return ", ".join(labels[:-1]) + " et " + labels[-1] if len(labels) > 1 else labels[0]

    excluded_notes = [
        join_fr(labels) + (f", {reason}" if reason else "")
        for reason, labels in sorted(reasons.items(), key=lambda kv: kv[0] is not None)
    ]
    excluded_notes += [
        f"pas de prélèvement de {item['libelle'].lower()} en {MONTH_NAMES[today.month - 1]}"
        for item in items
        if not is_debited_in(item, today.month) and not item.get("hors_total")
    ]
    return TableBlock(
        title="Détail des prélèvements",
        columns=[
            TableColumn("Poste"),
            TableColumn("Groupe"),
            TableColumn("Jour"),
            TableColumn("Montant", numeric=True),
        ],
        rows=[[item["libelle"], item["groupe"], when_label(item), euros(item["montant"])] for item in ordered]
        + [["Total", "", "", euros(fixed_total)]],
        brands=[item.get("organisme") for item in ordered],
        colors={item["groupe"]: BUDGET_COLORS.get(item["groupe"], "serie-1") for item in ordered},
        toggles=[
            {
                "groupe": item["groupe"],
                "libelle": item["libelle"],
                "compte": not item.get("hors_total"),
                "montant": item["montant"],
                "ce_mois": is_debited_in(item, today.month),
            }
            for item in ordered
        ],
        note=("Hors total : " + " ; ".join(excluded_notes) + ".") if excluded_notes else None,
    )


def _fixed_charges_donut(fixed_total: float, groups: dict[str, float], diffs_present: list[str]) -> DonutBlock:
    """Donut of the monthly fixed charges by group, noting gaps with the amounts announced."""
    return DonutBlock(
        title=f"Tes charges fixes : {euros(fixed_total)} par mois",
        subtitle="Prélèvements et dépenses récurrentes, par poste",
        unit="€",
        center=euros(fixed_total),
        center_sub="par mois",
        segments=[ChartSegment(group, val, BUDGET_COLORS.get(group, "serie-1")) for group, val in groups.items()],
        note="Somme des postes comptés dans le total"
        + (" (" + ", ".join(diffs_present) + ")" if diffs_present else "")
        + ".",
    )


def _month_net_income(today: datetime.date) -> tuple[Any, bool]:
    """Return the freelance net income of the month and whether it is still a forecast."""
    freelance = DAY_DATA.get("freelance") or {}
    month_row = next((row for row in freelance.get("mois", []) if row["mois"] == MONTH_NAMES[today.month - 1]), None)
    income = month_row.get("net") if month_row else None
    is_forecast = (
        freelance.get("previsionnel_depuis") is not None and today.month - 1 >= freelance["previsionnel_depuis"]
    )
    return income, is_forecast


def _announced_gaps(budget_cfg: dict[str, Any], fixed_total: float, groups: dict[str, float]) -> list[str]:
    """List where the totals the owner announced differ from the sum of the configured fixed charges."""
    announced = budget_cfg.get("annonces", {})
    diffs = [
        f"total annoncé {euros(announced['total'])}" if announced.get("total") not in (None, fixed_total) else None,
        f"Logement annoncé {euros(announced['Logement'])} pour {euros(groups.get('Logement', 0))}"
        if announced.get("Logement") not in (None, groups.get("Logement"))
        else None,
    ]
    return [diff for diff in diffs if diff]


def build_monthly_budget_blocks() -> tuple[list[Any], list[dict[str, Any]]]:
    """Build monthly budget blocks: fixed charges, upcoming debits, and remaining net income."""
    from build.groceries import food_spending, hellofresh_pause

    budget_cfg = CONFIG["finances"].get("budget")
    if not budget_cfg:
        return [], []
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    items = budget_cfg["postes"]
    counted = [item for item in items if is_debited_in(item, today.month) and not item.get("hors_total")]
    fixed_total = sum(item["montant"] for item in counted)
    groups: dict[str, float] = {}
    for item in counted:
        groups[item["groupe"]] = groups.get(item["groupe"], 0) + item["montant"]

    upcoming, passed_total = _compute_upcoming_debits(items, today)
    income, is_forecast = _month_net_income(today)
    if not items and not income:
        return [], []
    savings = sum(line["mensualite"] for line in CONFIG["finances"]["lignes"])
    pause_hf = hellofresh_pause()
    food, food_proj, food_basis, box_monthly, days_month = _project_monthly_food(today, pause_hf, food_spending)

    fixed_donut = _fixed_charges_donut(fixed_total, groups, _announced_gaps(budget_cfg, fixed_total, groups))

    blocks: list[Any] = []
    points: list[AnalysisPoint] = []
    if income:
        inc_blocks, inc_point = _build_monthly_income_blocks(
            _MonthlyIncomeContext(
                today=today,
                fixed_total=fixed_total,
                savings=savings,
                food=food,
                food_proj=food_proj,
                food_basis=food_basis,
                box_monthly=box_monthly,
                days_month=days_month,
                income=income,
                is_forecast=is_forecast,
                pause_hf=pause_hf,
                month_savings=month_savings_kpi(),
                fixed_donut=fixed_donut,
            )
        )
        blocks.extend(inc_blocks)
        points.append(inc_point)
    else:
        blocks.append(fixed_donut)

    if upcoming:
        timeline_block, timeline_point = _build_recurring_timeline(today, items, passed_total, upcoming[0])
        blocks.append(timeline_block)
        points.append(timeline_point)

    if items:
        blocks.append(_build_recurring_table(today, items, fixed_total))
    return serialize(blocks), serialize(points)


def _food_spending_block() -> BarsBlock | None:
    """Monthly food spending bars (meal boxes, Drive, delivery) over the last four months."""
    from build.groceries import food_spending, hellofresh_pause

    today = datetime.date.fromisoformat(DAY_DATA["date"])
    months: list[tuple[str, dict[str, float]]] = []
    for k in range(FOOD_HISTORY_MONTHS, -1, -1):
        day = (today.replace(day=1) - datetime.timedelta(days=1)) if k else today
        for _ in range(k - 1):
            day = day.replace(day=1) - datetime.timedelta(days=1)
        start = day.replace(day=1)
        end = (
            today
            if k == 0
            else (start + datetime.timedelta(days=DAYS_TO_NEXT_MONTH)).replace(day=1) - datetime.timedelta(days=1)
        )
        _, detail = food_spending(start.isoformat(), end.isoformat())
        months.append((MONTH_ABBREVIATIONS[start.month - 1], detail))

    food_colors = {
        "PrepMyMeal": "prepmymeal",
        "HelloFresh": "hellofresh",
        "Drive Carrefour": "serie-3",
        "Uber Eats": "cat-4",
    }
    if any(detail for _, detail in months):
        told = owner().history
        since = told.after(" depuis ", told.food_mails_since)
        hf_pause = hellofresh_pause()
        hf_note: str | None = None
        if hf_pause:
            pause_day = datetime.date.fromisoformat(hf_pause) if isinstance(hf_pause, str) else hf_pause
            hf_note = f"en pause depuis le {pause_day.day} {MONTH_ABBREVIATIONS[pause_day.month - 1]}"
        return BarsBlock(
            title="Tes dépenses d'alimentation",
            subtitle="Box repas, Drive Carrefour et Uber Eats par mois, en euros (mois en cours incomplet)",
            unit="€",
            by_vendor=True,
            categories=[label for label, _ in months],
            series=[
                BarSeries(
                    name,
                    food_colors[name],
                    [round(detail.get(name, 0)) for _, detail in months],
                    note=hf_note if name == "HelloFresh" else None,
                )
                for name in food_colors
                if any(detail.get(name) for _, detail in months)
            ],
            note=(
                f"PrepMyMeal : livraisons relevées dans Gmail{since}. "
                f"HelloFresh : une box par samedi{since}, au prix de la dernière facture "
                "(estimation, l'historique des livraisons n'est pas dans Gmail)"
                + (f", plus aucune depuis sa pause le {date_fr(hf_pause)}" if hf_pause else "")
                + ". Drive Carrefour : une commande sans montant compte pour ses produits."
            ),
        )
    return None


def _budget_block_part(block: dict[str, Any]) -> str:
    """Assign each Budget block to 'suivi' (active spending) or 'comptes' (balances and recurring)."""
    btype = block.get("type")
    if btype in ("budget_mois", "semaines_budget", "mouvements_banque"):
        return "suivi"
    if btype == "table" and (block.get("reports") or block.get("ops")):
        return "suivi"
    if btype == "barres" and block.get("par_fournisseur"):
        return "suivi"
    return "comptes"


def theme_budget() -> dict[str, Any] | None:
    """Build the Budget tab: weekly/monthly Bankin' tracking, fixed charges, and food trends."""
    from build.health.readings import READING_SUBJECTS_MAP

    blocks, points = build_monthly_budget_blocks()
    blocks_s, points_s = track_expenses()
    if not blocks and not blocks_s:
        return None
    debit_alerts = [point for point in points_s if point["titre"] == "Prélèvements."]
    rank = {"budget_mois": 0, "table": 1, "semaines_budget": 2}
    blocks_s = sorted(blocks_s, key=lambda block: rank.get(block["type"], UNRANKED_BLOCK_RANK))
    blocks = blocks_s + blocks
    points = [point for point in points_s if point not in debit_alerts] + points + debit_alerts

    food_block = _food_spending_block()
    if food_block:
        blocks.append(food_block)

    for point in points:
        subject = READING_SUBJECTS_MAP.get(point["titre"])
        if subject and not point.get("ico"):
            point["ico"] = subject[0]
            point.setdefault("teinte", subject[1])

    headline = next((point["tete"] for point in points if point.get("tete")), "Ton budget du mois")
    all_blocks = [
        AnalysisBlock(
            eyebrow="Lecture du budget", title=headline, points=points[:MAX_READING_POINTS], hide_in_section=True
        ),
        *blocks,
        NoteBlock(
            f"Prélèvements donnés par {owner().first_name} (config finances.budget), revenu net du tableau Freelance, "
            "dépenses relevées dans les confirmations Gmail. Reste calculé, pas un solde de compte."
        ),
    ]
    theme = Theme(
        id="budget",
        title=TITLES["budget"],
        blocks=all_blocks,
        parts=[
            {"id": "suivi", "titre": "Suivi"},
            {"id": "comptes", "titre": "Comptes & Prélèvements"},
        ],
    ).to_dict()
    for block in theme["blocs"]:
        if block.get("type") not in ("analyse", "note"):
            block["partie"] = _budget_block_part(block)
    return theme


def _crypto_vs_etf_point(ctx: _MarketReadingContext, crypto: float) -> AnalysisPoint:
    """Reading point comparing 3-month crypto and ETF performance."""
    return AnalysisPoint(
        tone="bon" if ctx.perf["Crypto"] > ctx.perf["ETF"] else "alerte",
        title="Cryptos contre ETF.",
        value=percent(ctx.perf["Crypto"]),
        subtitle=f"contre {percent(ctx.perf['ETF'])} pour les ETF, sur 3 mois",
        brand="Bitcoin",
        text=(
            f"{percent(ctx.perf['Crypto'])} contre {percent(ctx.perf['ETF'])} sur 3 mois, "
            f"pour {crypto / ctx.total * PERCENT:.0f} % de tes versements."
        ),
    )


def _simulation_point(ctx: _MarketReadingContext) -> AnalysisPoint:
    """Reading point of what three monthly contributions would be worth today."""
    return AnalysisPoint(
        tone="bon" if ctx.value >= ctx.invested else "mauvais",
        title="Simulation.",
        value=euros(ctx.value),
        subtitle=f"3 mensualités ({euros(ctx.invested)}) versées depuis 3 mois, hors frais",
        text=(
            f"3 mensualités ({euros(ctx.invested)}) versées depuis 3 mois vaudraient "
            f"{euros(ctx.value)} ({percent((ctx.value / ctx.invested - 1) * PERCENT)}), hors frais."
        ),
    )


def _drawdown_point(ctx: _MarketReadingContext) -> AnalysisPoint:
    """Reading point listing the lines that fell below the drawdown alert ratio of their 3-month high."""
    low_lines = [line for line in ctx.lows if line["dernier"] / line["plus_haut_3m"] < DRAWDOWN_ALERT_RATIO]
    return AnalysisPoint(
        tone="alerte",
        title="En retrait.",
        subtitle="sous leur plus haut 3 mois",
        items=[
            {"nom": line["nom"], "valeur": percent((line["dernier"] / line["plus_haut_3m"] - 1) * PERCENT)}
            for line in low_lines[:MAX_LOW_LINES_SHOWN]
        ],
        text=", ".join(
            f"{line['nom']} {percent((line['dernier'] / line['plus_haut_3m'] - 1) * PERCENT)}"
            for line in low_lines[:MAX_LOW_LINES_SHOWN]
        )
        + " sous leur plus haut 3 mois.",
    )


def _near_high_point(ctx: _MarketReadingContext) -> AnalysisPoint:
    """Reading point listing the lines within 3 % of their 3-month high."""
    return AnalysisPoint(
        tone="info",
        title="Au plus haut.",
        subtitle="à moins de 3 % du plus haut",
        items=[
            {"nom": line["nom"], "valeur": percent((line["dernier"] / line["plus_haut_3m"] - 1) * PERCENT)}
            for line in ctx.near_high[:MAX_NEAR_HIGH_LINES]
        ],
        text=", ".join(line["nom"] for line in ctx.near_high[:MAX_NEAR_HIGH_LINES]) + ".",
    )


def _build_market_points(ctx: _MarketReadingContext) -> list[AnalysisPoint]:
    """Build the editorial reading points for the Finances / Markets tab."""
    crypto, etf = ctx.part.get("Crypto", 0), ctx.part.get("ETF", 0)
    points: list[AnalysisPoint] = []
    if ctx.valued_lines:
        points.append(portfolio_point(ctx.valued_lines, portfolio_date_label(CONFIG["finances"])))
    if crypto and etf:
        points.append(_crypto_vs_etf_point(ctx, crypto))
    if ctx.invested:
        points.append(_simulation_point(ctx))
    if ctx.lows[0]["dernier"] / ctx.lows[0]["plus_haut_3m"] < DRAWDOWN_ALERT_RATIO:
        points.append(_drawdown_point(ctx))
    if ctx.near_high:
        points.append(_near_high_point(ctx))
    return points[:MAX_READING_POINTS]


def _savings_charts_block(
    lines: list[dict[str, Any]],
    part: dict[str, float],
    total: float,
    indices: dict[str, list[Any]],
    classes: dict[str, list[dict[str, Any]]],
) -> TwoColumnBlock:
    """Monthly contributions donut next to the ETF versus crypto base-100 curves."""
    common_dates = set.intersection(*({date_iso for date_iso, _ in series} for series in indices.values()))
    return TwoColumnBlock(
        [
            DonutBlock(
                title=f"Où vont tes {euros(total)} par mois",
                subtitle="Versements mensuels par classe d'actifs",
                unit="€",
                center=euros(total),
                center_sub="par mois",
                segments=[ChartSegment(cls, val, MARKET_CLASS_COLORS.get(cls, "serie-1")) for cls, val in part.items()],
                note="Par ligne : "
                + ", ".join(
                    f"{line['nom']} {euros(line['mensualite'])}"
                    for line in sorted(lines, key=lambda line: -line["mensualite"])[:MAX_LOANS_SHOWN]
                )
                + "…",
            ),
            LinesBlock(
                title="ETF contre cryptos, base 100",
                subtitle="Paniers pondérés par tes mensualités",
                reference=INDEX_BASE,
                series=[
                    LineSeries(
                        cls, MARKET_CLASS_COLORS.get(cls, "serie-1"), [pt for pt in series if pt[0] in common_dates]
                    )
                    for cls, series in indices.items()
                ],
                periods=basket_periods(classes, MARKET_CLASS_COLORS),
            ),
        ]
    )


def _performance_bars_block(by_month: list[dict[str, Any]], lows: list[dict[str, Any]]) -> TwoColumnBlock:
    """Performance and distance to the highest price, one bar per line; one month and 3 months without a scale."""
    return TwoColumnBlock(
        [
            BarsBlock(
                title="Performance par ligne",
                subtitle="Variation du cours, en %",
                orientation="horizontale",
                signed=True,
                unit="%",
                categories=[line["nom"] for line in by_month],
                values=[line["var_1m_pct"] for line in by_month],
                periods=performance_periods(by_month),
            ),
            BarsBlock(
                title="Écart au plus haut",
                subtitle="Où en est chaque ligne par rapport à son sommet récent, en %",
                orientation="horizontale",
                unit="%",
                categories=[line["nom"] for line in lows],
                values=[round((line["dernier"] / line["plus_haut_3m"] - 1) * PERCENT, 1) for line in lows],
                periods=drawdown_periods(lows),
            ),
        ]
    )


def _basket_share(label: str, name: str, ctx: _MarketReadingContext) -> KpiItem:
    """The 3-month performance of one class of the monthly plans, and its share of the contributions."""
    share = f"{ctx.part.get(name, 0) / ctx.total * PERCENT:.0f} % des versements"
    return KpiItem(label, percent(ctx.perf.get(name, 0)), share)


def _market_kpi_block(by_day: list[dict[str, Any]], ctx: _MarketReadingContext) -> KpiBlock:
    """Best and worst line of the day, and the 3-month performance of each basket when there are monthly plans."""
    items = [
        KpiItem("Meilleure du jour", percent(by_day[-1]["var_jour_pct"], 2), by_day[-1]["nom"]),
        KpiItem("Moins bonne du jour", percent(by_day[0]["var_jour_pct"], 2), by_day[0]["nom"]),
    ]
    if ctx.total:
        items += [
            _basket_share("Panier ETF, 3 mois", "ETF", ctx),
            _basket_share("Panier crypto, 3 mois", "Crypto", ctx),
        ]
    return KpiBlock(items=items)


def _market_alert_summary(lines: list[dict[str, Any]]) -> str | None:
    """Theme summary naming the lines that moved more than the configured daily threshold."""
    alerts = [line for line in lines if abs(line["var_jour_pct"]) >= CONFIG["finances"]["seuil_alerte_jour_pct"]]
    if not alerts:
        return None
    return "Mouvement marqué aujourd'hui : " + ", ".join(
        f"{line['nom']} {percent(line['var_jour_pct'])}" for line in alerts
    )


def _portfolio_blocks(lines: list[dict[str, Any]], benchmarks: list[dict[str, Any]], held: str) -> list[Any]:
    """The tab of someone who holds or buys something. The baskets need monthly plans, the chart a known value."""
    plan_lines = [line for line in lines if line.get("mensualite")]
    valued_lines = [line for line in lines if line.get("valeur")]
    total = sum(line["mensualite"] for line in plan_lines)
    classes: dict[str, list[dict[str, Any]]] = {}
    for line in plan_lines:
        classes.setdefault(line["classe"], []).append(line)
    part = {cls: sum(line["mensualite"] for line in group) for cls, group in classes.items()}
    indices = {cls: basket(group) for cls, group in classes.items()}
    perf = {cls: series[-1][1] - INDEX_BASE for cls, series in indices.items()}
    invested, value = simulation(plan_lines)
    lows = sorted(lines, key=lambda line: line["dernier"] / line["plus_haut_3m"])
    near_high = [line for line in lines if line["dernier"] / line["plus_haut_3m"] > NEAR_HIGH_RATIO]
    by_day = sorted(lines, key=lambda line: line["var_jour_pct"])
    by_month = sorted(lines, key=lambda line: -line["var_1m_pct"])
    reading = _MarketReadingContext(perf, part, total, invested, value, lows, near_high, valued_lines)
    blocks: list[Any] = [
        AnalysisBlock(
            eyebrow="Lecture des marchés",
            title=_market_headline(reading, by_month),
            points=_build_market_points(reading),
        ),
    ]
    if valued_lines:
        blocks.append(portfolio_charts_block(valued_lines))
    if plan_lines:
        blocks.append(_savings_charts_block(plan_lines, part, total, indices, classes))
    return [
        *blocks,
        QuotesBlock("Mon portefeuille" if valued_lines else "Mes plans d'épargne", quote_cards(lines)),
        _performance_bars_block(by_month, lows),
        _market_kpi_block(by_day, reading),
        *([QuotesBlock("Repères de marché", quote_cards(benchmarks))] if benchmarks else []),
        market_lines_table(lines),
        _quotes_note(held if valued_lines and held else NO_VALUE_NOTE),
    ]


def _market_headline(ctx: _MarketReadingContext, by_month: list[dict[str, Any]]) -> str:
    """What three months of contributions gave; without any contribution, the line that rose the most in a month."""
    if not ctx.invested:
        return f"{by_month[0]['nom']} : {percent(by_month[0]['var_1m_pct'])} en un mois"
    leader = "les cryptos" if ctx.perf.get("Crypto", 0) > ctx.perf.get("ETF", 0) else "les ETF"
    return f"{percent((ctx.value / ctx.invested - 1) * PERCENT)} sur le panier en 3 mois, tiré par {leader}"


def _quotes_note(detail: str = "") -> NoteBlock:
    """Where the quotes come from, when they were read, and what `detail` adds of the portfolio."""
    return NoteBlock(
        "Cours Yahoo Finance, relevés à "
        + WEB_DATA["genere_a"][ISO_TIME_HHMM]
        + ". "
        + detail
        + "Lecture descriptive, pas un conseil d'investissement."
    )


def theme_finances() -> dict[str, Any] | None:
    """Build the Finances / Markets tab from Yahoo Finance quotes in `web.json`; without a quote, there is no tab."""
    settings = CONFIG["finances"]
    quotes = revalue_portfolio(enrich_market_quotes(WEB_DATA["cours"], settings["lignes"]), settings)
    if not quotes:
        return None
    lines = [quote for quote in quotes if quote.get("mensualite") or quote.get("valeur")]
    benchmarks = [
        {**quote, "devise": quote_unit(quote)}
        for quote in quotes
        if not (quote.get("mensualite") or quote.get("valeur"))
    ]
    date_label = portfolio_date_label(settings)
    held = (
        f"Portefeuille au dernier cours, quantités du relevé{owner().banks.held_at} du {date_label}, "
        "hors versements faits depuis. "
        if date_label
        else ""
    )
    return Theme(
        id="finances",
        title=TITLES["finances"],
        summary=_market_alert_summary(lines),
        blocks=_portfolio_blocks(lines, benchmarks, held)
        if lines
        else [QuotesBlock("Repères de marché", quote_cards(benchmarks)), _quotes_note()],
        source_ko="; ".join(err for err in WEB_DATA["erreurs"] if err.startswith("cours")) or None,
    ).to_dict()
