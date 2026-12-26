#!/usr/bin/env python3
"""One pictogram for the readings, an open book, wherever they appear.

The sparkles gave way to `livre` through `RK_READING_ICON`: the tab bar's « Lecture » button, the « Toutes les lectures
» tab and the header of each reading block. Offline: reads the sources.

python3 -I tests/test_reading_icon.py
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOM_UTILS_JS = ROOT / "src" / "js" / "core" / "00-dom-utils.js"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"
TAB_BAR_JS = ROOT / "src" / "js" / "core" / "04b-tab-bar.js"


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


class ReadingIconTest(unittest.TestCase):
    def setUp(self) -> None:
        self.ranketta = RANKETTA_JS.read_text(encoding="utf-8")

    def test_the_reading_icon_is_the_open_book(self) -> None:
        self.assertIn("const RK_READING_ICON = 'livre';", self.ranketta)
        icons = DOM_UTILS_JS.read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^  livre:\n    '<path d=\"M", icons, re.M)), 2, "outline and filled glyphs")

    def test_every_reading_place_uses_it(self) -> None:
        self.assertIn("icon: RK_READING_ICON, label: 'Toutes les lectures'", self.ranketta)
        self.assertIn("createIcon(RK_READING_ICON,", _js_function(self.ranketta, "rkBuildFrameHeader"))
        self.assertIn("{ label: 'Lecture', icon: RK_READING_ICON }", TAB_BAR_JS.read_text(encoding="utf-8"))

    def test_no_reading_place_keeps_the_sparkles(self) -> None:
        self.assertNotIn("sparkles", _js_function(self.ranketta, "rkBuildFrameHeader"))
        self.assertNotRegex(self.ranketta, r"icon: 'sparkles', label: 'Toutes les lectures'")
        self.assertNotIn("'sparkles'", TAB_BAR_JS.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
