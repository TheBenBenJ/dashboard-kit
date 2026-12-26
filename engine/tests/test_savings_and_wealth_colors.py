#!/usr/bin/env python3
"""The savings cell sits in the Budget band and the wealth figures keep one colour each, everywhere.

 Last month's savings cell (`build.budget.tracking.month`) follows the daily margin in the Budget band, with or without
a known net income, and the wealth charts use the palette of the design-system example. Offline: synthetic inputs only.

python3 -I tests/test_savings_and_wealth_colors.py
"""

from __future__ import annotations

import datetime
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.budget.finances import _income_kpi_block  # noqa: E402
from build.budget.tracking.month import SAVINGS_LABEL, MonthCashFlow, last_full_month, month_savings_item  # noqa: E402
from build.wealth.overview import ASSET_COLORS, NET_WORTH_COLOR  # noqa: E402

SAVINGS = month_savings_item(MonthCashFlow(income=5000, spending=3200), last_full_month(datetime.date(2026, 12, 3)))


def _context(income: float, savings: object = SAVINGS) -> SimpleNamespace:
    """The few fields of the monthly income context that the KPI strip reads."""
    return SimpleNamespace(income=income, savings=1000, fixed_total=900, food_basis="moyenne", month_savings=savings)


def _labels(income: float, savings: object = SAVINGS) -> list[str]:
    """The labels of the monthly KPI strip."""
    return [
        item["libelle"] for item in _income_kpi_block(_context(income, savings), 400, 50, 1500, 20).to_dict()["items"]
    ]


class SavingsKpiTest(unittest.TestCase):
    """Last month's savings cell follows the daily margin, with or without a known net income."""

    def test_with_net_income(self) -> None:
        self.assertEqual(_labels(8000), ["Marge par jour", SAVINGS_LABEL, "Charges fixes", "Alimentation"])

    def test_without_net_income(self) -> None:
        self.assertEqual(_labels(-150), ["Marge par jour", SAVINGS_LABEL, "Charges fixes", "Alimentation"])

    def test_without_expense_tracking_the_cell_is_left_out(self) -> None:
        self.assertEqual(_labels(8000, None), ["Marge par jour", "Charges fixes", "Alimentation"])


class WealthColoursTest(unittest.TestCase):
    """The wealth palette of the design-system example, one colour per data type."""

    def test_four_distinct_asset_colours(self) -> None:
        self.assertEqual(set(ASSET_COLORS), {"Immobilier net", "Liquidités", "Bourse", "Biens d'usage"})
        self.assertEqual(len(set(ASSET_COLORS.values())), len(ASSET_COLORS))

    def test_net_worth_is_violet(self) -> None:
        self.assertEqual(NET_WORTH_COLOR, "rk-c-violet")


if __name__ == "__main__":
    unittest.main()
