#!/usr/bin/env python3
"""Unit tests of build/budget/market_periods.py and core/market_models.py: time scales of Finances.

python3 -I tests/test_market_periods.py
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

from build.budget import market_periods  # noqa: E402
from core.market_models import BarsPeriod  # noqa: E402
from core.models import BarsBlock, LinesBlock  # noqa: E402

LAST_DAY = datetime.date(2026, 12, 1)


def quote(name: str, first: float, last: float, weight: int = 100) -> dict[str, Any]:
    """A quote whose daily closes go straight from `first` to `last` over 400 days."""
    closes = [first + (last - first) * i / 400 for i in range(401)]
    year = [[(LAST_DAY - datetime.timedelta(days=400 - i)).isoformat(), price] for i, price in enumerate(closes)]
    return {"nom": name, "dernier": last, "mensualite": weight, "historique": {"annee": year, "intraday": []}}


def weekly(first: datetime.date, last: datetime.date) -> list[list[Any]]:
    """Weekly closes at 100 from the Monday `first` to the Monday `last`."""
    weeks = (last - first).days // 7
    return [[(first + datetime.timedelta(weeks=i)).isoformat(), 100.0] for i in range(weeks + 1)]


def long_quote(name: str, first: datetime.date, last: datetime.date) -> dict[str, Any]:
    """A quote with 400 days of daily closes and weekly closes from `first` to `last`."""
    line = quote(name, 100, 200)
    line["historique"]["cinq_ans"] = weekly(first, last)
    return line


def five_years(periods: list[Any]) -> Any:
    """The 5-year entry of the periods of a card or of curves (dicts) or of bars (dataclasses)."""
    return next(p for p in periods if (p["id"] if isinstance(p, dict) else p.key) == "5a")


class TestLongScales(unittest.TestCase):
    """5 years reach the current week; a line without 5 years says since when."""

    def setUp(self) -> None:
        full = long_quote("Complete", datetime.date(2021, 11, 29), datetime.date(2026, 11, 30))
        # an ETF listed in 2024, its weekly history stopped on 09/11 while the daily one went on
        stalled = long_quote("ETF", datetime.date(2024, 1, 8), datetime.date(2026, 11, 9))
        self.lines = [full, stalled]

    def test_cards_and_basket_end_on_the_current_week(self) -> None:
        card = market_periods.quote_cards(self.lines)[1]
        self.assertEqual(five_years(card["periodes"])["points"][-1], ["2026-11-30", 200])
        basket = five_years([p.to_dict() for p in market_periods.basket_periods({"ETF": self.lines}, {})])
        self.assertEqual(basket["series"][0]["points"][-1][0], "2026-11-30")
        self.assertEqual(basket["libelle"], "Depuis 2024")

    def test_a_short_line_is_labelled_on_its_card_and_left_out_of_the_bars(self) -> None:
        full, short = market_periods.quote_cards(self.lines)
        self.assertEqual(five_years(full["periodes"])["libelle"], "5 ans")
        self.assertEqual(five_years(short["periodes"])["libelle"], "Depuis 2024")
        for builder in (market_periods.performance_periods, market_periods.drawdown_periods):
            self.assertEqual(five_years(builder(self.lines)).categories, ["Complete"])

    def test_a_year_starting_two_days_after_the_cutoff_still_reads_one_year(self) -> None:
        line = quote("A", 100, 200)
        line["historique"]["annee"] = line["historique"]["annee"][-364:]
        year = market_periods.quote_cards([line])[0]["periodes"][-1]
        self.assertEqual((year["id"], year["libelle"]), ("1a", "1 an"))
        self.assertEqual(market_periods.performance_periods([line])[-1].label, "1 an")


class TestMarketPeriods(unittest.TestCase):
    """Each chart gets one variant per scale its history covers."""

    def test_cards_replace_the_history_by_thinned_curves(self) -> None:
        card = market_periods.quote_cards([quote("A", 100, 500)])[0]
        self.assertNotIn("historique", card)
        self.assertEqual([period["id"] for period in card["periodes"]], ["1m", "1a"])
        month, year = card["periodes"]
        self.assertEqual(month["variation_pct"], round((500 / 470 - 1) * 100, 2))
        self.assertEqual(len(year["points"]), market_periods.MAX_CURVE_POINTS)
        self.assertEqual(year["points"][-1], ["2026-12-01", 500])

    def test_a_quote_without_history_stays_as_it_is(self) -> None:
        self.assertEqual(market_periods.quote_cards([{"nom": "A", "dernier": 1}]), [{"nom": "A", "dernier": 1}])
        self.assertEqual(market_periods.performance_periods([{"nom": "A", "dernier": 1}]), [])

    def test_24_h_of_an_exchange_traded_line_is_its_day_change(self) -> None:
        bars = [["2026-11-30T17:15", 100.0], ["2026-12-01T09:00", 102.0], ["2026-12-01T17:30", 110.0]]
        line = {"nom": "A", "dernier": 110.0, "var_jour_pct": 9.5, "historique": {"intraday": bars}}
        share, crypto = market_periods.quote_cards([{**line, "classe": "Actions"}, {**line, "classe": "Crypto"}])
        self.assertEqual(share["periodes"][0]["variation_pct"], 9.5)
        self.assertEqual(crypto["periodes"][0]["variation_pct"], 10.0)

    def test_performance_and_drawdown_are_sorted(self) -> None:
        lines = [quote("Baisse", 200, 100), quote("Hausse", 100, 200)]
        performance = market_periods.performance_periods(lines)[0].to_dict()
        self.assertEqual(performance["categories"], ["Hausse", "Baisse"])
        drawdown = market_periods.drawdown_periods(lines)[0].to_dict()
        self.assertEqual(drawdown["categories"], ["Baisse", "Hausse"])
        self.assertEqual(drawdown["valeurs"][1], 0.0)

    def test_baskets_start_together_at_100(self) -> None:
        classes = {"ETF": [quote("A", 100, 200)], "Crypto": [quote("B", 300, 150)]}
        for period in market_periods.basket_periods(classes, {"ETF": "cat-4"}):
            first_stamps = {series.points[0][0] for series in period.series}
            self.assertEqual(len(first_stamps), 1)
            self.assertTrue(all(series.points[0][1] == 100 for series in period.series))

    def test_blocks_send_their_scales_only_when_they_have_some(self) -> None:
        bars = BarsBlock(title="T", categories=[], values=[], periods=[BarsPeriod("1m", "1 mois", ["A"], [1.0])])
        expected = [{"id": "1m", "libelle": "1 mois", "categories": ["A"], "valeurs": [1.0]}]
        self.assertEqual(bars.to_dict()["periodes"], expected)
        self.assertNotIn("periodes", BarsBlock(title="T", categories=[], periods=[]).to_dict())
        self.assertNotIn("periodes", LinesBlock(title="T", series=[], periods=[]).to_dict())


if __name__ == "__main__":
    unittest.main()
