#!/usr/bin/env python3
"""Unit tests for build/budget/portfolio.py and portfolio valuation in Finances / light_version.

python3 -I tests/test_portfolio.py
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build import publishing  # noqa: E402
from build.budget import portfolio  # noqa: E402

SAMPLE_LINES: list[dict[str, Any]] = [
    {
        "nom": "iShares MSCI World",
        "symbole": "IWDA.AS",
        "classe": "ETF",
        "mensualite": 250,
        "valeur": 5200.5,
        "plus_value": 300.5,
        "plus_value_pct": 6.13,
        "dernier": 5.5,
        "devise": "EUR",
        "var_jour_pct": 0.4,
        "var_1m_pct": 2.1,
        "var_3m_pct": 5.2,
    },
    {
        "nom": "Air Liquide",
        "symbole": "AI.PA",
        "classe": "Actions",
        "mensualite": 0,
        "valeur": 980.4,
        "plus_value": -19.6,
        "plus_value_pct": -1.96,
        "dernier": 160.2,
        "devise": "EUR",
        "var_jour_pct": 4.7,
        "var_1m_pct": -3.2,
        "var_3m_pct": -4.1,
    },
    {
        "nom": "Bitcoin",
        "symbole": "BTC-EUR",
        "classe": "Crypto",
        "mensualite": 50,
        "valeur": 450.1,
        "plus_value": -49.9,
        "plus_value_pct": -9.98,
        "dernier": 80000.0,
        "devise": "EUR",
        "var_jour_pct": -1.2,
        "var_1m_pct": -8.0,
        "var_3m_pct": -15.0,
    },
]


def held_quote(symbol: str, currency: str, closes: list[list[Any]], last: float) -> dict[str, Any]:
    """A collected quote with its daily closes and its last price, read on 19/12."""
    return {
        "nom": symbol,
        "symbole": symbol,
        "devise": currency,
        "classe": "ETF",
        "dernier": last,
        "horodatage": "2026-12-19T12:05",
        "historique": {"annee": closes},
    }


def statement(*symbols: str) -> dict[str, Any]:
    """A statement of Sunday 13/12: 1 000 € per line, bought 800 €."""
    lines = [
        {"nom": symbol, "symbole": symbol, "valeur": 1000.0, "plus_value": 200.0, "plus_value_pct": 25.0}
        for symbol in symbols
    ]
    return {"portefeuille_date": "2026-12-13", "lignes": lines}


class RevaluePortfolioTests(unittest.TestCase):
    """The statement's amounts follow the prices collected since."""

    def test_value_follows_the_price_since_the_last_close_before_the_statement(self) -> None:
        closes = [["2026-12-10", 90.0], ["2026-12-11", 100.0], ["2026-12-14", 120.0]]
        line = portfolio.revalue_portfolio([held_quote("A", "EUR", closes, 110.0)], statement("A"))[0]
        self.assertEqual((line["valeur"], line["plus_value"], line["plus_value_pct"]), (1100.0, 300.0, 37.5))

    def test_a_stale_value_copied_by_the_collector_is_replaced(self) -> None:
        quote = {**held_quote("A", "EUR", [["2026-12-11", 100.0]], 110.0), "valeur": 5.0, "plus_value": 1.0}
        self.assertEqual(portfolio.revalue_portfolio([quote], statement("A"))[0]["valeur"], 1100.0)

    def test_a_dollar_line_follows_the_exchange_rate(self) -> None:
        quotes = [
            held_quote("R", "USD", [["2026-12-13", 2.0]], 2.2),
            held_quote("EURUSD=X", "USD", [["2026-12-11", 1.0]], 1.1),
        ]
        revalued = portfolio.revalue_portfolio(quotes, statement("R"))
        self.assertEqual(revalued[0]["valeur"], 1000.0)
        self.assertNotIn("valeur", revalued[1])

    def test_an_unknown_reference_price_keeps_the_statement_value(self) -> None:
        too_recent = {**held_quote("A", "EUR", [["2026-12-14", 100.0]], 110.0), "valeur": 1000.0}
        no_rate = {**held_quote("R", "USD", [["2026-12-13", 2.0]], 2.2), "valeur": 1000.0}
        for quote in (too_recent, no_rate):
            self.assertEqual(portfolio.revalue_portfolio([quote], statement("A", "R")), [quote])
        undated = {**statement("A"), "portefeuille_date": None}
        self.assertEqual(portfolio.revalue_portfolio([too_recent], undated), [too_recent])

    def test_reading_point_shows_the_price_day_and_names_the_statement(self) -> None:
        quote = held_quote("A", "EUR", [["2026-12-11", 100.0]], 110.0)
        lines = portfolio.revalue_portfolio([quote], statement("A"))
        point = portfolio.portfolio_point(lines, "13/12/2026").to_dict()
        self.assertEqual(" ".join(point["valeur"].split()), "1 100,00 €")
        self.assertIn("au 19/12/2026", point["sous"])
        self.assertIn("relevé Revolut du 13/12/2026", point["texte"])


