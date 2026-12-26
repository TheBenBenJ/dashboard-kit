"""Typed wire shapes of the loan builders of the Patrimoine screen: the amortization schedule of a loan."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class AmortizationRow:
    """One month of an amortization schedule, amounts in euros rounded to the cent."""

    month: int
    start_balance: float
    payment: float
    principal: float
    interest: float
    end_balance: float

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "mois": self.month,
            "debut": self.start_balance,
            "mensualite": self.payment,
            "capital": self.principal,
            "interets": self.interest,
            "fin": self.end_balance,
        }


@dataclass(slots=True)
class AmortizationSchedule:
    """The monthly schedule of a constant-payment loan, with its optional deferred phase."""

    payment: float | None
    deferred_payment: float | None
    rows: list[AmortizationRow]
    total_interest: float
    total_paid: float

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, rows included."""
        return {
            "mensualite": self.payment,
            "mensualite1": self.deferred_payment,
            "echeances": [row.to_dict() for row in self.rows],
            "interets": self.total_interest,
            "total": self.total_paid,
        }
