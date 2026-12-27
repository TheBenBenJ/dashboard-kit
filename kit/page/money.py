"""« Budget »: the spending against the budgets the person set, the operations, and the balances.

Each category of the bank is an envelope: it has no limit until the person gives it one. An operation counts on its
day, or on the first Monday of the month the person moved it to.
"""

from __future__ import annotations

import re
from calendar import monthrange
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

from kit.page.blocks import Figure, Point, Reading, Wire
from kit.page.choices import Choices
from kit.page.french import MONTHS, capital, euros, short_day
from kit.page.merchants import merchant_key, merchant_name
from kit.page.today import WEEK_DAYS, monday
from kit.wording import counted

UNSORTED, OTHER_INCOME = "Sans catégorie", "Autres rentrées"
MONTHS_SHOWN = 4
TRANSFER_DAYS = 3  # between the two sides of a transfer from one account to the other
MOVEMENTS_SHOWN = 12  # the whole month is in the categories
KINDS = {"current": "Courant", "savings": "Épargne", "debt": "Dette"}
COLOURS = (
    (re.compile(r"aliment|courses|restau", re.I), "cat-4"),
    (re.compile(r"logement|maison|loyer", re.I), "serie-3"),
    (re.compile(r"transport|voyage|auto|carburant", re.I), "cat-2"),
    (re.compile(r"abonnement|t[ée]l[ée]ph|internet", re.I), "cat-1"),
    (re.compile(r"sant[ée]|bien-être", re.I), "marche"),
    (re.compile(r"sortie|loisir", re.I), "rk-c-indigo"),
    (re.compile(r"shopping|achat", re.I), "rk-rose"),
)
OTHER_COLOURS = ("serie-1", "cat-1", "cat-2", "cat-4", "serie-3", "marche", "rk-rose", "rk-c-indigo")


@dataclass(frozen=True, slots=True)
class Operation:
    """One operation with the person's choices applied; `day` is the one it counts for."""

    id: str
    day: date
    bank_day: date
    label: str
    amount: float
    category: str
    account: str
    is_hidden: bool = False
    is_transfer: bool = False  # between two accounts of the person

    @property
    def spent(self) -> float:
        """What it takes from the budget."""
        return 0.0 if self.is_hidden or self.is_transfer or self.amount > 0 else -self.amount

    def to_wire(self, day_number: int) -> Wire:
        """The line of the budget sheets."""
        moved = {"od": f"{self.bank_day}"} if self.day != self.bank_day else {}
        is_expense = self.amount < 0
        return {
            "j": day_number,
            "d": f"{self.day}",
            "nom": merchant_name(self.label),
            "lib": self.label,
            "m": round(self.amount, 2),
            "cat": self.category,
            "sens": "s" if is_expense else "e",
            "id": self.id,
            "cache": self.is_hidden,
            "rep": is_expense,
            **moved,
        }


def _counted_day(operation_day: date, month: str) -> date:
    """The first Monday of the month chosen, else the day of the bank."""
    if not month:
        return operation_day
    first = date.fromisoformat(f"{month}-01")
    return first + timedelta(-first.weekday() % WEEK_DAYS)


def _transfers(movements: list[dict[str, Any]]) -> set[str]:
    """The operations that only move money from one account of the person to another."""
    found: set[str] = set()
    incoming = [item for item in movements if item["amount"] > 0]
    for out in (item for item in movements if item["amount"] < 0):
        for back in incoming:
            gap = date.fromisoformat(back["day"]) - date.fromisoformat(out["day"])
            is_same = back["amount"] == -out["amount"] and back["account"] != out["account"]
            if is_same and back["id"] not in found and abs(gap.days) <= TRANSFER_DAYS:
                found |= {out["id"], back["id"]}
                break
    return found


