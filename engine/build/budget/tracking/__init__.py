"""Weekly & monthly Bankin' expense tracking against configured budget envelopes.

This module keeps the store readers and writers (the tests patch `ROOT` and `recognized_merchants` here) and the
assembly of the tab; the tracking state lives in `build/budget/tracking/state.py`, the weekly KPI strip in `week.py`
and the other blocks in `views.py`. `is_debited_in` is re-exported for `build.budget.finances`.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

from build.budget.bank import (
    assign_budget_category,
    merchant_key,
    months_per_invoice,
    recognized_merchants,
)
from build.budget.tracking.month import last_full_month, month_cash_flow, month_savings_item
from build.budget.tracking.refunds import (
    HEALTH_ENVELOPE_NAMES,
    build_refunds_point,
    build_refunds_table,
    health_match,
    load_refund_marks,
    refund_statuses,
)
from build.budget.tracking.state import (
    UNLIMITED_SUFFIX,
    _effective_date,
    _envelope_budget,
    _monday_of,
    _TrackingState,
    is_debited_in,
)
from build.budget.tracking.views import (
    OVERRUN_EPSILON_EUR,
    _build_bankin_budget_block,
    _build_debit_diff_point,
    _build_envelopes_section,
    _build_outside_month_point,
    _build_week_summary_point,
    _build_weeks_vs_budget_block,
    _operation_of,
)
from build.budget.tracking.week import (
    _build_weekly_kpi_strip,
)
from build.context import CONFIG, DAY_DATA, INCIDENTS, ROOT
from build.formatters import (
    DAYS_PER_WEEK,
    MONTH_NAMES,
    MONTHS_PER_YEAR,
    SUNDAY,
)
from build.store_incidents import report_store_failure
from core.models import AnalysisPoint, KpiItem, NoteBlock, TableBlock, serialize
from core.owner import owner
from core.paths import store_path

__all__ = ["is_debited_in", "month_savings_kpi", "track_expenses"]


def _load_expense_inputs(
    since_iso: str, today_iso: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], set[str], dict[str, str], dict[str, Any]]:
    """Load Bankin' history, hidden IDs, deferrals, and brand logos from disk."""
    try:
        movements = list(
            json.loads(store_path("banque-historique.json", root=ROOT).read_text(encoding="utf-8"))[
                "mouvements"
            ].values()
        )
    except FileNotFoundError:
        movements = []
    except (OSError, ValueError, KeyError) as error:
        report_store_failure(INCIDENTS, "budget", "banque-historique.json", "Suivi des dépenses", error)
        movements = []
    movements = [tx for tx in movements if since_iso <= tx["date"] <= today_iso]
    try:
        hidden = set(json.loads(store_path("depenses-masquees.json", root=ROOT).read_text(encoding="utf-8")))
    except FileNotFoundError:
        hidden = set()
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "budget", "depenses-masquees.json", "Suivi des dépenses", error)
        hidden = set()
    try:
        reports = json.loads(store_path("depenses-reports.json", root=ROOT).read_text(encoding="utf-8"))
    except FileNotFoundError:
        reports = {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "budget", "depenses-reports.json", "Suivi des dépenses", error)
        reports = {}
    try:
        logos = json.loads(store_path("enseignes-logos.json", root=ROOT).read_text(encoding="utf-8"))
    except FileNotFoundError:
        logos = {}
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "budget", "enseignes-logos.json", "Suivi des dépenses", error)
        logos = {}
    return movements, [tx for tx in movements if tx.get("id") not in hidden], hidden, reports, logos


