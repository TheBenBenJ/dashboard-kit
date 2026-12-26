#!/usr/bin/env python3
"""The sheet of a bet says it in one sentence, then in a plain list."""

from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BETS_JS = (ROOT / "src/js/blocks/01d-bank-tables-bets.js").read_text(encoding="utf-8")
NBSP = "\u00a0"


def _js_function(name: str) -> str:
    """The source of a top-level function of the bets module."""
    match = re.search(rf"^function {name}\(.*?^}}\n", BETS_JS, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _run(expression: str) -> Any:
    """The value of a JavaScript expression that calls the text functions of the sheet."""
    names = ("betFormatNumber", "betEdgeText", "betHeadline", "betSheetRows")
    script = "const BET_PERCENT = 100;\n" + "".join(_js_function(name) for name in names)
    script += f"console.log(JSON.stringify({expression}));"
    return json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)


class BetSheetTest(unittest.TestCase):
    """The words of the sheet, and what it no longer draws."""

    def test_the_edge_is_said_in_words(self) -> None:
        self.assertEqual(
            _run("[0.064, -0.09, 0.001, null].map(betEdgeText)"),
            [
                f"6{NBSP}% de plus que la cote juste",
                f"9{NBSP}% de moins que la cote juste",
                "au niveau de la cote juste",
                "",
            ],
        )

    def test_the_bet_is_one_sentence_even_without_odds(self) -> None:
        with_odds = "betHeadline({pari: 'moins de 2,5 buts', cote: 1.9, operateur: 'Betclic'})"
        self.assertEqual(_run(with_odds), f"Moins de 2,5 buts, à{NBSP}1,90 chez Betclic")
        self.assertEqual(_run("betHeadline({pari: 'match nul', cote: null})"), "Match nul")

    def test_the_rows_keep_every_figure_and_leave_the_unknown_ones_empty(self) -> None:
        rows = _run(
            "betSheetRows({cote_juste: 2.02, p: 0.495, confiance: 'moyenne', autres: [['Winamax', 2.1]],"
            " a_verifier: 'À vérifier : les compositions, vers 20 h.'})"
        )
        self.assertEqual(
            {row["label"]: row["value"] for row in rows},
            {
                "Cote juste": "2,02",
                "Chances estimées": f"50{NBSP}%",
                "Confiance": "Moyenne",
                "Ailleurs": "Winamax 2,10",
                "À vérifier": "Les compositions, vers 20 h",
            },
        )
        self.assertEqual({row["value"] for row in _run("betSheetRows({})")}, {""})

    def test_nothing_unfolds_and_the_analysis_has_its_own_sheet(self) -> None:
        self.assertNotIn("'details'", _js_function("betFillSheet"))
        self.assertIn("{ list: true }", _js_function("betFillSheet"))
        self.assertIn("openBetDetailModal(options)", _js_function("betBuildSheetFooter"))
        self.assertIn("betAppendAnalysis", _js_function("openBetDetailModal"))
        self.assertNotIn("rkKpiBanner", BETS_JS.split("function betFormatNumber", 1)[1])


if __name__ == "__main__":
    unittest.main()
