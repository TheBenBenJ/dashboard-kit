"""The year of a freelance who types their months in the settings, in the shape of the `freelance` block of the Sheet.

One amount per month is enough: what is left out (the net income, what goes to URSSAF each quarter) is worked out from
the two rates the person gives. A figure nobody typed is not shown: no savings, no declaration. Pure functions.
"""

from __future__ import annotations

import datetime
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from build.formatters import MONTH_NAMES, MONTHS_PER_YEAR, PERCENT, euros
from core.models import KpiItem

VAT_RATE = 0.20
MONTHS_PER_QUARTER = 3
QUARTERLY = "trimestre"
# When the turnover of each quarter is declared and its contributions leave (URSSAF, quarterly declaration): month, day.
DECLARED_ON = ((4, 30), (7, 31), (10, 31), (1, 31))
QUARTER_LABELS = ("1er trimestre", "2e trimestre", "3e trimestre", "4e trimestre")


@dataclass(frozen=True, slots=True)
class Rates:
    """What leaves the turnover, as shares of it, and the yearly CFE in euros."""

    daily: float
    charges: float
    taxes: float
    cfe: float

    @classmethod
    def from_settings(cls, settings: dict[str, Any]) -> Rates:
        """Read the figures typed; one left out counts for nothing."""
        return cls(
            daily=settings.get("tarif_jour") or 0,
            charges=(settings.get("charges_pct") or 0) / PERCENT,
            taxes=(settings.get("impots_pct") or 0) / PERCENT,
            cfe=settings.get("cfe") or 0,
        )


@dataclass(frozen=True, slots=True)
class ActivityMonth:
    """One month in euros. The savings are no part of it: the Patrimoine screen has them."""

    name: str
    days: float = 0
    billed: float = 0
    charges: float = 0
    taxes: float = 0
    cfe: float = 0

    def to_dict(self) -> dict[str, Any]:
        """The wire keys of a month of the Sheet."""
        return {
            "mois": self.name,
            "jours": self.days,
            "ht": self.billed,
            "net": round(self.billed - self.charges - self.taxes - self.cfe),
            "charges": self.charges,
            "impots": self.taxes,
            "cfe": self.cfe,
        }


def _amount(line: dict[str, Any], rates: Rates) -> float:
    """What a line says was billed: its amount, else its days at the daily rate."""
    return line.get("ht") or (line.get("jours") or 0) * rates.daily


def _month(index: int, line: dict[str, Any], rates: Rates) -> ActivityMonth:
    billed = _amount(line, rates)
    return ActivityMonth(
        name=MONTH_NAMES[index],
        days=line.get("jours") or (round(billed / rates.daily, 1) if rates.daily else 0),
        billed=billed,
        charges=round(billed * rates.charges),
        taxes=round(billed * rates.taxes),
        cfe=round(rates.cfe / MONTHS_PER_YEAR) if billed else 0,
    )


@dataclass(frozen=True, slots=True)
class Quarter:
    """What is declared for three months, and the day its contributions leave."""

    label: str
    billed: float
    charges: float
    date: datetime.date

    def day_label(self) -> str:
        """« 30 avril »."""
        return f"{self.date.day} {MONTH_NAMES[self.date.month - 1]}"

    def to_row(self, *, with_vat: bool) -> list[str]:
        """The line of the table; the tax has a date of its own, that nobody typed."""
        vat = euros(self.billed * VAT_RATE) if with_vat else "\u2013"
        return [self.label, euros(self.billed), euros(self.charges), vat, self.day_label(), "\u2013"]

    def to_deadline(self) -> dict[str, Any]:
        """The coming debit."""
        return {"libelle": f"URSSAF ({self.label})", "montant": self.charges, "date": self.date.isoformat()}


def _quarters(year: int, months: list[ActivityMonth]) -> list[Quarter]:
    found = []
    for rank, (month, day) in enumerate(DECLARED_ON):
        three = months[rank * MONTHS_PER_QUARTER : (rank + 1) * MONTHS_PER_QUARTER]
        due = datetime.date(year + (rank == len(DECLARED_ON) - 1), month, day)
        found.append(Quarter(QUARTER_LABELS[rank], sum(m.billed for m in three), sum(m.charges for m in three), due))
    return found


def _last_year(lines: list[dict[str, Any]], rates: Rates, today: datetime.date) -> int | None:
    """The last year that has something billed: in January, the one that just ended."""
    known = {int(str(line["mois"])[:4]) for line in lines if line.get("mois") and _amount(line, rates)}
    return max((year for year in known if year <= today.year), default=None)


def _by_month(lines: list[dict[str, Any]], year: int) -> dict[int, dict[str, Any]]:
    """The line of each month of a year, by its rank; the last one typed wins."""
    kept: defaultdict[int, dict[str, Any]] = defaultdict(dict)
    for line in lines:
        written, _, month = str(line.get("mois") or "").partition("-")
        if written == str(year) and month.isdigit():
            kept[int(month) - 1] = line
    return kept


def typed_activity(settings: dict[str, Any], today: datetime.date) -> dict[str, Any] | None:
    """The block of the year typed in the settings; None while no month past or under way has an amount."""
    lines, rates = settings.get("mois") or [], Rates.from_settings(settings)
    year = _last_year(lines, rates, today)
    if year is None:
        return None
    typed = _by_month(lines, year)
    months = [_month(index, typed[index], rates) for index in range(MONTHS_PER_YEAR)]
    billed_months = today.month if year == today.year else MONTHS_PER_YEAR
    if not sum(month.billed for month in months[:billed_months]):
        return None
    is_declared = rates.charges > 0 and settings.get("declaration") == QUARTERLY
    quarters = _quarters(year, months) if is_declared else []
    coming = next((quarter for quarter in quarters if quarter.date >= today and quarter.charges), None)
    kpis = [KpiItem("Prochain URSSAF", euros(coming.charges), f"le {coming.day_label()}").to_dict()] if coming else []
    return {
        "annee": year,
        "kpis": kpis,
        "mois": [month.to_dict() for month in months],
        "previsionnel_depuis": billed_months,
        "echeances": [quarter.to_deadline() for quarter in quarters if quarter.charges],
        "trimestres": [quarter.to_row(with_vat=settings.get("tva") == "oui") for quarter in quarters],
    }
