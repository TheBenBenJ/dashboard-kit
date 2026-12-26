#!/usr/bin/env python3
"""Last month's savings: bank income minus spending over the last complete month, as a green gauge.

Checks `build.budget.tracking.month`: which month is counted, which movements count, the deferred debits, and the KPI
cell with its gauge. Offline: synthetic movements and configuration only.

python3 -I tests/test_budget_month_savings.py
"""

from __future__ import annotations

import datetime
import os
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.budget.tracking.month import (  # noqa: E402
    SAVINGS_COLOR,
    SAVINGS_LABEL,
    MonthCashFlow,
    MonthPeriod,
    last_full_month,
    month_cash_flow,
    month_savings_item,
)

TODAY = datetime.date(2026, 12, 3)
NOVEMBER = MonthPeriod(datetime.date(2026, 11, 1), datetime.date(2026, 11, 30))
TRACKING = {
    "exclure": [
        {"motif": "virement entre tes comptes", "libelles": ["Vers Compte"], "categories": ["Virements internes"]},
        {"motif": "impôt, TVA et URSSAF, déjà retirés du net Freelance", "libelles": ["Urssaf"], "categories": []},
        {"motif": "revenus", "categories": ["Revenus"], "credits_seulement": True},
        {"motif": "épargne", "categories": ["Epargne"]},
    ],
    "enveloppes": [{"nom": "Courses", "libelles": ["carrefour"]}],
}


def _tx(tx_id: str, day: str, amount: float, label: str, category: str = "") -> dict[str, Any]:
    """A Bankin' movement."""
    return {"id": tx_id, "date": day, "montant": amount, "libelle": label, "categorie": category}


def _flow(movements: list[dict[str, Any]], deferrals: dict[str, str] | None = None) -> MonthCashFlow:
    """The cash flow of the month before TODAY."""
    return month_cash_flow(movements, TRACKING, [], last_full_month(TODAY), deferrals or {})


class LastFullMonthTest(unittest.TestCase):
    """The month counted is the last complete one."""

    def test_november_on_the_third_of_december(self) -> None:
        self.assertEqual(last_full_month(TODAY), NOVEMBER)

    def test_december_on_new_year_s_day(self) -> None:
        period = last_full_month(datetime.date(2027, 1, 1))
        self.assertEqual((period.start, period.end), (datetime.date(2026, 12, 1), datetime.date(2026, 12, 31)))

    def test_month_name_elided_before_a_vowel(self) -> None:
        october = last_full_month(datetime.date(2026, 11, 3))
        self.assertEqual((NOVEMBER.of_name, october.of_name), ("de novembre", "d'octobre"))


class MonthCashFlowTest(unittest.TestCase):
    """Which movements are income or spending of the month."""

    def test_income_minus_spending_taxes_included(self) -> None:
        flow = _flow(
            [
                _tx("a", "2026-11-02", 5000, "Client SAS", "Revenus"),
                _tx("b", "2026-11-03", -120, "Carrefour Lyon"),
                _tx("c", "2026-11-05", -900, "Urssaf"),
                _tx("d", "2026-11-06", 30, "Remboursement mutuelle"),
            ]
        )
        self.assertEqual((flow.income, flow.spending), (5000, 990))
        self.assertEqual(flow.savings, 4010)

    def test_moves_between_his_accounts_and_to_savings_do_not_count(self) -> None:
        flow = _flow(
            [
                _tx("a", "2026-11-02", -2000, "Vers Compte Revolut"),
                _tx("b", "2026-11-02", 2000, "Virement Camille", "Virements internes"),
                _tx("c", "2026-11-03", -500, "Livret", "Epargne"),
            ]
        )
        self.assertEqual((flow.income, flow.spending), (0, 0))

    def test_only_the_whole_last_month(self) -> None:
        flow = _flow(
            [
                _tx("a", "2026-10-31", -80, "Carrefour"),
                _tx("b", "2026-11-01", -60, "Carrefour"),
                _tx("c", "2026-11-30", -40, "Carrefour"),
                _tx("d", "2026-12-02", -20, "Carrefour"),
            ]
        )
        self.assertEqual(flow.spending, 100)

    def test_a_deferred_debit_counts_in_its_new_month(self) -> None:
        movements = [_tx("a", "2026-10-28", -300, "Carrefour"), _tx("b", "2026-11-04", -50, "Carrefour")]
        self.assertEqual(_flow(movements, {"a": "2026-11", "b": "2026-12"}).spending, 300)

    def test_a_movement_without_amount_is_skipped(self) -> None:
        self.assertEqual(_flow([{"id": "a", "date": "2026-11-02", "montant": None, "libelle": "x"}]).spending, 0)


class MonthSavingsItemTest(unittest.TestCase):
    """The KPI cell: amount, note and green gauge of the share of the income kept, named after the month."""

    def test_cell_with_its_gauge(self) -> None:
        payload = month_savings_item(MonthCashFlow(income=10560, spending=6473), NOVEMBER).to_dict()
        self.assertEqual(payload["libelle"], SAVINGS_LABEL)
        self.assertEqual(payload["valeur"], "4 087 €")
        self.assertEqual(payload["note"], "10 560 € de recettes, 6 473 € de dépenses")
        self.assertEqual(payload["teinte"], SAVINGS_COLOR)
        self.assertEqual(
            payload["visuel"], {"type": "jauge", "pct": 38.7, "droite": "39 %", "gauche": "des recettes de novembre"}
        )

    def test_more_out_than_in_empties_the_gauge(self) -> None:
        payload = month_savings_item(MonthCashFlow(income=1000, spending=1340), NOVEMBER).to_dict()
        self.assertEqual(payload["valeur"], "−340 €")
        self.assertEqual(payload["visuel"]["pct"], 0.0)
        self.assertEqual(payload["visuel"]["droite"], "−34 %")

    def test_no_income_in_the_month(self) -> None:
        payload = month_savings_item(MonthCashFlow(income=0, spending=250), NOVEMBER).to_dict()
        self.assertEqual(
            payload["visuel"], {"type": "jauge", "pct": 0.0, "droite": "", "gauche": "aucune recette en novembre"}
        )


if __name__ == "__main__":
    unittest.main()