def operations(movements: list[dict[str, Any]], choices: Choices) -> list[Operation]:
    """The operations of the accounts, with what the person changed about them."""
    hidden, transfers = set(choices.hidden), _transfers(movements)
    found = []
    for item in movements:
        usual = item["category"] or (UNSORTED if item["amount"] < 0 else OTHER_INCOME)
        sorted_as = choices.categories.get(item["id"]) or choices.merchants.get(merchant_key(item["label"]))
        day = date.fromisoformat(item["day"])
        found.append(
            Operation(
                id=item["id"],
                day=_counted_day(day, choices.moved.get(item["id"], "")),
                bank_day=day,
                label=item["label"],
                amount=item["amount"],
                category=sorted_as if sorted_as and item["amount"] < 0 else usual,
                account=item["account"],
                is_hidden=item["id"] in hidden,
                is_transfer=item["id"] in transfers,
            )
        )
    return found


def _colour(name: str, index: int) -> str:
    if name == UNSORTED:
        return "rk-hors-budget"
    return next((colour for rule, colour in COLOURS if rule.search(name)), OTHER_COLOURS[index % len(OTHER_COLOURS)])


@dataclass(frozen=True, slots=True)
class Ledger:
    """Everything the blocks count on: the operations, the budgets by month and the colour of each category."""

    operations: list[Operation]
    budgets: dict[str, float]
    today: date

    def categories(self) -> dict[str, str]:
        """The colour of each category of expense, the heaviest first."""
        totals: defaultdict[str, float] = defaultdict(float, dict.fromkeys(self.budgets, 0.0))
        for operation in self.operations:
            if operation.amount < 0 and not operation.is_transfer:
                totals[operation.category] -= operation.amount
        names = sorted(totals, key=lambda name: (name == UNSORTED, -totals[name]))
        return {name: _colour(name, index) for index, name in enumerate(names)}

    def budgets_between(self, first: date, last: date) -> dict[str, float]:
        """The budgets of a period: those of the months, day by day."""
        days = [first + timedelta(offset) for offset in range((last - first).days + 1)]
        share = sum(1 / monthrange(day.year, day.month)[1] for day in days)
        return {name: round(amount * share, 2) for name, amount in self.budgets.items()}

    def spent_between(self, first: date, last: date) -> dict[str, float]:
        """What went out in a period, by category."""
        totals: defaultdict[str, float] = defaultdict(float)
        for operation in self.operations:
            if first <= operation.day <= last:
                totals[operation.category] += operation.spent
        return dict(totals)


def _month_starts(ledger: Ledger) -> list[date]:
    """The months shown, the oldest first: from the first operation, never more than a few."""
    oldest = min((item.day for item in ledger.operations), default=ledger.today)
    starts = [ledger.today.replace(day=1)]
    while len(starts) < MONTHS_SHOWN and starts[0] > oldest:
        starts.insert(0, (starts[0] - timedelta(1)).replace(day=1))
    return starts


def _month_view(ledger: Ledger, first: date) -> Wire:
    today = ledger.today
    days = monthrange(first.year, first.month)[1]
    last = first.replace(day=days)
    year = "" if first.year == today.year else f" {first.year}"
    is_current = first <= today <= last
    inside = [item for item in ledger.operations if first <= item.day <= min(last, today) and not item.is_transfer]
    return {
        "id": f"{first:%Y-%m}",
        "libelle": f"{capital(MONTHS[first.month - 1])}{year}",
        "jours": days,
        "depuis": 1,
        "aujourdhui": today.day if is_current else None,
        "budgets": ledger.budgets_between(first, last),
        "ops": [item.to_wire(item.day.day) for item in sorted(inside, key=lambda item: item.day)],
        "recurrences": [],
    }


