#!/usr/bin/env python3
"""The phone's icon-only route button centres its arrow.

On the phone the « Itinéraire » button keeps its pictogram only (the word at font-size 0). The button's 6 px gap still
separated the arrow from that empty word, which pushed the arrow 3 px left, and the filled `navigation` outline is not
centred in its 256-unit box. Offline: reads the stylesheet and the glyph.

python3 -I tests/test_route_button_centre.py
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLISH_CSS = ROOT / "src" / "css" / "blocks" / "89-polish.css"
DOM_UTILS_JS = ROOT / "src" / "js" / "core" / "00-dom-utils.js"
FILLED_BOX = 256


def _phone_block() -> str:
    """The phone media block of the route button in 89-polish.css."""
    css = POLISH_CSS.read_text(encoding="utf-8")
    start = css.index("@media (max-width: 600px) {\n  body.rk .jour-agenda .sem-jour .pt > time > .itin {")
    return css[start : css.index("\n}\n", start)]


def _outline_offset() -> float:
    """How far right and down the centre of the filled `navigation` outline sits from its box's centre, in %."""
    source = DOM_UTILS_JS.read_text(encoding="utf-8")
    glyph = re.search(r"\n  navigation:\n    '<path d=\"([^\"]+)\"", source)
    assert glyph
    right_most = float(re.match(r"M(\d+(?:\.\d+)?),", glyph.group(1))[1])  # M248,121.58
    tip = 41  # the arrow's tip, at (41, 41): the outline spans 41 → 248 on both axes
    centre = (right_most + tip) / 2
    return (centre - FILLED_BOX / 2) / FILLED_BOX * 100


class RouteButtonTest(unittest.TestCase):
    def test_the_hidden_word_takes_no_gap(self) -> None:
        self.assertRegex(_phone_block(), r"\.pt > time > \.itin \{[^}]*\bgap: 0;")

    def test_the_arrow_moves_back_to_the_centre(self) -> None:
        shift = re.search(r"\.itin \.ico \{\s*transform: translate\((-[\d.]+)%, (-[\d.]+)%\);", _phone_block())
        self.assertIsNotNone(shift)
        self.assertEqual(shift.group(1), shift.group(2))
        self.assertAlmostEqual(-float(shift.group(1)), _outline_offset(), delta=0.5)


if __name__ == "__main__":
    unittest.main()