class PortfolioWorthTests(unittest.TestCase):
    """The total Patrimoine counts: the one of Investissement, never short of a line."""

    def test_the_worth_follows_the_prices(self) -> None:
        quotes = [held_quote(symbol, "EUR", [["2026-12-11", 100.0]], 110.0) for symbol in ("A", "B")]
        self.assertEqual(portfolio.portfolio_worth(quotes, statement("A", "B")), 2200.0)

    def test_a_line_without_quote_keeps_its_statement_value(self) -> None:
        quotes = [held_quote("A", "EUR", [["2026-12-11", 100.0]], 110.0)]
        self.assertEqual(portfolio.portfolio_worth(quotes, statement("A", "B")), 2100.0)

    def test_no_held_line_gives_no_worth(self) -> None:
        self.assertIsNone(portfolio.portfolio_worth([], {}))


class PortfolioHelpersTests(unittest.TestCase):
    """Formatting, aggregation, chart blocks, and table columns for valued portfolio lines."""

    def test_euros_exact_and_date_label(self) -> None:
        self.assertEqual(portfolio.euros_exact(12345.6), "12 345,60 €")
        self.assertEqual(portfolio.euros_exact(123.4, signed=True), "+123,40 €")
        self.assertEqual(portfolio.euros_exact(-45.6, signed=True), "\u221245,60 €")
        self.assertEqual(portfolio.portfolio_date_label({"portefeuille_date": "2026-12-01"}), "01/12/2026")
        self.assertEqual(portfolio.portfolio_date_label({}), "")

    def test_portfolio_totals_and_reading_point(self) -> None:
        total_val, total_pnl, total_pct = portfolio.portfolio_totals(SAMPLE_LINES)
        self.assertAlmostEqual(total_val, 6631.0, places=2)
        self.assertAlmostEqual(total_pnl, 231.0, places=2)
        self.assertAlmostEqual(total_pct, 231.0 / (6631.0 - 231.0) * 100, places=2)

        point = portfolio.portfolio_point(SAMPLE_LINES, "01/12/2026").to_dict()
        self.assertEqual(point["titre"], "Portefeuille Revolut.")
        self.assertEqual(point["ton"], "bon")
        self.assertEqual(point["valeur"], "6 631,00 €")
        self.assertIn("+231,00 €", point["sous"])
        self.assertIn("01/12/2026", point["texte"])

    def test_portfolio_charts_block_contains_allocation_and_pnl_bars(self) -> None:
        block = portfolio.portfolio_charts_block(SAMPLE_LINES).to_dict()
        self.assertEqual(block["type"], "deux")
        donut, bars = block["blocs"]
        self.assertEqual(donut["type"], "anneau")
        self.assertEqual([seg["nom"] for seg in donut["segments"]], ["ETF", "Actions", "Crypto"])
        self.assertEqual(bars["type"], "barres")
        self.assertEqual(bars["categories"], ["iShares MSCI World", "Air Liquide", "Bitcoin"])

    def test_market_lines_table_includes_valuation_and_dash_for_zero_plan(self) -> None:
        table = portfolio.market_lines_table(SAMPLE_LINES).to_dict()
        self.assertEqual(
            [col["libelle"] for col in table["colonnes"]][:5],
            ["Ligne", "Classe", "Valeur", "Latente", "Plan / mois"],
        )
        shares_row = next(row for row in table["lignes"] if row[0] == "Air Liquide")
        self.assertEqual(shares_row[2], "980,40 €")
        self.assertIn("\u221219,60 €", shares_row[3])
        self.assertEqual(shares_row[4], "\u2014")

    def test_enrich_market_quotes_overlays_missing_valuation_fields(self) -> None:
        quotes = [{"symbole": "AI.PA", "nom": "Air Liquide", "dernier": 160.2}]
        cfg_lines = [{"symbole": "AI.PA", "classe": "Actions", "mensualite": 0, "valeur": 980.4, "plus_value": -19.6}]
        enriched = portfolio.enrich_market_quotes(quotes, cfg_lines)
        self.assertEqual(enriched[0]["valeur"], 980.4)
        self.assertEqual(enriched[0]["classe"], "Actions")

    def test_light_version_redacts_portfolio_valuation_fields(self) -> None:
        day = {
            "date": "mardi 1er décembre",
            "genere_a": "2026-12-01T16:30",
            "meteo": "12°",
            "tuiles": [],
            "sources": ["Boursorama"],
            "themes": [
                {
                    "id": "finances",
                    "titre": "Finances",
                    "resume": None,
                    "blocs": [
                        {
                            "type": "cours",
                            "titre": "Mon portefeuille",
                            "items": [
                                {
                                    "nom": "Air Liquide",
                                    "dernier": 160.2,
                                    "mensualite": 0,
                                    "valeur": 980.4,
                                    "plus_value": -19.6,
                                    "plus_value_pct": -1.96,
                                    "valorise_le": "2026-12-01T16:30",
                                }
                            ],
                        }
                    ],
                }
            ],
        }
        light = publishing.light_version(day)
        cours = light["themes"][0]["blocs"][0]
        self.assertEqual(cours["titre"], "Cours suivis")
        item = cours["items"][0]
        for secret in ("mensualite", "valeur", "plus_value", "plus_value_pct", "valorise_le"):
            self.assertNotIn(secret, item)


if __name__ == "__main__":
    unittest.main()
