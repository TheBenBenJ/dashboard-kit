"""The weekly KPI strip of the Budget tab: spent this week, overrun, main envelope, debits outside the budget."""

from __future__ import annotations

import datetime

from build.budget.bank import BUDGET_COLORS, DATA_COLORS, display_name_of, merchant_key
from build.budget.tracking.state import UNLIMITED_SUFFIX, _monday_of, _short_env_name, _TrackingState
from build.context import date_fr
from build.formatters import DAYS_PER_WEEK, SUNDAY, euros, plural
from core.budget_models import BarVisual, PartVisual, PartVisualSegment, RankingItem, RankingVisual
from core.models import KpiBlock, KpiItem

MAX_OUTSIDE_WEEK_SHOWN = 3  # debits outside the current week listed in the alert
RECENT_WEEKS_WINDOW = 4


def _week_budget_total(state: _TrackingState, monday: datetime.date) -> float:
    """Sum of every envelope budget of the week starting on `monday`."""
    return sum(state.weeks_budget[monday].values())


def _week_spent_total(state: _TrackingState, monday: datetime.date) -> float:
    """Total spent (all envelopes) during the week starting on `monday`."""
    return sum(state.weeks_spend.get(monday, {}).values())


def _week_overrun(state: _TrackingState, monday: datetime.date) -> float:
    """Amount spent beyond each envelope's budget during the week starting on `monday`."""
    return sum(
        max(0.0, val - state.weeks_budget[monday].get(name, 0.0))
        for name, val in state.weeks_spend.get(monday, {}).items()
    )


def _week_outside_budget(state: _TrackingState, monday: datetime.date) -> float:
    """Amount spent outside any envelope during the week starting on `monday`."""
    return state.weeks_spend.get(monday, {}).get("Hors budget", 0.0)


def _week_axis_label(monday: datetime.date) -> str:
    """Short `dd/mm` axis label of a week."""
    return f"{monday.day:02d}/{monday.month:02d}"


def _spent_this_week_item(state: _TrackingState) -> KpiItem:
    """KPI: spending of the current week with a day-by-day bar visual."""
    days_left = SUNDAY - state.today.weekday()
    more_txt = f"encore {plural(days_left, 'jour')}" if days_left else "dernier jour"
    week_days = [state.week_monday + datetime.timedelta(days=k) for k in range(DAYS_PER_WEEK)]
    by_day = dict.fromkeys(week_days, 0.0)
    for tx, name, effective in state.classified:
        if effective in by_day and not name.endswith(UNLIMITED_SUFFIX):
            by_day[effective] -= tx["montant"]
    return KpiItem(
        label="Dépensé cette semaine",
        value=euros(_week_spent_total(state, state.week_monday)),
        note=f"sur {euros(_week_budget_total(state, state.week_monday))} · {more_txt}",
        icon="agenda",
        tint=DATA_COLORS["duree"],
        visual=BarVisual(
            values=[round(by_day[day], 2) for day in week_days],
            position=state.today.weekday(),
            is_days=True,
            title="Tes dépenses jour par jour, du lundi au dimanche",
            labels=["L", "M", "M", "J", "V", "S", "D"],
            tooltips=[
                f"{date_fr(day)} : {euros(by_day[day])}" if day <= state.today else f"{date_fr(day)} · à venir"
                for day in week_days
            ],
        ),
    )


def _overrun_item(state: _TrackingState, last4: list[datetime.date]) -> KpiItem:
    """KPI: weekly overrun, shown as exceeded envelopes or as a week-by-week bar history."""
    over_visual: PartVisual | BarVisual = (
        PartVisual(
            unit="€",
            segments=[
                PartVisualSegment(_short_env_name(name), round(val, 2), BUDGET_COLORS.get(name, "serie-1"))
                for name, val in state.exceeded
            ],
        )
        if state.exceeded
        else BarVisual(
            values=[round(_week_overrun(state, wk), 2) for wk in last4],
            position=len(last4) - 1,
            labels=[_week_axis_label(wk) for wk in last4],
            title="De trop, semaine par semaine",
            tooltips=[f"Semaine du {date_fr(wk)} : {euros(_week_overrun(state, wk))} de trop" for wk in last4],
        )
    )
    return KpiItem(
        label="Dépassements",
        value=euros(_week_overrun(state, state.week_monday)),
        icon="rk-hausse",
        note=(
            f"au-delà de {plural(len(state.exceeded), 'enveloppe')}" if state.exceeded else "aucune enveloppe dépassée"
        ),
        visual=over_visual,
    )


