"""Blocks of the Budget tab built from the tracking state: envelopes, Bankin' budget, weeks, recent expenses, alerts.

They read no store: `track_expenses` in `build/budget/tracking/__init__.py` reads the movements (the tests patch its
`ROOT` and `recognized_merchants`) into a `_TrackingState` and assembles these blocks.
"""

from __future__ import annotations

import datetime
import re
from typing import Any

from build.budget.bank import (
    BUDGET_COLORS,
    assign_budget_category,
    display_name_of,
    merchant_key,
)
from build.budget.tracking.state import (
    UNLIMITED_SUFFIX,
    _days_in_month,
    _effective_date,
    _envelope_budget,
    _eur2,
    _monday_of,
    _month_start,
    _short_date,
    _short_env_name,
    _TrackingState,
    is_debited_in,
)
from build.context import DAY_DATA, date_fr
from build.formatters import (
    DAYS_PER_WEEK,
    DAYS_TO_NEXT_MONTH,
    ISO_MONTH_LENGTH,
    MONTH_NAMES,
    NO_DAY_SORTS_LAST,
    SUNDAY,
    euros,
    plural,
)
from core import budget_categories
from core.budget_models import (
    BudgetCategoryMeta,
    BudgetFixedGroupMeta,
    BudgetOperation,
    BudgetOverrunItem,
    BudgetPeriodView,
    BudgetRecurrence,
    BudgetWeekSummary,
    EnvelopePeriodTab,
    EnvelopeRow,
    EnvelopesBlock,
    EnvelopeSpendBudget,
    MonthlyBudgetBlock,
    WeekBudgetCategory,
    WeekBudgetEntry,
    WeeksBudgetBlock,
)
from core.models import AnalysisPoint

MAX_DEBIT_ALERTS_SHOWN = 3  # debit differences named in the alert text
MAX_MONTH_DEBITS_SHOWN = 4  # month debits named in the summary text
OVERRUN_EPSILON_EUR = 0.5
DEBIT_ALERT_DIFF_EUR = 5


def _cumulate_spending(state: _TrackingState, start: datetime.date) -> dict[str, float]:
    """Spending per envelope between `start` and today (unlimited envelopes count under their base name)."""
    totals: dict[str, float] = {}
    for tx, name, effective in state.classified:
        if start <= effective <= state.today:
            clean = name.replace(UNLIMITED_SUFFIX, "")
            totals[clean] = totals.get(clean, 0.0) - tx["montant"]
    return totals


def _main_envelope_point(state: _TrackingState, envelope: dict[str, Any], by_month: dict[str, float]) -> AnalysisPoint:
    """Monthly analysis point of the main envelope: spent so far versus budget and pro-rata budget."""
    from build.health.readings import READING_SUBJECTS_MAP

    name = envelope["nom"]
    spent_m = by_month.get(name, 0.0)
    budget_m = envelope.get("mois", 0)
    rem_days = _days_in_month(state.today) - state.today.day
    to_date = _envelope_budget(envelope, max(state.today.replace(day=1), state.since), state.today, state.since)
    has_subject = name + "." in READING_SUBJECTS_MAP
    month_name = MONTH_NAMES[state.today.month - 1]
    return AnalysisPoint(
        tone=(
            "mauvais"
            if spent_m > budget_m + OVERRUN_EPSILON_EUR
            else "alerte"
            if spent_m > to_date + OVERRUN_EPSILON_EUR
            else "bon"
        ),
        title=name + ".",
        value=euros(spent_m),
        icon=None if has_subject else "budget",
        tint=None if has_subject else BUDGET_COLORS.get(name, "serie-1"),
        subtitle=f"sur {euros(budget_m)} en {month_name}, "
        + (f"reste {euros(budget_m - spent_m)}" if spent_m <= budget_m else f"{euros(spent_m - budget_m)} de trop"),
        text=(
            f"{name} : {euros(spent_m)} dépensés en {month_name} sur {euros(budget_m)} de budget "
            f"({euros(to_date)} prévus à ce jour), encore {plural(rem_days, 'jour')}."
        ),
    )


