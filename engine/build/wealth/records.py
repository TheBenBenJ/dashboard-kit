"""The wealth and the loans as the records of the program around this one correct them.

A record takes the place of the figure of the settings it speaks of: the savings, the investments, the home, a good or
a loan of the same name. A loan the « Emprunt maison » part cannot hold (a car, studies, another start) is counted as a
debt of its own. Pure functions: the day and the settings are given.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Any

from build.formatters import PERCENT
from build.wealth.mortgage import build_amortization_schedule, paid_installment_count
from core.given_records import GivenRecord, latest_first

HOME_WORDS = re.compile(r"immo|maison|appartement|logement|habitat|r[ée]sidence|taux z[ée]ro|\bptz\b|travaux", re.I)
# What the portfolio of « Investissement » already counts at its last price: such a record would count it twice.
LISTED_TYPES = frozenset(("share", "fund", "crypto"))
MONTH_CHARS = 7
LAST_DUE_DAY = 28  # every month has it


@dataclass(frozen=True, slots=True)
class OtherDebt:
    """A loan beside the home one: what is left to repay, and until when when its schedule is known."""

    name: str
    left: float
    lender: str = ""
    last_day: datetime.date | None = None


@dataclass(frozen=True, slots=True)
class LoansTold:
    """The settings of the home loan once corrected, and the loans it has no place for."""

    settings: dict[str, Any] | None
    others: tuple[GivenRecord, ...] = ()


def _joined(names: Iterable[str]) -> str:
    """« A », « A et B », « A, B et C »."""
    *first, last = names
    return f"{', '.join(first)} et {last}" if first else last


def _home(typed: dict[str, Any], homes: list[GivenRecord]) -> dict[str, Any]:
    """The homes as one; the surface typed stays, an estimate made on a site does not describe the new value."""
    owned = [home.number("value") * (home.number("share") or PERCENT) / PERCENT for home in homes]
    kept: dict[str, Any] = {key: typed[key] for key in ("surface_m2", "pieces") if key in typed and len(homes) == 1}
    day = latest_first(homes)[0].text("day")
    return {**kept, "libelle": _joined(home.text("name") for home in homes), "valeur": round(sum(owned)), "date": day}


def _total(records: list[GivenRecord]) -> dict[str, Any]:
    """The amounts of several records, their names, and their bank when they have the same one."""
    banks = {record.text("bank") for record in records} - {""}
    total = {
        "valeur": round(sum(record.number("value") for record in records)),
        "libelle": _joined(record.text("name") for record in records),
    }
    return {**total, "banque": banks.pop()} if len(banks) == 1 else total


def _goods(typed: list[dict[str, Any]], goods: list[GivenRecord]) -> list[dict[str, Any]]:
    """The goods in use: a record corrects the one of its name, the others are added."""
    told = {good.text("name").casefold(): good for good in goods}
    corrected = []
    for item in typed:
        good = told.pop(str(item.get("nom") or "").strip().casefold(), None)
        corrected.append({**item, "valeur": round(good.number("value"))} if good else item)
    return [*corrected, *({"nom": good.text("name"), "valeur": round(good.number("value"))} for good in told.values())]


def wealth_with_records(typed: dict[str, Any] | None, records: list[GivenRecord]) -> dict[str, Any] | None:
    """The wealth of the settings, each part some records speak of taken from them."""
    if not records:
        return typed
    settings = dict(typed or {})
    kinds = ("home", "account", "holding", "good")
    of_kind = {kind: [item for item in records if item.kind == kind] for kind in kinds}
    if homes := of_kind["home"]:
        settings["immobilier"] = _home(settings.get("immobilier") or {}, homes)
    if accounts := of_kind["account"]:
        settings["epargne"] = {**(settings.get("epargne") or {}), **_total(accounts)}
    if holdings := of_kind["holding"]:
        unlisted = sum(item.number("value") for item in holdings if item.text("type") not in LISTED_TYPES)
        settings["placements"] = {**(settings.get("placements") or {}), **_total(holdings), "hors_cours": unlisted}
    if goods := of_kind["good"]:
        settings["biens_usage"] = _goods(settings.get("biens_usage") or [], goods)
    return settings


def _line(loan: GivenRecord) -> dict[str, Any]:
    """What a record says of a loan, in the words of the settings; what it leaves out is left to them."""
    line = {
        "nom": loan.text("name"),
        "capital": loan.number("amount"),
        "taux": loan.number("rate"),
        "duree": int(loan.number("months")),
        "differe": int(loan.number("deferred")),
        "derniere": loan.number("last"),
    }
    return {key: value for key, value in line.items() if value}


def _is_same(line: dict[str, Any], loan: GivenRecord) -> bool:
    """Whether a line of the settings and a record are one loan: its name, or the very amount borrowed."""
    is_named = str(line.get("nom") or "").strip().casefold() == loan.text("name").casefold()
    return is_named or line.get("capital") == loan.number("amount")


def _is_home(loan: GivenRecord) -> bool:
    is_scheduled = bool(loan.number("months") and loan.text("start"))
    return is_scheduled and bool(HOME_WORDS.search(f"{loan.text('name')} {loan.text('for')}"))


def loans_with_records(typed: dict[str, Any] | None, loans: list[GivenRecord]) -> LoansTold:
    """The home loan of the settings with the records it can hold: its own lines, and those that began with it."""
    settings = typed or {}
    lines = [dict(line) for line in settings.get("prets") or []]
    homes = [loan for loan in loans if _is_home(loan)]
    first = min(homes, key=lambda loan: loan.text("start"), default=None)
    start = settings.get("debut") or (first.text("start")[:MONTH_CHARS] if first else "")
    others, is_changed = [], False
    for loan in loans:
        place = next((index for index, line in enumerate(lines) if _is_same(line, loan)), None)
        if place is not None:
            lines[place] = {**lines[place], **_line(loan), "nom": lines[place].get("nom") or loan.text("name")}
        elif loan in homes and loan.text("start").startswith(start):
            lines.append(_line(loan))
        else:
            others.append(loan)
            continue
        is_changed = True
    if not is_changed:
        return LoansTold(typed, tuple(others))
    # The total typed was the one of the former lines: it is added up again.
    operation = {key: value for key, value in (settings.get("operation") or {}).items() if key != "total"}
    day = settings.get("jour_echeance") or (min(int(first.text("start")[-2:]), LAST_DUE_DAY) if first else 1)
    told = {**settings, "debut": start, "jour_echeance": day, "operation": operation, "prets": lines}
    return LoansTold(told, tuple(others))


def _debt(loan: GivenRecord, today: datetime.date) -> OtherDebt:
    """What is left of a loan today: by its schedule when it is known, else what its last paper says."""
    name, lender = loan.text("name"), loan.text("bank")
    months = int(loan.number("months"))
    if not (months and loan.text("start")):
        return OtherDebt(name, loan.number("left") or loan.number("amount"), lender)
    start = datetime.date.fromisoformat(loan.text("start"))
    rows = build_amortization_schedule({"taux": 0, **_line(loan)})["echeances"]
    paid = paid_installment_count(today, start.year, start.month, start.day, months)
    years, month = divmod(start.month - 2 + months, 12)
    last_day = datetime.date(start.year + years, month + 1, min(start.day, LAST_DUE_DAY))
    return OtherDebt(name, rows[paid - 1]["fin"] if paid else loan.number("amount"), lender, last_day)


def other_debts(loans: Iterable[GivenRecord], known: Collection[float], today: datetime.date) -> list[OtherDebt]:
    """The debts beside the home loan, the biggest first; `known`: amounts borrowed another file already follows."""
    debts = [_debt(loan, today) for loan in loans if loan.number("amount") not in known]
    return sorted((debt for debt in debts if debt.left > 0), key=lambda debt: -debt.left)