def _main_envelope_item(state: _TrackingState, last4: list[datetime.date], name: str) -> KpiItem:
    """KPI: the main envelope against its weekly budget, with a 4-week history."""
    from build.health.readings import READING_SUBJECTS_MAP

    this_week = state.weeks_spend.get(state.week_monday, {})
    bp = state.weeks_budget[state.week_monday].get(name, 0.0)
    dp = this_week.get(name, 0.0)
    return KpiItem(
        label=name,
        value=euros(dp),
        note=f"sur {euros(bp)} · " + (f"reste {euros(bp - dp)}" if dp <= bp else f"{euros(dp - bp)} de trop"),
        icon=READING_SUBJECTS_MAP.get(name + ".", ("budget",))[0],
        tint=BUDGET_COLORS.get(name, "serie-1"),
        visual=BarVisual(
            values=[round(state.weeks_spend.get(wk, {}).get(name, 0.0), 2) for wk in last4],
            position=len(last4) - 1,
            title=f"{name}, semaine par semaine",
            thresholds=[round(state.weeks_budget[wk].get(name, 0.0), 2) for wk in last4],
            labels=[_week_axis_label(wk) for wk in last4],
            tooltips=[
                f"Semaine du {date_fr(wk)} : {euros(state.weeks_spend.get(wk, {}).get(name, 0.0))} "
                f"sur {euros(state.weeks_budget[wk].get(name, 0.0))}"
                for wk in last4
            ],
        ),
    )


def _outside_budget_item(state: _TrackingState, last4: list[datetime.date]) -> KpiItem:
    """KPI: spending without envelope, as a top-3 ranking or a week-by-week bar history."""
    this_week = state.weeks_spend.get(state.week_monday, {})
    outside_week = sorted(
        (tx for tx, eff in state.outside if _monday_of(eff) == state.week_monday), key=lambda tx: tx["montant"]
    )
    outside_visual: RankingVisual | BarVisual = (
        RankingVisual(
            unit="€",
            items=[
                RankingItem(
                    *display_name_of(tx["libelle"], state.logos.get(merchant_key(tx["libelle"]))),
                    value=round(-tx["montant"]),
                    raw_label=tx["libelle"],
                )
                for tx in outside_week[:MAX_OUTSIDE_WEEK_SHOWN]
            ],
        )
        if outside_week
        else BarVisual(
            values=[round(_week_outside_budget(state, wk), 2) for wk in last4],
            position=len(last4) - 1,
            labels=[_week_axis_label(wk) for wk in last4],
            title="Hors budget, semaine par semaine",
            tooltips=[f"Semaine du {date_fr(wk)} : {euros(_week_outside_budget(state, wk))}" for wk in last4],
        )
    )
    return KpiItem(
        label="Hors budget",
        value=euros(this_week.get("Hors budget", 0.0)),
        note=(
            f"{plural(len(outside_week), 'dépense')} sans enveloppe"
            if outside_week
            else "rien sans enveloppe cette semaine"
        ),
        icon="euro",
        tint=BUDGET_COLORS["Hors budget"],
        visual=outside_visual,
    )


def _build_weekly_kpi_strip(state: _TrackingState) -> KpiBlock:
    """Build the 4-card weekly budget KPI strip using typed visual models."""
    last4 = state.weeks_list[-RECENT_WEEKS_WINDOW:]
    items = [_spent_this_week_item(state), _overrun_item(state, last4)]
    if state.main_envelope:
        items.append(_main_envelope_item(state, last4, state.main_envelope["nom"]))
    items.append(_outside_budget_item(state, last4))
    return KpiBlock(items=items, hide_in_section=True)