def _envelope_rows(state: _TrackingState, by_week: dict[str, float], by_month: dict[str, float]) -> list[EnvelopeRow]:
    """One row per configured envelope, plus the trailing "Hors budget" row."""
    rows = [
        EnvelopeRow(
            name=env["nom"],
            color=BUDGET_COLORS.get(env["nom"], "serie-1"),
            monthly_budget=None if env.get("sans_limite") else env.get("mois", 0),
            week=EnvelopeSpendBudget(
                by_week.get(env["nom"], 0.0),
                None if env.get("sans_limite") else state.weeks_budget[state.week_monday].get(env["nom"], 0.0),
            ),
            month=EnvelopeSpendBudget(
                by_month.get(env["nom"], 0.0), None if env.get("sans_limite") else env.get("mois", 0)
            ),
        )
        for env in state.tracking_cfg.get("enveloppes", [])
    ]
    rows.append(
        EnvelopeRow(
            name="Hors budget",
            color=BUDGET_COLORS["Hors budget"],
            week=EnvelopeSpendBudget(by_week.get("Hors budget", 0.0), None),
            month=EnvelopeSpendBudget(by_month.get("Hors budget", 0.0), None),
            is_outside=True,
        )
    )
    return rows


def _build_envelopes_section(state: _TrackingState) -> tuple[EnvelopesBlock, AnalysisPoint | None]:
    """Build the typed `EnvelopesBlock` and optional main-envelope monthly analysis point."""
    by_week = _cumulate_spending(state, state.week_monday)
    by_month = _cumulate_spending(state, state.today.replace(day=1))
    point = _main_envelope_point(state, state.main_envelope, by_month) if state.main_envelope else None
    block = EnvelopesBlock(
        title="Tes enveloppes",
        periods=[
            EnvelopePeriodTab("semaine", "Cette semaine", SUNDAY - state.today.weekday()),
            EnvelopePeriodTab(
                "mois",
                MONTH_NAMES[state.today.month - 1].capitalize(),
                _days_in_month(state.today) - state.today.day,
            ),
        ],
        rows=_envelope_rows(state, by_week, by_month),
        note=(
            "Grand anneau : tout ce que tu as dépensé sur le budget total, enveloppe par enveloppe. "
            "Budget d'une semaine : celui du mois au prorata des jours, du lundi au dimanche. "
            "« De trop » : ce qui dépasse, enveloppe par enveloppe, sans que l'une compense l'autre, "
            "comme dans « Tes semaines contre le budget » ; il peut donc dépasser l'écart entre le dépensé "
            "et le budget. Hors budget : les dépenses rangées dans aucune enveloppe. "
            f"Dépenses comptées depuis le {date_fr(state.since).rstrip('.')}. "
            "Une enveloppe à 0 € sans dépense n'est pas affichée : elle reste dans Régler. "
            "Prélèvements, virements entre tes comptes, impôts, URSSAF et épargne ne sont pas comptés. "
            "Un changement de budget recalcule aussi les semaines passées."
        ),
    )
    return block, point


def _operation_of(
    state: _TrackingState, tx: dict[str, Any], *, kind: str, category: str, effective: datetime.date
) -> BudgetOperation:
    """One movement as the expense sheets read it, the same for the budget block and the recent table.

    `kind` is `assign_budget_category`'s: an envelope or outside-budget expense can move to another month,
    a fixed charge (`poste`) cannot, a refund of care counts against its envelope like an expense, and any other kind
    kept here is money coming in. A movement of the health envelope carries its refund state.
    """
    name, domain = display_name_of(tx["libelle"], state.logos.get(merchant_key(tx["libelle"])))
    return BudgetOperation(
        day_index=effective.day,
        date_iso=effective.isoformat(),
        name=name,
        raw_label=tx["libelle"],
        amount=round(tx["montant"], 2),
        category=category,
        direction="s" if kind in ("enveloppe", "hors", "poste", "remboursement") else "e",
        tx_id=tx.get("id"),
        original_date=tx["date"] if effective.isoformat() != tx["date"] else None,
        hidden=tx.get("id") in state.hidden_ids,
        deferrable=kind in ("enveloppe", "hors"),
        domain=domain,
        is_fixed=kind == "poste",
        refund=state.refund_statuses.get(tx.get("id") or ""),
    )


