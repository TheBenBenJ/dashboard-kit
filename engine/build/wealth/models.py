"""Typed wire shapes of the loan builders of the Patrimoine screen: the amortization schedule of a loan.

Wire keys stay French because `src/js` and the loan builders read them; the attributes are English. Each `to_dict()`
writes the keys in the order the former hand-built dicts did, so `brief-data.json` stays byte for byte the same.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class AmortizationRow:
    """One month of an amortization schedule, amounts in euros rounded to the cent.

    Wire keys in order: mois, debut, mensualite, capital, interets, fin.
    """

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
    """The monthly schedule of a constant-payment loan, with its optional deferred phase.

    Wire keys in order: mensualite (after the deferred phase), mensualite1 (during it, or None), echeances,
    interets, total (sums over the rows, rounded to the cent).
    """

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