def _write_unknown_merchants(
    classified: list[tuple[dict[str, Any], str, datetime.date]], logos: dict[str, Any]
) -> None:
    """Write the merchants no rule recognizes to `enseignes-a-trouver.json` so logos can be found."""
    rules = recognized_merchants()
    unknowns = {
        merchant_key(row[0]["libelle"]): row[0]["libelle"]
        for row in classified
        if not any(rule.search(row[0]["libelle"].lower()) for rule in rules)
    }
    payload = [
        {"cle": key, "libelle": label, **({"domaine": logos[key]} if isinstance(logos.get(key), str) else {})}
        for key, label in sorted(unknowns.items())
        if key not in logos or isinstance(logos[key], str)
    ]
    store_path("enseignes-a-trouver.json", root=ROOT, ensure=True).write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def _classify_expenses(
    movements: list[dict[str, Any]],
    tracking_cfg: dict[str, Any],
    fixed_items: list[dict[str, Any]],
    today: datetime.date,
    free_envs: set[str],
    deferrals: dict[Any, str],
) -> tuple[
    dict[datetime.date, dict[str, float]],
    list[tuple[dict[str, Any], datetime.date]],
    list[tuple[dict[str, Any], str, datetime.date]],
    dict[tuple[str, str], float],
]:
    """Sort movements into weekly envelope totals, outside-budget spending, classified rows and recurring bills."""
    weeks: dict[datetime.date, dict[str, float]] = {}
    outside: list[tuple[dict[str, Any], datetime.date]] = []
    classified: list[tuple[dict[str, Any], str, datetime.date]] = []
    recurring: dict[tuple[str, str], float] = {}
    for tx in sorted(movements, key=lambda entry: entry["date"]):
        kind, target = assign_budget_category(tx, tracking_cfg, fixed_items)
        day = datetime.date.fromisoformat(tx["date"])
        if kind == "poste":
            months_n = months_per_invoice(target)
            if 0 <= (today.year - day.year) * MONTHS_PER_YEAR + today.month - day.month < months_n:
                key = (target["groupe"], target["libelle"])
                recurring[key] = recurring.get(key, 0.0) - tx["montant"] / months_n
            continue
        if kind == "exclu":
            continue
        name = target or "Hors budget"
        effective = _effective_date(tx, deferrals)
        if name in free_envs:
            classified.append((tx, name + UNLIMITED_SUFFIX, effective))
            continue
        week_totals = weeks.setdefault(_monday_of(effective), {})
        week_totals[name] = week_totals.get(name, 0.0) - tx["montant"]
        classified.append((tx, name, effective))
        if kind == "hors":
            outside.append((tx, effective))
    return weeks, outside, classified, recurring


def _tracking_not_started_note(since: datetime.date) -> list[dict[str, Any]]:
    """Serialized placeholder note shown before the tracking start date."""
    day_label = f"{since.day}{'er' if since.day == 1 else ''} {MONTH_NAMES[since.month - 1]}"
    return serialize(
        [
            NoteBlock(
                f"Suivi des dépenses réelles à partir du {day_label} : chaque dépense de plus de 1 € "
                f"signalée par {owner().banks.reporter} est rangée dans une enveloppe, et la page montre semaine "
                "par semaine ce qui dépasse."
            )
        ]
    )


