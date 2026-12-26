"""Last month's savings: what came in minus what went out on the bank accounts over the last complete month.

The last complete month, since the month under way only holds a few days. Every Bankin' movement counts, taxes and
URSSAF included, except the moves between the owner's accounts and to savings, which are neither income nor spending. A
debit deferred to another month counts in that month, as in the rest of the expense tracking. A refund of care lowers
the spending instead of adding income. Pure functions: the caller loads the movements.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from build.budget.bank import assign_budget_category
from build.budget.tracking.state import _effective_date, _month_start
from build.formatters import MONTH_NAMES, PERCENT, euros
from core.budget_models import GaugeVisual
from core.models import KpiItem

# Exclusion motifs (`finances.budget.suivi.exclure` of the configuration) that move money between own accounts.
INTERNAL_MOTIFS = frozenset({"virement entre tes comptes", "épargne"})
# Colour of the savings, in the Budget band and on the home banner.
SAVINGS_COLOR = "rk-vert"
SAVINGS_LABEL = "Épargne du mois dernier"
MINUS = "\u2212"  # typographic minus of a negative amount


@dataclass(frozen=True, slots=True)
class MonthPeriod:
    """A calendar month, from its first to its last day."""

    start: datetime.date
    end: datetime.date

    @property
    def name(self) -> str:
        """The month's French name ('novembre')."""
        return MONTH_NAMES[self.start.month - 1]

    @property
    def of_name(self) -> str:
        """'de novembre', elided before a vowel: « d'avril », « d'août », « d'octobre »."""
        return ("d'" if self.name[0] in "aeiouéâ" else "de ") + self.name


@dataclass(frozen=True, slots=True)
class MonthCashFlow:
    """Money in and money out of a month, both as positive euro amounts."""

    income: float
    spending: float

    @property
    def savings(self) -> float:
        """What is left: income minus spending (negative when more went out than came in)."""
        return self.income - self.spending

    @property
    def savings_rate(self) -> float | None:
        """Share of the income kept, in percent; None when nothing came in."""
        return self.savings / self.income * PERCENT if self.income > 0 else None


def last_full_month(today: datetime.date) -> MonthPeriod:
    """The last complete month before `today` (November on 3 December, December on 1 January)."""
    end = _month_start(today) - datetime.timedelta(days=1)
    return MonthPeriod(start=_month_start(end), end=end)


def _counts_on(tx: dict[str, Any], deferrals: dict[Any, str]) -> datetime.date:
    """The day a movement counts for: a debit may be deferred to a later month, a credit never is."""
    if tx["montant"] < 0:
        return _effective_date(tx, deferrals)
    return datetime.date.fromisoformat(tx["date"])


def month_cash_flow(
    movements: list[dict[str, Any]],
    tracking_cfg: dict[str, Any],
    fixed_items: list[dict[str, Any]],
    period: MonthPeriod,
    deferrals: dict[Any, str],
) -> MonthCashFlow:
    """Sum the credits and debits that count in `period`, leaving out the moves between own accounts."""
    income = spending = 0.0
    for tx in movements:
        if tx.get("montant") is None or not period.start <= _counts_on(tx, deferrals) <= period.end:
            continue
        kind, target = assign_budget_category(tx, tracking_cfg, fixed_items)
        if kind == "exclu" and target in INTERNAL_MOTIFS:
            continue
        if tx["montant"] > 0 and kind != "remboursement":
            income += tx["montant"]
        else:
            spending -= tx["montant"]
    return MonthCashFlow(income=income, spending=spending)


def _signed_euros(amount: float) -> str:
    """Round euros with a typographic minus when negative ('\u2212340 €')."""
    return euros(round(amount)).replace("-", MINUS)


def month_savings_item(flow: MonthCashFlow, period: MonthPeriod) -> KpiItem:
    """The KPI cell of a month's savings: the amount, income and spending in the note, a green gauge of the share of
    the income kept, named after the month (empty when nothing came in or when more went out)."""
    rate = flow.savings_rate
    gauge = GaugeVisual(
        percent=round(min(PERCENT, max(0.0, rate)), 1) if rate is not None else 0.0,
        right=f"{rate:.0f} %".replace("-", MINUS) if rate is not None else "",
        left=f"des recettes {period.of_name}" if rate is not None else f"aucune recette en {period.name}",
    )
    return KpiItem(
        SAVINGS_LABEL,
        _signed_euros(flow.savings),
        f"{euros(round(flow.income))} de recettes, {euros(round(flow.spending))} de dépenses",
        tint=SAVINGS_COLOR,
        visual=gauge,
    )
