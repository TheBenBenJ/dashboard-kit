"""What a loan costs month after month, from what its offer says: amount, rate, duration, first payment."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

YEAR_MONTHS = 12
MOST_MONTHS = 600


@dataclass(frozen=True, slots=True)
class Payment:
    """One month: what is paid, what of it is interest, and what is left afterwards."""

    paid: float
    interest: float
    left: float

    @property
    def principal(self) -> float:
        """What of it repays the loan."""
        return round(self.paid - self.interest, 2)


@dataclass(frozen=True, slots=True)
class Loan:
    """A loan repaid by constant payments; `deferred` months of interest alone, `last` a bigger sum due at the end."""

    amount: float
    rate: float
    months: int
    start: date
    deferred: int = 0
    last: float = 0
    payments: tuple[Payment, ...] = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "payments", tuple(_payments(self)))

    def day_of(self, rank: int) -> date:
        """The day of a payment, the first one being 0. The end of a short month stands for a day it does not have."""
        month = self.start.month - 1 + rank
        return _day(self.start.year + month // YEAR_MONTHS, month % YEAR_MONTHS + 1, self.start.day)

    def paid_on(self, today: date) -> int:
        """How many payments are behind."""
        months = (today.year - self.start.year) * YEAR_MONTHS + today.month - self.start.month
        done = months + (self.day_of(months) <= today) if months >= 0 else 0
        return min(max(done, 0), len(self.payments))

    def left_on(self, today: date) -> float:
        """What is still to be repaid."""
        done = self.paid_on(today)
        return self.payments[done - 1].left if done else self.amount


def _day(year: int, month: int, day: int) -> date:
    for wanted in (day, 30, 29, 28):
        try:
            return date(year, month, wanted)
        except ValueError:
            continue
    raise ValueError("a month has 28 days at least")


def _payments(loan: Loan) -> list[Payment]:
    """The whole schedule, rounded to the cent as a bank does; the last payment takes what the rounding left."""
    rate = loan.rate / 100 / YEAR_MONTHS
    repaid = loan.months - loan.deferred
    left, found = loan.amount, []
    # The part repaid each month brings the balance to `last`, not to zero.
    if rate:
        grown = (1 + rate) ** repaid
        constant = round((loan.amount * grown - loan.last) * rate / (grown - 1), 2)
    else:
        constant = round((loan.amount - loan.last) / repaid, 2)
    for month in range(1, loan.months + 1):
        interest = round(left * rate, 2)
        principal = 0.0 if month <= loan.deferred else min(round(constant - interest, 2), left)
        if month == loan.months:
            principal = left
        left = round(left - principal, 2)
        found.append(Payment(round(principal + interest, 2), interest, left))
    return found
