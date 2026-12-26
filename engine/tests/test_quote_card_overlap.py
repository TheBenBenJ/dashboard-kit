"""Regression tests ensuring multi-row quote cards do not overlap variation rows."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FITNESS_CSS = ROOT / "src" / "css" / "blocks" / "03-fitness.css"
MULTI_ROW = r"\.cote:has\(\.cote-echelle:not\(\.cote-axe\) ~ \.cote-echelle:not\(\.cote-axe\)\)"


class TestQuoteCardMultiRow(unittest.TestCase):
    """Keep Jour / 1 mois / 3 mois rows and plan lines separated in quote cards without `periodes`."""

    def test_multi_row_quote_cards_flow_in_separate_grid_rows(self) -> None:
        css = FITNESS_CSS.read_text(encoding="utf-8")
        self.assertRegex(
            css,
            rf"{MULTI_ROW}\s*\{{[^}}]*grid-auto-rows:\s*auto;",
        )
        self.assertRegex(
            css,
            rf"{MULTI_ROW}\s*\.lignes\s*\{{[^}}]*grid-area:\s*auto;[^}}]*grid-column:\s*1\s*/\s*-1;",
        )
        self.assertRegex(
            css,
            rf"{MULTI_ROW}\s*>\s*svg\s*\{{[^}}]*grid-area:\s*auto;[^}}]*position:\s*relative;",
        )
        self.assertRegex(
            css,
            rf"{MULTI_ROW}\s*\.cote-axe\s*\{{[^}}]*grid-area:\s*auto;",
        )


if __name__ == "__main__":
    unittest.main()
