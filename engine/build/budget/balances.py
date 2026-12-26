"""Bankin' account balances for the Budget tab: balance table, liquidity trend and reading points.

Input is the `jours` map of `banque-soldes.json` (ISO day -> list of accounts with `banque`,
`compte`, `genre` and `solde`). Output is the serialized block list that `build_site` inserts
after the monthly budget block.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
from typing import Any

from build.formatters import DAY_OF_MONTH_SLICE, ISO_MONTH_SLICE
from core.dates_fr import date_fr
from core.models import (
    AnalysisBlock,
    AnalysisPoint,
    LineBlock,
    TableBlock,
    TableColumn,
    TwoColumnBlock,
    serialize,
)
from core.owner import owner

DEBT_KIND = "dette"
SAVINGS_KIND = "epargne"
WEEK_DAYS = 7
MONTH_DAYS = 30
MONTH_WINDOW_DAYS = 31
TREND_WINDOW_DAYS = 60
MAX_READING_POINTS = 4
ACCOUNT_KIND_LABELS = {DEBT_KIND: "Dette", SAVINGS_KIND: "Épargne"}
DEFAULT_ACCOUNT_KIND_LABEL = "Courant"


def format_eur2(value: float) -> str:
    """Format a euro balance with French spacing and two decimals."""
    return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " €"


@dataclass(slots=True)
class _BalanceHistory:
    """Daily account snapshots with helpers to read liquidity, debt and variations."""

    days_map: dict[str, list[dict[str, Any]]]
    dates: list[str] = field(init=False)
    latest: str = field(init=False)

    def __post_init__(self) -> None:
        """Derive the sorted dates and the latest one from the day map."""
        self.dates = sorted(self.days_map)
        self.latest = self.dates[-1]

    def liquid(self, day_iso: str) -> float:
        """Sum of balances of every non-debt account on that day."""
        return round(sum(c["solde"] for c in self.days_map[day_iso] if c["genre"] != DEBT_KIND), 2)

    def debt(self, day_iso: str) -> float:
        """Sum of balances of the debt accounts on that day."""
        return round(sum(c["solde"] for c in self.days_map[day_iso] if c["genre"] == DEBT_KIND), 2)

    @property
    def loans(self) -> int:
        """How many debt accounts the latest day has."""
        return sum(1 for c in self.days_map[self.latest] if c["genre"] == DEBT_KIND)

    def days_before(self, count: int) -> str | None:
        """Latest recorded day on or before `latest - count days`, or None."""
        cutoff = (datetime.date.fromisoformat(self.latest) - datetime.timedelta(days=count)).isoformat()
        candidates = [d for d in self.dates if d <= cutoff]
        return candidates[-1] if candidates else None

    def delta_since(self, reference: str | None) -> float | None:
        """Liquidity change between `reference` and the latest day, or None without reference."""
        return (self.liquid(self.latest) - self.liquid(reference)) if reference else None


def _balance_rows(history: _BalanceHistory) -> list[list[str]]:
    accounts = sorted(history.days_map[history.latest], key=lambda c: (c["genre"] == DEBT_KIND, -abs(c["solde"])))
    return [
        [
            owner().banks.short_name(c["banque"]),
            c["compte"].replace(" -...", "").replace("...", "").strip(),
            ACCOUNT_KIND_LABELS.get(c["genre"], DEFAULT_ACCOUNT_KIND_LABEL),
            format_eur2(c["solde"]),
        ]
        for c in accounts
    ]


def _signed_euros(delta: float) -> str:
    """Format a balance variation with an explicit sign (typographic minus for losses)."""
    return f"{'+' if delta >= 0 else '−'}{format_eur2(abs(delta))}"


def _yesterday_point(delta: float, liquidity: float, day_label: str) -> AnalysisPoint:
    """Reading point of yesterday's variation of the current accounts and savings."""
    return AnalysisPoint(
        tone="bon" if delta > 0 else "info",
        title="Hier.",
        value=_signed_euros(delta),
        subtitle="sur tes comptes courants et livrets",
        icon="euro",
        tint="serie-1",
        text=(
            f"{_signed_euros(delta)} sur tes comptes courants et livrets, "
            f"à {format_eur2(liquidity)} au {day_label.rstrip('.')}."  # « nov. » ends the sentence once
        ),
    )


