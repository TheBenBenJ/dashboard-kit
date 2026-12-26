"""Typed shapes of the bank movements read by the budget builders (`build.budget.bank`, `build.budget.tracking`)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class MonthlyRecurrence:
    """A debit seen every month: how many times in a row, and since when (None when older than the history)."""

    times: int
    since: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"fois": self.times, "depuis": self.since}


@dataclass(slots=True)
class ParsedBankMovement:
    """A movement of the brief that `banque-mouvements.json` does not hold, rebuilt from its formatted fields."""

    label: str
    category: str
    account: str
    bank: str
    amount: Any
    date: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the dict shape of a stored bank movement."""
        return {
            "libelle": self.label,
            "categorie": self.category,
            "compte": self.account,
            "banque": self.bank,
            "montant": self.amount,
            "date": self.date,
        }


@dataclass(slots=True)
class DeferralChoices:
    """The months a movement can be deferred to, and the one it counts in today."""

    movement_id: Any
    month: str
    options: list[list[str]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"id": self.movement_id, "mois": self.month, "options": self.options}