def _build_period_operations(
    state: _TrackingState, months_list: list[datetime.date]
) -> tuple[dict[datetime.date, list[BudgetOperation]], dict[datetime.date, list[BudgetOperation]]]:
    """Build typed `BudgetOperation` lists bucketed by month start and ISO week Monday."""
    ops_month: dict[datetime.date, list[BudgetOperation]] = {month: [] for month in months_list}
    ops_week: dict[datetime.date, list[BudgetOperation]] = {}

    for tx in sorted(state.all_movements, key=lambda entry: entry["date"]):
        kind, target = assign_budget_category(tx, state.tracking_cfg, state.fixed_items)
        effective = (
            _effective_date(tx, state.deferrals)
            if kind in ("enveloppe", "hors")
            else datetime.date.fromisoformat(tx["date"])
        )
        if effective > state.today or _month_start(effective) not in ops_month:
            continue
        if kind in ("enveloppe", "hors", "remboursement"):
            cat = target or "Hors budget"
        elif kind == "poste":
            cat = target["groupe"]
        elif tx["montant"] > 0 and target != "virement entre tes comptes":
            cat = re.sub(r"\s+-\s+autres$", "", tx.get("categorie") or "", flags=re.I) or "Autres rentrées"
        else:
            continue

        op = _operation_of(state, tx, kind=kind, category=cat, effective=effective)
        ops_month[_month_start(effective)].append(op)
        ops_week.setdefault(_monday_of(effective), []).append(op.with_day_index(effective.weekday() + 1))
    return ops_month, ops_week


def _build_monthly_views(
    state: _TrackingState,
    months_list: list[datetime.date],
    ops_month: dict[datetime.date, list[BudgetOperation]],
) -> list[BudgetPeriodView]:
    """Build typed monthly `BudgetPeriodView` objects."""
    views: list[BudgetPeriodView] = []
    for month in months_list:
        month_end = (month + datetime.timedelta(days=DAYS_TO_NEXT_MONTH)).replace(day=1) - datetime.timedelta(days=1)
        d0 = max(month, state.since)
        recurrences = [
            BudgetRecurrence(
                day=item["jour"],
                label=item["libelle"],
                group=item["groupe"],
                amount=item["montant"],
                color=BUDGET_COLORS.get(item["groupe"], "serie-1"),
                organization=item.get("organisme"),
                passed=month < _month_start(state.today) or bool(item.get("jour") and item["jour"] <= state.today.day),
            )
            for item in sorted(state.fixed_items, key=lambda item: item.get("jour") or NO_DAY_SORTS_LAST)
            if is_debited_in(item, month.month) and not item.get("hors_total")
        ]
        views.append(
            BudgetPeriodView(
                id=month.isoformat()[:ISO_MONTH_LENGTH],
                label=MONTH_NAMES[month.month - 1].capitalize()
                + ("" if month.year == state.today.year else f" {month.year}"),
                days_count=month_end.day,
                start_day=d0.day,
                today_index=state.today.day if month == _month_start(state.today) else None,
                budgets={
                    env["nom"]: round(_envelope_budget(env, d0, month_end, state.since), 2) for env in state.envelopes
                },
                operations=ops_month[month],
                recurrences=recurrences,
            )
        )
    return views


def _build_weekly_views(
    state: _TrackingState, ops_week: dict[datetime.date, list[BudgetOperation]]
) -> list[BudgetPeriodView]:
    """Build typed weekly `BudgetPeriodView` objects."""
    views: list[BudgetPeriodView] = []
    for wk in state.weeks_list:
        sunday = wk + datetime.timedelta(days=SUNDAY)
        week_days = [wk + datetime.timedelta(days=k) for k in range(DAYS_PER_WEEK)]
        recurrences = [
            BudgetRecurrence(
                day=day.day,
                label=item["libelle"],
                group=item["groupe"],
                amount=item["montant"],
                color=BUDGET_COLORS.get(item["groupe"], "serie-1"),
                organization=item.get("organisme"),
                passed=day <= state.today,
            )
            for day in week_days
            for item in state.fixed_items
            if item.get("jour")
            and min(item["jour"], _days_in_month(day)) == day.day
            and is_debited_in(item, day.month)
            and not item.get("hors_total")
            and state.since <= day
        ]
        views.append(
            BudgetPeriodView(
                id=wk.isoformat(),
                label="Cette semaine" if wk == state.week_monday else f"{_short_date(wk)} – {_short_date(sunday)}",
                days_count=DAYS_PER_WEEK,
                start_day=(state.since.weekday() + 1) if wk < state.since else 1,
                today_index=state.today.weekday() + 1 if wk == state.week_monday else None,
                budgets={name: round(val, 2) for name, val in state.weeks_budget[wk].items()},
                operations=ops_week.get(wk, []),
                recurrences=recurrences,
                is_week=True,
            )
        )
    return views