def _week_point(delta: float) -> AnalysisPoint:
    """Reading point of the 7-day variation, as euros per day."""
    pace = f"{abs(delta) / WEEK_DAYS:.0f} € par jour {'en plus' if delta >= 0 else 'en moins'}"
    return AnalysisPoint(
        tone="bon" if delta >= 0 else "alerte",
        title="Sur 7 jours.",
        value=_signed_euros(delta),
        subtitle=f"soit {pace}",
        icon="agenda",
        tint="cat-1",
        text=f"{_signed_euros(delta)}, soit {pace}.",
    )


def _month_point(history: _BalanceHistory, delta: float) -> AnalysisPoint:
    """Reading point of the 30-day variation with the high and low of the last month window."""
    recent = history.dates[-MONTH_WINDOW_DAYS:]
    high, low = max(history.liquid(d) for d in recent), min(history.liquid(d) for d in recent)
    return AnalysisPoint(
        tone="info",
        title="Sur 30 jours.",
        value=_signed_euros(delta),
        subtitle=f"au plus haut {format_eur2(high)}, au plus bas {format_eur2(low)}",
        icon="activite",
        tint="cat-4",
        text=f"{_signed_euros(delta)} ; au plus haut {format_eur2(high)}, au plus bas {format_eur2(low)}.",
    )


def _balances_note() -> str:
    """Where the balances come from."""
    service = owner().banks.service
    if not service:
        return "Tels que ta banque les donne."
    return f"Lu dans le mail quotidien de {service} à 8 h, sans connexion aux banques."


def _debt_point(history: _BalanceHistory) -> AnalysisPoint:
    """Reading point of the debt still owed on the loans."""
    debt = format_eur2(history.debt(history.latest))
    loans = {1: "ton prêt", 2: "les deux prêts", 3: "les trois prêts"}.get(history.loans, f"{history.loans} prêts")
    return AnalysisPoint(
        tone="info",
        title="Dette.",
        value=debt,
        subtitle=f"restant dus sur {loans}",
        icon="emprunt",
        tint="cat-2",
        brand=owner().banks.lender_brand,
        text=f"{debt} restant dus sur {loans}, lus dans {owner().banks.service or 'les relevés de ta banque'}.",
    )


def _balance_points(history: _BalanceHistory, day_label: str) -> list[AnalysisPoint]:
    """Reading points: yesterday, 7 days, 30 days and remaining debt."""
    liquidity = history.liquid(history.latest)
    points: list[AnalysisPoint] = []
    d_y = history.delta_since(history.days_before(1))
    if d_y is not None:
        points.append(_yesterday_point(d_y, liquidity, day_label))
    d_w = history.delta_since(history.days_before(WEEK_DAYS))
    if d_w is not None:
        points.append(_week_point(d_w))
    d_m = history.delta_since(history.days_before(MONTH_DAYS))
    if d_m is not None:
        points.append(_month_point(history, d_m))
    if history.loans:
        points.append(_debt_point(history))
    return points


def build_balance_blocks(days_map: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Serialized blocks: balances table with reading, and the 60-day liquidity line."""
    history = _BalanceHistory(days_map)
    day_label = date_fr(history.latest, "date")  # « mer. 25 nov. », never « 25/11 » (Dates charter)
    liquid_accounts = sum(1 for c in days_map[history.latest] if c["genre"] != DEBT_KIND)
    return serialize(
        [
            TwoColumnBlock(
                [
                    AnalysisBlock(
                        eyebrow="Tes comptes aujourd'hui",
                        title=(
                            f"{format_eur2(history.liquid(history.latest))} disponibles sur {liquid_accounts} comptes"
                        ),
                        points=_balance_points(history, day_label)[:MAX_READING_POINTS],
                    ),
                    TableBlock(
                        title="Soldes du " + day_label,
                        columns=[
                            TableColumn("Banque"),
                            TableColumn("Compte"),
                            TableColumn("Type"),
                            TableColumn("Solde", numeric=True),
                        ],
                        rows=_balance_rows(history),
                        note=_balances_note(),
                    ),
                ]
            ),
            LineBlock(
                title="Liquidités sur 60 jours",
                subtitle="Comptes courants et livrets, hors prêts",
                unit="€",
                points=[
                    [d[DAY_OF_MONTH_SLICE] + "/" + d[ISO_MONTH_SLICE], history.liquid(d)]
                    for d in history.dates[-TREND_WINDOW_DAYS:]
                ],
            ),
        ]
    )


def insertion_index(blocks: list[dict[str, Any]]) -> int:
    """Index right after the `budget_mois` block (or after the first block, or 0 when empty)."""
    if not blocks:
        return 0
    return 1 + next((i + 1 for i, b in enumerate(blocks) if b["type"] == "budget_mois"), 0)
