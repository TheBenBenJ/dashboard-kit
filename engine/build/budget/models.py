"""Typed shapes of the bank movements read by the budget builders (`build.budget.bank`, `build.budget.tracking`).

The keys stay French: `MonthlyRecurrence` and `DeferralChoices` are wire shapes read by `src/js`, and
`ParsedBankMovement` mirrors one row of `banque-mouvements.json` so the budget code reads both the same way. Each
`to_dict()` writes the keys in the order the former hand-built dicts did, so `brief-data.json` stays byte for byte
the same.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class MonthlyRecurrence:
    """A debit seen every month: how many times in a row, and since when (None when older than the history).

    Wire keys in order: fois, depuis.
    """

    times: int
    since: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"fois": self.times, "depuis": self.since}


@dataclass(slots=True)
class ParsedBankMovement:
    """A movement of the brief that `banque-mouvements.json` does not hold, rebuilt from its formatted fields.

    Keys in order, as in `banque-mouvements.json`: libelle, categorie, compte, banque, montant, date (ISO, or None
    when the short date cannot be read).
    """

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
    """The months a movement can be deferred to, and the one it counts in today.

    Wire keys in order: id, mois (`YYYY-MM`), options (`[YYYY-MM, label]` pairs, the year in the label only when it
    differs from the movement's).
    """

    movement_id: Any
    month: str
    options: list[list[str]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"id": self.movement_id, "mois": self.month, "options": self.options}
