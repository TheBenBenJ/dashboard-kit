#!/usr/bin/env python3
"""Reader of Apprendre: a swipe changes the card in the open sheet, it never opens the sheet again.

python3 -I tests/test_reader_paging.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
READER_JS = ROOT / "src/js/blocks/02e-learn.js"
SHEET_CSS = ROOT / "src/css/blocks/02e-learn.css"
STUBS = """
let opened = 0, options = null;
const shown = [], counts = [], swipes = [];
const area = { closest: () => ({ addEventListener: () => {} }) };
const learnTitle = (item) => item.titre;
const learnBindSwipe = (panel, go) => swipes.push(go);
const learnShowCard = (node, item) => shown.push(item.titre);
const learnNav = () => ({ update: (index) => counts.push(index) });
const rkOpenSheetModal = (given) => { opened++; options = given; given.fill(area); };
const cards = ['a', 'b', 'c'].map((titre) => ({ titre }));
"""


def _run(actions: str) -> Any:
    """What the real `learnOpenReader` did after these JavaScript actions."""
    source = READER_JS.read_text(encoding="utf-8")
    start = source.index("function learnOpenReader(")
    reader = source[start : source.index("\n}\n", start) + 3]
    code = STUBS + reader + actions + "\nconsole.log(JSON.stringify({ opened, shown, counts, swipes: swipes.length }));"
    done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
    return json.loads(done.stdout)


class ReaderPagingTest(unittest.TestCase):
    """Paging in place, and nothing that moves sideways."""

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_paging_keeps_the_sheet_and_stops_at_both_ends(self) -> None:
        found = _run(
            "learnOpenReader(cards, 0); swipes[0](-1); swipes[0](1); swipes[0](1); swipes[0](1);"
            "options.onKeyDown({ key: 'ArrowLeft' });"
        )
        self.assertEqual(found, {"opened": 1, "shown": ["a", "b", "c", "b"], "counts": [0, 1, 2, 1], "swipes": 1})

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_a_lone_card_does_not_page(self) -> None:
        found = _run("learnOpenReader(cards.slice(0, 1), 0); options.onKeyDown({ key: 'ArrowRight' });")
        self.assertEqual(found, {"opened": 1, "shown": ["a"], "counts": [0], "swipes": 1})

    def test_the_content_cannot_slide_sideways(self) -> None:
        css = SHEET_CSS.read_text(encoding="utf-8")
        body = re.search(r"\.rk-fiche-art \.rk-fiche-corps \{(.*?)\}", css, re.S)
        self.assertIsNotNone(body)
        self.assertIn("overflow-x: hidden;", body.group(1))
        self.assertIn("touch-action: pan-y;", body.group(1))


if __name__ == "__main__":
    unittest.main()
