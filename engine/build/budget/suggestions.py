"""Budget settings a new installation has not chosen yet, worked out from what its bank gave.

Nobody types their rent and seven monthly amounts before seeing a first page. What carries `propose` in the settings
is therefore worked out again at every build: the monthly amount of an envelope from the usual spending, the fixed
charges from the debits that come back every month. A value the person sets loses the mark and is never touched again;
settings without any mark (the owner's) are left alone.
"""

from __future__ import annotations

import datetime
import math
import re
from dataclasses import dataclass, field
from typing import Any

from build.budget.bank import (
    MONTHLY_GAP_MAX_DAYS,
    assign_budget_category,
    display_name_of,
    merchant_key,
    monthly_recurrence_since,
)

SUGGESTED = "propose"  # the mark, in the settings, of a value nobody chose
DAYS_PER_MONTH = 365.25 / 12
AMOUNT_STEP_EUR = 10  # a suggested envelope is a round amount
HOUSING_GROUP = "Logement"
HOUSING_WORDS = re.compile(r"logement|loyer|immobilier|[ée]lectricit|[ée]nergie|\bgaz\b|\beau\b|habitation", re.I)
SERVICES_GROUP = "Abonnements et services"


@dataclass(slots=True)
class BudgetSuggestion:
    """What the history of the bank says of someone's budget."""

    since: str  # first day of the spending followed
    amounts: dict[str, int] = field(default_factory=dict)  # envelope -> euros a month
    charges: list[dict[str, Any]] | None = None  # None: the person has their own

    def apply(self, budget: dict[str, Any]) -> bool:
        """Write the suggestion in budget settings (`finances.budget`); whether they changed."""
        tracking = budget["suivi"]
        before = (tracking.get("depuis"), [env.get("mois") for env in tracking["enveloppes"]], budget.get("postes"))
        tracking["depuis"] = tracking.get("depuis") or self.since
        for envelope in tracking["enveloppes"]:
            if envelope.get(SUGGESTED) and envelope["nom"] in self.amounts:
                envelope["mois"] = self.amounts[envelope["nom"]]
        if self.charges is not None:
            budget["postes"] = self.charges
        return before != (tracking["depuis"], [env.get("mois") for env in tracking["enveloppes"]], budget.get("postes"))


def has_suggestions(budget: dict[str, Any]) -> bool:
    """Whether part of these budget settings is still to be worked out."""
    return any(envelope.get(SUGGESTED) for envelope in (budget.get("suivi") or {}).get("enveloppes") or [])


def _charge_group(kind: str, target: Any, category: str, label: str) -> str:
    """The budget category of a charge: housing by its words, else its envelope, else the services."""
    if HOUSING_WORDS.search(f"{category} {label}"):
        return HOUSING_GROUP
    return str(target) if kind == "enveloppe" else SERVICES_GROUP


def _monthly_charge(
    debits: list[dict[str, Any]], tracking: dict[str, Any], today: datetime.date
) -> dict[str, Any] | None:
    """The fixed charge behind the debits of one merchant (oldest first), None when they are ordinary spending.

    Every debit must belong to the monthly series: a bakery visited each week may charge the same amount twice a
    month apart, a landlord only comes once.
    """
    last = debits[-1]
    last_day = datetime.date.fromisoformat(last["date"])
    recurrence = monthly_recurrence_since(last, debits, datetime.date.fromisoformat(debits[0]["date"]))
    if recurrence is None or recurrence["fois"] != len(debits) or (today - last_day).days > MONTHLY_GAP_MAX_DAYS:
        return None
    kind, target = assign_budget_category(last, tracking, [])
    if kind not in ("enveloppe", "hors"):
        return None
    name, _ = display_name_of(last["libelle"])
    return {
        "groupe": _charge_group(kind, target, last.get("categorie") or "", last["libelle"]),
        "libelle": name,
        "montant": round(-last["montant"], 2),
        "jour": last_day.day,
        "organisme": name,
        "bankin": [merchant_key(last["libelle"])],
        SUGGESTED: True,
    }


def _suggested_charges(
    movements: list[dict[str, Any]], budget: dict[str, Any], today: datetime.date
) -> list[dict[str, Any]] | None:
    """The charges found in the history, None when the person's settings hold some of their own."""
    known: list[dict[str, Any]] = budget.get("postes") or []
    if any(not charge.get(SUGGESTED) for charge in known):
        return None
    left_out = {charge["libelle"] for charge in known if charge.get("hors_total")}
    by_merchant: dict[str, list[dict[str, Any]]] = {}
    for movement in sorted(movements, key=lambda entry: entry["date"]):
        if movement["montant"] < 0:
            by_merchant.setdefault(merchant_key(movement["libelle"]), []).append(movement)
    found = [_monthly_charge(debits, budget["suivi"], today) for debits in by_merchant.values()]
    charges = sorted((charge for charge in found if charge), key=lambda charge: -charge["montant"])
    return [{**charge, "hors_total": True} if charge["libelle"] in left_out else charge for charge in charges]


def suggest(movements: list[dict[str, Any]], budget: dict[str, Any], today: datetime.date) -> BudgetSuggestion | None:
    """What the history says of the settings still marked `propose`, None while the bank gave nothing."""
    if not movements:
        return None
    first_day = datetime.date.fromisoformat(min(movement["date"] for movement in movements))
    charges = _suggested_charges(movements, budget, today)
    fixed_items = budget.get("postes") or [] if charges is None else charges
    # under a month of history, what was spent so far is the best guess of a month
    months = max(1.0, ((today - first_day).days + 1) / DAYS_PER_MONTH)
    spent: dict[str, float] = {}
    for movement in movements:
        kind, target = assign_budget_category(movement, budget["suivi"], fixed_items)
        if kind == "enveloppe":
            spent[target] = spent.get(target, 0.0) - movement["montant"]
    return BudgetSuggestion(
        since=first_day.replace(day=1).isoformat(),
        amounts={
            envelope["nom"]: math.ceil(max(0.0, spent.get(envelope["nom"], 0.0)) / months / AMOUNT_STEP_EUR)
            * AMOUNT_STEP_EUR
            for envelope in budget["suivi"]["enveloppes"]
            if envelope.get(SUGGESTED)
        },
        charges=charges,
    )
