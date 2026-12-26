"""The tracking state shared by the Budget sections, with its date, amount and deferral helpers.

`build.budget.tracking` re-exports `is_debited_in`, which `build.budget.finances` reads there.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from typing import Any

from build.budget.models import DeferralChoices
from build.budget.refunds import RefundMatch
from build.formatters import (
    DAYS_PER_WEEK,
    DAYS_TO_NEXT_MONTH,
    ISO_MONTH_LENGTH,
    ISO_MONTH_SLICE,
    ISO_YEAR_LENGTH,
    MONTH_ABBREVIATIONS,
    MONTHS_PER_YEAR,
)
from core.budget_models import RefundStatus

DEFERRAL_MONTH_CHOICES = 7
UNLIMITED_SUFFIX = " (sans limite)"


@dataclass(slots=True)
class _TrackingState:
    """Shared tracking data assembled once per build and passed to each Budget section builder."""

    today: datetime.date
    week_monday: datetime.date
    since: datetime.date
    tracking_cfg: dict[str, Any]
    fixed_items: list[dict[str, Any]]
    envelopes: list[dict[str, Any]]
    free_envelopes: set[str]
    all_movements: list[dict[str, Any]]
    hidden_ids: set[str]
    deferrals: dict[Any, str]
    logos: dict[str, Any]
    weeks_list: list[datetime.date]
    weeks_spend: dict[datetime.date, dict[str, float]]
    weeks_budget: dict[datetime.date, dict[str, float]]
    classified: list[tuple[dict[str, Any], str, datetime.date]]
    outside: list[tuple[dict[str, Any], datetime.date]]
    recurring: dict[tuple[str, str], float]
    exceeded: list[tuple[str, float]]
    main_envelope: dict[str, Any] | None
    refund_match: RefundMatch | None = None
    refund_statuses: dict[str, RefundStatus] = field(default_factory=dict)


def is_debited_in(item: dict[str, Any], month: int) -> bool:
    """Return True if a recurring budget item is debited in `month` (1-12)."""
    return not item.get("mois") or month in item["mois"]


def _days_in_month(day: datetime.date) -> int:
    """Number of days in the month of `day`."""
    return (
        (day.replace(day=1) + datetime.timedelta(days=DAYS_TO_NEXT_MONTH)).replace(day=1) - datetime.timedelta(days=1)
    ).day


def _monday_of(day: datetime.date) -> datetime.date:
    """Monday of the ISO week containing `day`."""
    return day - datetime.timedelta(days=day.weekday())


def _month_start(day: datetime.date) -> datetime.date:
    """First day of the month of `day`."""
    return datetime.date(day.year, day.month, 1)


def _short_date(day: datetime.date) -> str:
    """Format a date as '24 nov.' (day and French abbreviated month)."""
    return f"{day.day} {MONTH_ABBREVIATIONS[day.month - 1]}"


def _eur2(value: float) -> str:
    """Format an amount in euros with two decimals, French spacing and decimal comma."""
    return f"{value:,.2f} €".replace(",", " ").replace(".", ",")


def _short_env_name(name: str) -> str:
    """Envelope name cut before ' et ' (shortened label for chart segments)."""
    return name.split(" et ")[0]


def _effective_date(tx: dict[str, Any], deferrals: dict[Any, str]) -> datetime.date:
    """Date a movement counts for: its own date, or the first Monday of its deferral month."""
    month_str = deferrals.get(tx.get("id"))
    if not month_str or month_str <= tx["date"][:ISO_MONTH_LENGTH]:
        return datetime.date.fromisoformat(tx["date"])
    first = datetime.date.fromisoformat(month_str + "-01")
    return first + datetime.timedelta(days=(DAYS_PER_WEEK - first.weekday()) % DAYS_PER_WEEK)


def _month_choices(tx: dict[str, Any], deferrals: dict[Any, str]) -> dict[str, Any]:
    """Month options offered to defer a movement to a later month."""
    year, month = int(tx["date"][:ISO_YEAR_LENGTH]), int(tx["date"][ISO_MONTH_SLICE])
    months = [
        (year + (month - 1 + k) // MONTHS_PER_YEAR, (month - 1 + k) % MONTHS_PER_YEAR + 1)
        for k in range(DEFERRAL_MONTH_CHOICES)
    ]
    return DeferralChoices(
        movement_id=tx.get("id"),
        month=deferrals.get(tx.get("id")) or tx["date"][:ISO_MONTH_LENGTH],
        options=[[f"{y}-{n:02d}", MONTH_ABBREVIATIONS[n - 1] + ("" if y == year else f" {y}")] for y, n in months],
    ).to_dict()


def _envelope_budget(env: dict[str, Any], d0: datetime.date, d1: datetime.date, since: datetime.date) -> float:
    """Pro-rata envelope budget between `d0` and `d1` (inclusive), skipping days before `since`."""
    return sum(
        env["mois"] / _days_in_month(day)
        for day in (d0 + datetime.timedelta(days=k) for k in range((d1 - d0).days + 1))
        if day >= since
    )