def _build_bankin_budget_block(state: _TrackingState) -> MonthlyBudgetBlock:
    """Build the Bankin'-style typed `MonthlyBudgetBlock`."""
    cur_month, months_list = _month_start(state.since), []
    while cur_month <= state.today:
        months_list.append(cur_month)
        cur_month = (cur_month + datetime.timedelta(days=DAYS_TO_NEXT_MONTH)).replace(day=1)

    ops_month, ops_week = _build_period_operations(state, months_list)
    fixed_names = list(dict.fromkeys(item["groupe"] for item in state.fixed_items))
    fixed_only = budget_categories.fixed_only_groups(
        state.fixed_items, [env["nom"] for env in state.tracking_cfg.get("enveloppes", [])]
    )
    this_week = state.weeks_spend.get(state.week_monday, {})
    total_spent = sum(this_week.values())
    total_budget = sum(state.weeks_budget[state.week_monday].values())
    over = sum(max(0.0, val - state.weeks_budget[state.week_monday].get(n, 0.0)) for n, val in this_week.items())

    categories = [
        BudgetCategoryMeta(
            env["nom"],
            BUDGET_COLORS.get(env["nom"], "serie-1"),
            None if env.get("sans_limite") else env.get("mois", 0),
        )
        for env in state.tracking_cfg.get("enveloppes", [])
    ] + [BudgetCategoryMeta("Hors budget", BUDGET_COLORS["Hors budget"], is_outside=True)]

    return MonthlyBudgetBlock(
        title="Ton budget",
        today_iso=DAY_DATA["date"],
        categories=categories,
        fixed_groups=[BudgetFixedGroupMeta(g, BUDGET_COLORS.get(g, "serie-1"), g in fixed_only) for g in fixed_names],
        current_week=BudgetWeekSummary(
            spent=round(total_spent, 2),
            budget=round(total_budget, 2),
            overrun=round(over, 2),
            days_left=SUNDAY - state.today.weekday(),
            exceeded=[BudgetOverrunItem(_short_env_name(name), round(val, 2)) for name, val in state.exceeded],
        ),
        months=_build_monthly_views(state, months_list, ops_month),
        weeks=_build_weekly_views(state, ops_week),
    )


def _build_weeks_vs_budget_block(state: _TrackingState) -> WeeksBudgetBlock:
    """Build the multi-week comparison `WeeksBudgetBlock`."""
    cat_order = [
        name
        for name in [env["nom"] for env in state.tracking_cfg.get("enveloppes", [])] + ["Hors budget"]
        if any(state.weeks_spend.get(wk, {}).get(name, 0.0) > OVERRUN_EPSILON_EUR for wk in state.weeks_list)
    ]
    entries = [
        WeekBudgetEntry(
            monday_iso=wk.isoformat(),
            spent=round(sum(state.weeks_spend.get(wk, {}).values()), 2),
            budget=round(sum(state.weeks_budget[wk].values()), 2),
            overrun=round(
                sum(
                    max(0.0, val - state.weeks_budget[wk].get(n, 0.0))
                    for n, val in state.weeks_spend.get(wk, {}).items()
                ),
                2,
            ),
            is_current=wk == state.week_monday,
            categories=[
                WeekBudgetCategory(
                    name=name,
                    color=BUDGET_COLORS.get(name, "serie-1"),
                    spent=round(state.weeks_spend.get(wk, {}).get(name, 0.0), 2),
                    budget=(
                        None
                        if name in state.free_envelopes or name == "Hors budget"
                        else round(state.weeks_budget[wk].get(name, 0.0), 2)
                    ),
                )
                for name in cat_order
            ],
            exceeded=[
                BudgetOverrunItem(
                    name, round(val - state.weeks_budget[wk].get(name, 0.0), 2), BUDGET_COLORS.get(name, "serie-1")
                )
                for name, val in sorted(
                    state.weeks_spend.get(wk, {}).items(), key=lambda kv: state.weeks_budget[wk].get(kv[0], 0.0) - kv[1]
                )
                if val - state.weeks_budget[wk].get(name, 0.0) > OVERRUN_EPSILON_EUR
            ],
        )
        for wk in state.weeks_list
    ]
    return WeeksBudgetBlock(
        title="Tes semaines contre le budget",
        days_left=SUNDAY - state.today.weekday(),
        weeks=entries,
        note=(
            "Une colonne par semaine, du lundi au dimanche, de la plus ancienne à la semaine en cours ; "
            "dedans, une barre par catégorie dépensée, sur une seule échelle, le trait court étant l'enveloppe "
            "de la catégorie pour la semaine. Sous la semaine : le dépensé sur le budget de la semaine "
            "(celui du mois au prorata des jours), puis ce qui dépasse, enveloppe par enveloppe, sans que l'une "
            "compense l'autre : le dépassement peut donc être plus grand que l'écart entre le dépensé et le budget. "
            f"Hors budget : les dépenses rangées dans aucune enveloppe. Dépenses comptées depuis le "
            f"{_short_date(state.since)} ; un changement de budget recalcule aussi les semaines passées."
        ),
    )