def _week_view(ledger: Ledger, first: date) -> Wire:
    today, last = ledger.today, first + timedelta(WEEK_DAYS - 1)
    is_current = first <= today <= last
    inside = [item for item in ledger.operations if first <= item.day <= min(last, today) and not item.is_transfer]
    return {
        "id": f"{first}",
        "libelle": "Cette semaine" if is_current else f"{short_day(first)} – {short_day(last)}",
        "jours": WEEK_DAYS,
        "semaine": True,
        "depuis": 1,
        "aujourdhui": today.weekday() + 1 if is_current else None,
        "budgets": ledger.budgets_between(first, last),
        "ops": [item.to_wire(item.day.weekday() + 1) for item in sorted(inside, key=lambda item: item.day)],
        "recurrences": [],
    }


def _week_sum(ledger: Ledger) -> Wire:
    """The week against its budget: only the categories that have one are compared."""
    first = monday(ledger.today)
    spent = ledger.spent_between(first, ledger.today)
    budgets = ledger.budgets_between(first, first + timedelta(WEEK_DAYS - 1))
    over = {name: round(spent.get(name, 0.0) - amount, 2) for name, amount in budgets.items()}
    exceeded = {name: excess for name, excess in over.items() if excess >= 1}
    counted_in = budgets or spent
    return {
        "depense": round(sum(spent.get(name, 0.0) for name in counted_in), 2),
        "budget": round(sum(budgets.values()), 2),
        "trop": round(sum(exceeded.values()), 2),
        "jours": WEEK_DAYS - 1 - ledger.today.weekday(),
        "depasse": [{"nom": name, "montant": excess} for name, excess in exceeded.items()],
    }


def budget_block(ledger: Ledger) -> Wire:
    """The months and the weeks, the categories and the operations behind them."""
    months = _month_starts(ledger)
    weeks = [months[0] - timedelta(months[0].weekday())]
    while weeks[-1] < monday(ledger.today):
        weeks.append(weeks[-1] + timedelta(WEEK_DAYS))
    colours = ledger.categories()
    return {
        "type": "budget_mois",
        "titre": "Ton budget",
        "auj": f"{ledger.today}",
        "cats": [{"nom": name, "couleur": colours[name], "budget_mois": ledger.budgets.get(name)} for name in colours],
        "fixes": [],
        "semaine": _week_sum(ledger),
        "mois": [_month_view(ledger, first) for first in months],
        "semaines": [_week_view(ledger, first) for first in weeks],
    }


def summary(ledger: Ledger) -> Reading:
    """What the home page says about the money."""
    week = _week_sum(ledger)
    days = f"encore {counted(week['jours'], 'jour', 'jours')}" if week["jours"] else "dernier jour"
    if week["trop"]:
        title = f"{euros(week['trop'], cents=False)} de trop cette semaine, {days}"
    elif week["budget"]:
        title = f"{euros(week['budget'] - week['depense'], cents=False)} de marge cette semaine, {days}"
    else:
        title = f"{euros(week['depense'], cents=False)} dépensés cette semaine"
    month = ledger.spent_between(ledger.today.replace(day=1), ledger.today)
    heaviest = sorted((name for name in month if month[name] >= 1), key=lambda name: -month[name])[:3]
    points = [Point(f"{name}.", euros(month[name], cents=False)) for name in heaviest]
    return Reading(title, points, eyebrow="Lecture du budget", part="suivi", hidden=True)


def _bank_of(accounts: Iterable[dict[str, Any]]) -> dict[str, str]:
    return {account["name"]: account["bank"] for account in accounts}


def movements_block(ledger: Ledger, accounts: list[dict[str, Any]]) -> Wire:
    """The latest operations of every account."""
    colours, banks = ledger.categories(), _bank_of(accounts)
    latest = sorted(ledger.operations, key=lambda item: item.bank_day, reverse=True)[:MOVEMENTS_SHOWN]
    lines = []
    for item in latest:
        line = {
            "date": f"{item.bank_day}",
            "nom": merchant_name(item.label),
            "libelle": item.label,
            "categorie": "" if item.category == UNSORTED else item.category,
            "montant": round(item.amount, 2),
            "compte": item.account,
            "banque": banks.get(item.account, item.account),
        }
        if item.is_transfer:
            line["hors_suivi"] = "virement entre tes comptes"
        elif item.amount < 0:
            unlimited = item.category not in ledger.budgets
            line["enveloppe"] = {
                "nom": item.category,
                "couleur": colours[item.category],
                "sans_limite": unlimited,
            }
        lines.append(line)
    total = f"{len(lines)} derniers" if len(lines) > 1 else ""
    return {"type": "mouvements_banque", "titre": "Derniers mouvements", "total": total, "mouvements": lines}