def _build_tracking_state(
    budget_cfg: dict[str, Any], tracking_cfg: dict[str, Any], today: datetime.date, since: datetime.date
) -> _TrackingState:
    """Load movements, classify them into envelopes and assemble the shared tracking state."""
    all_mvts, active_mvts, hidden, deferrals, logos = _load_expense_inputs(tracking_cfg["depuis"], DAY_DATA["date"])
    envelopes = [env for env in tracking_cfg.get("enveloppes", []) if not env.get("sans_limite")]
    free_envs = {env["nom"] for env in tracking_cfg.get("enveloppes", []) if env.get("sans_limite")}
    fixed_items = budget_cfg.get("postes", [])

    weeks_spend, outside, classified, recurring = _classify_expenses(
        active_mvts, tracking_cfg, fixed_items, today, free_envs, deferrals
    )
    _write_unknown_merchants(classified, logos)

    week_monday = _monday_of(today)
    weeks_list = [
        _monday_of(since) + datetime.timedelta(weeks=k)
        for k in range((week_monday - _monday_of(since)).days // DAYS_PER_WEEK + 1)
    ]
    weeks_budget = {
        wk: {env["nom"]: _envelope_budget(env, wk, wk + datetime.timedelta(days=SUNDAY), since) for env in envelopes}
        for wk in weeks_list
    }
    this_week = weeks_spend.get(week_monday, {})
    exceeded = sorted(
        (
            (name, val - weeks_budget[week_monday].get(name, 0.0))
            for name, val in this_week.items()
            if val - weeks_budget[week_monday].get(name, 0.0) > OVERRUN_EPSILON_EUR
        ),
        key=lambda kv: -kv[1],
    )
    state = _TrackingState(
        today=today,
        week_monday=week_monday,
        since=since,
        tracking_cfg=tracking_cfg,
        fixed_items=fixed_items,
        envelopes=envelopes,
        free_envelopes=free_envs,
        all_movements=all_mvts,
        hidden_ids=hidden,
        deferrals=deferrals,
        logos=logos,
        weeks_list=weeks_list,
        weeks_spend=weeks_spend,
        weeks_budget=weeks_budget,
        classified=classified,
        outside=outside,
        recurring=recurring,
        exceeded=exceeded,
        main_envelope=max(envelopes, key=lambda env: env.get("mois", 0), default=None),
    )
    state.refund_match = health_match(classified, load_refund_marks())
    state.refund_statuses = refund_statuses(state.refund_match, today)
    return state


def _health_refunds(state: _TrackingState) -> tuple[TableBlock | None, AnalysisPoint | None]:
    """The « Remboursements santé » table and its reading point; each row opens the care's expense sheet."""
    if state.refund_match is None:
        return None, None
    operations = {
        tx.get("id") or "": _operation_of(
            state, tx, kind="enveloppe", category=name.removesuffix(UNLIMITED_SUFFIX), effective=effective
        )
        for tx, name, effective in state.classified
        if name in HEALTH_ENVELOPE_NAMES and tx["montant"] < 0
    }
    return (
        build_refunds_table(state.refund_match, state.refund_statuses, state.today, operations),
        build_refunds_point(state.refund_match, state.refund_statuses),
    )


def _is_tracked(tracking_cfg: dict[str, Any] | None) -> bool:
    """Whether spending is followed: the settings hold the envelopes from the start, the first day comes later."""
    return bool(tracking_cfg and tracking_cfg.get("depuis"))


def month_savings_kpi() -> KpiItem | None:
    """Last month's savings cell (income minus spending on the bank accounts), None without expense tracking."""
    budget_cfg = CONFIG["finances"].get("budget", {})
    tracking_cfg = budget_cfg.get("suivi")
    if not _is_tracked(tracking_cfg):
        return None
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    period = last_full_month(today)
    # the whole history: a debit of an earlier month may be deferred into the one counted
    _, active_mvts, _, deferrals, _ = _load_expense_inputs("", DAY_DATA["date"])
    flow = month_cash_flow(active_mvts, tracking_cfg, budget_cfg.get("postes", []), period, deferrals)
    return month_savings_item(flow, period)


def track_expenses() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Track real Bankin' expenses against weekly/monthly envelopes. Returns `(blocks, points)`."""
    budget_cfg = CONFIG["finances"].get("budget", {})
    tracking_cfg = budget_cfg.get("suivi")
    if not _is_tracked(tracking_cfg):
        return [], []
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    since = datetime.date.fromisoformat(tracking_cfg["depuis"])
    if today < since:
        return _tracking_not_started_note(since), []

    state = _build_tracking_state(budget_cfg, tracking_cfg, today, since)

    blocks: list[Any] = [_build_weekly_kpi_strip(state)]
    points: list[AnalysisPoint] = [_build_week_summary_point(state)]
    env_block, env_point = _build_envelopes_section(state)
    if env_point:
        points.append(env_point)
    blocks.extend([env_block, _build_bankin_budget_block(state)])
    if len(state.weeks_list) > 1:
        blocks.append(_build_weeks_vs_budget_block(state))
    refunds_table, refunds_point = _health_refunds(state)
    if refunds_table:
        blocks.append(refunds_table)
    if refunds_point:
        points.append(refunds_point)
    outside_point = _build_outside_month_point(state)
    if outside_point:
        points.append(outside_point)
    debit_point = _build_debit_diff_point(state)
    if debit_point:
        points.append(debit_point)
    return serialize(blocks), serialize(points)