def _build_week_summary_point(state: _TrackingState) -> AnalysisPoint:
    """Analysis point summarizing the current week against its budget."""
    this_week = state.weeks_spend.get(state.week_monday, {})
    total_budget = sum(state.weeks_budget[state.week_monday].values())
    total_spent = sum(this_week.values())
    over = sum(max(0.0, val - state.weeks_budget[state.week_monday].get(n, 0.0)) for n, val in this_week.items())
    planned_to_date = sum(
        _envelope_budget(env, max(state.week_monday, state.since), state.today, state.since) for env in state.envelopes
    )
    remaining = total_budget - total_spent
    days_left = SUNDAY - state.today.weekday()
    more_txt = f"encore {plural(days_left, 'jour')}" if days_left else "dernier jour"
    if state.exceeded:
        return AnalysisPoint(
            tone="mauvais",
            title="Semaine.",
            value=euros(total_spent),
            subtitle=f"sur {euros(total_budget)} : "
            + ", ".join(f"{_short_env_name(name).lower()} +{euros(val)}" for name, val in state.exceeded[:2]),
            headline=f"{euros(over)} de trop cette semaine, {more_txt}",
            text=(
                f"{euros(total_spent)} dépensés cette semaine sur {euros(total_budget)} de budget, "
                f"{euros(over)} au-delà des enveloppes : "
                + ", ".join(f"{name} +{euros(val)}" for name, val in state.exceeded)
                + "."
            ),
        )
    return AnalysisPoint(
        tone="bon" if total_spent <= planned_to_date else "alerte",
        title="Semaine.",
        value=euros(total_spent),
        subtitle=f"sur {euros(total_budget)}, rien au-delà des enveloppes",
        headline=f"{euros(remaining)} de marge cette semaine, {more_txt}",
        text=(
            f"{euros(total_spent)} dépensés cette semaine sur {euros(total_budget)} de budget, "
            f"sans dépassement : {euros(remaining)} de marge jusqu'à dimanche."
        ),
    )


def _build_outside_month_point(state: _TrackingState) -> AnalysisPoint | None:
    """Analysis point on this month's spending outside any envelope, or None."""
    month_txs = sorted(
        (
            tx
            for tx, eff in state.outside
            if eff.isoformat()[:ISO_MONTH_LENGTH] == DAY_DATA["date"][:ISO_MONTH_LENGTH] and eff <= state.today
        ),
        key=lambda tx: tx["montant"],
    )
    if not month_txs:
        return None
    count = len(month_txs)
    names = [display_name_of(tx["libelle"], state.logos.get(merchant_key(tx["libelle"])))[0] for tx in month_txs]
    month_name = MONTH_NAMES[state.today.month - 1]
    detail_suffix = (
        f" : {names[0]}" if count == 1 else f" : {names[0]} et {names[1]}" if count == 2 else f", dont {names[0]}"
    )
    return AnalysisPoint(
        tone="alerte",
        title="Hors budget.",
        value=euros(-sum(tx["montant"] for tx in month_txs)),
        subtitle=f"en {month_name}, {plural(count, 'dépense')}{detail_suffix}",
        text=(
            f"{plural(count, 'dépense')} sans enveloppe en {month_name}, "
            f"{euros(-sum(tx['montant'] for tx in month_txs))} : "
            + ", ".join(
                f"{name} {euros(-tx['montant'])}" for name, tx in zip(names, month_txs[:MAX_MONTH_DEBITS_SHOWN])
            )
            + "."
        ),
    )


def _build_debit_diff_point(state: _TrackingState) -> AnalysisPoint | None:
    """Analysis point on recurring bills costing more than budgeted, or None."""
    debit_diffs = [
        f"{item['libelle']} {_eur2(actual)} pour {_eur2(item['montant'])}"
        for item in state.fixed_items
        if (actual := state.recurring.get((item["groupe"], item["libelle"]))) is not None
        and is_debited_in(item, state.today.month)
        and actual - item["montant"] >= DEBIT_ALERT_DIFF_EUR
    ]
    if not debit_diffs:
        return None
    return AnalysisPoint(
        tone="alerte",
        title="Prélèvements.",
        text="Plus que prévu : " + ", ".join(debit_diffs[:MAX_DEBIT_ALERTS_SHOWN]) + ".",
    )
