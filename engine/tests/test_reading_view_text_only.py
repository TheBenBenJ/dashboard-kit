#!/usr/bin/env python3
"""The « Lecture » view shows every reading as text, with no mini-graph.

`renderAnalysisText` drops the points' `viz` from a copy of the block, so the Traitement (pacing) and run readings keep
their graphs in their own section. Offline: runs the functions in node.

python3 -I tests/test_reading_view_text_only.py
"""

from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANALYSIS_JS = ROOT / "src" / "js" / "blocks" / "01e-analysis-charts.js"
LEARN_JS = ROOT / "src" / "js" / "blocks" / "02e-learn.js"


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


class ReadingViewTextOnlyTest(unittest.TestCase):
    """`renderAnalysisText` and the reader of the « Lecture » view."""

    def test_points_lose_their_graph_and_the_block_keeps_it(self) -> None:
        source = ANALYSIS_JS.read_text(encoding="utf-8")
        script = (
            "let isTitleRemoved = false, tagged = null;\n"
            "const rkReadingSection = (block) => { tagged = block.titre; };\n"
            "const title = { remove: () => { isTitleRemoved = true; } };\n"
            "const renderAnalysisBlock = (block) => ({ ...block, querySelector: () => title });\n"
            + _js_function(source, "renderAnalysisText")
            + "const block = {titre: 'Pacing', points: [{titre: 'Charge.', valeur: '42', "
            "action: {libelle: 'Remplir'}, viz: {type: 'barres'}},"
            " {titre: 'Palier.'}]};\n"
            "const shown = renderAnalysisText(block);\n"
            "console.log(JSON.stringify({shown, isTitleRemoved, tagged, kept: block.points[0].viz}));"
        )
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        output = json.loads(result.stdout)
        self.assertEqual([point["viz"] for point in output["shown"]["points"]], [None, None])
        self.assertEqual(output["shown"]["points"][0]["valeur"], "42")
        self.assertIsNone(output["shown"]["points"][0]["action"])
        self.assertTrue(output["shown"]["isFull"])
        self.assertTrue(output["isTitleRemoved"], "the reader already shows it")
        self.assertEqual(output["tagged"], "Pacing", "the section is read from the block itself, not from its copy")
        self.assertEqual(output["kept"], {"type": "barres"})

    def test_the_reader_renders_text_only(self) -> None:
        card = _js_function(LEARN_JS.read_text(encoding="utf-8"), "learnReading")
        self.assertIn("renderAnalysisText(item.lecture)", card)
        self.assertNotIn("renderAnalysisBlock(", card)


if __name__ == "__main__":
    unittest.main()