def accounts_block(accounts: list[dict[str, Any]], read_on: str) -> Wire:
    """The balances: what is available, then each account."""
    owned = [account for account in accounts if account["kind"] != "debt"]
    owed = sum(abs(account["balance"]) for account in accounts if account["kind"] == "debt")
    known = f" le {short_day(date.fromisoformat(read_on))}" if read_on else ""
    available = euros(sum(account["balance"] for account in owned))
    title = f"{available} disponibles sur {counted(len(owned), 'compte', 'comptes')}{known}"
    points = [Point("Dette.", euros(owed))] if owed else []
    lines = [
        [account["bank"], account["name"], KINDS.get(account["kind"], KINDS["current"]), euros(account["balance"])]
        for account in accounts
    ]
    columns = [{"nom": name} for name in ("Banque", "Compte", "Type")] + [{"nom": "Solde", "num": True}]
    reading = Reading(title, points, eyebrow="Tes comptes aujourd'hui").to_dict()
    table = {"type": "table", "titre": "Soldes", "colonnes": columns, "lignes": lines}
    return {"type": "deux", "blocs": [reading, table]}


def ledger_of(bank: dict[str, Any], choices: Choices, today: date) -> Ledger:
    """The operations up to today; a budget is kept even for a category that has none."""
    done = [item for item in operations(bank["transactions"], choices) if item.bank_day <= today]
    return Ledger(done, choices.budgets, today)


def money_blocks(bank: dict[str, Any], ledger: Ledger) -> list[Wire]:
    """The blocks of the screen, each in its part."""
    parts = []
    if ledger.operations:
        parts += [summary(ledger).to_dict(), {**budget_block(ledger), "partie": "suivi"}]
        parts.append({**movements_block(ledger, bank["accounts"]), "partie": "suivi"})
    if bank["accounts"]:
        parts.append({**accounts_block(bank["accounts"], bank["balances_day"]), "partie": "comptes"})
    return parts


def _balances(accounts: list[dict[str, Any]]) -> list[Figure]:
    """What is available, and what is set aside, when the services give the balances."""
    found = []
    tiles = (("current", "Disponible", "euro", "serie-1"), ("savings", "Épargne", "rk-tirelire", "serie-3"))
    for kind, label, icon, tint in tiles:
        amounts = [account["balance"] for account in accounts if account["kind"] == kind]
        if amounts:
            note = counted(len(amounts), "compte", "comptes")
            found.append(Figure(label, euros(sum(amounts), cents=False), note, "budget", icon, tint))
    return found


def figures(bank: dict[str, Any], ledger: Ledger) -> list[Figure]:
    """The tiles of the home page: the balances, then the spending of the week day by day and of the month."""
    found = _balances(bank["accounts"])
    if ledger.operations:
        today = ledger.today
        days = [monday(today) + timedelta(offset) for offset in range(today.weekday() + 1)]
        bars = tuple(round(sum(ledger.spent_between(day, day).values()), 2) for day in days)
        week = Figure("Dépensé cette semaine", euros(sum(bars), cents=False), "", "budget", "budget", "serie-3")
        spent = sum(ledger.spent_between(today.replace(day=1), today).values())
        note = f"depuis le 1er {MONTHS[today.month - 1]}"
        month = Figure("Dépensé ce mois-ci", euros(spent, cents=False), note, "budget", "rk-calcul", "cat-1")
        found += [replace(week, bars=bars), month]
    return found
