#!/usr/bin/env python3
"""On the stadium photo of the match poster the countdown is white, in both themes.

The countdown takes the text colour of the theme; in the light theme « J-3 » came out dark on the darkened photo,
seen while checking that the photo was back. The rule for a poster with a photo must outrank the plain one and come
after it. Offline: reads the stylesheet only.

python3 -I tests/test_match_poster_countdown.py
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OVERRIDES = ROOT / "src" / "css" / "blocks" / "90-overrides.css"


class PosterCountdownTest(unittest.TestCase):
    """White countdown on the photo, written after the theme-coloured one."""

    css = OVERRIDES.read_text(encoding="utf-8")

    def test_white_on_the_photo(self) -> None:
        self.assertIn("body.rk .affiche.photo .rebours {\n  color: #fff !important;\n}", self.css)

    def test_written_after_the_theme_colour(self) -> None:
        plain = self.css.index("body.rk .affiche .rebours {\n  color: var(--rk-texte) !important;")
        self.assertLess(plain, self.css.index("body.rk .affiche.photo .rebours {"))


if __name__ == "__main__":
    unittest.main()
