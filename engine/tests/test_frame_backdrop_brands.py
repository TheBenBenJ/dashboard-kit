#!/usr/bin/env python3
"""A blurred logo covers its whole frame; the Sport cards have a halo and no logo.

« le flou il doit prendre tout l'espace » still holds for every logo left behind a card. The blocks of Sport lost theirs
with proposal A: the Bleus, Formula 1 and MMA wear the colour of their poster. Offline: reads the sources only.

python3 -I tests/test_frame_backdrop_brands.py
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"
HOME_CSS = ROOT / "src" / "css" / "blocks" / "01-home.css"
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"
SPORTS_JS = ROOT / "src" / "js" / "blocks" / "02-home-sports.js"


class FrameBackdropBrandsTest(unittest.TestCase):
    """No logo behind the blocks of Sport; the other logos fill their frame."""

    def test_no_sport_block_has_a_logo_behind_it(self) -> None:
        self.assertNotIn("RK_FRAME_BACKDROP_TYPES", RANKETTA_JS.read_text(encoding="utf-8"))
        self.assertNotIn("rkPaintBackdrop(", SPORTS_JS.read_text(encoding="utf-8"))
        home_css = HOME_CSS.read_text(encoding="utf-8")
        for rule in (".sp-bleus.rk-fond-img", "[data-type='mma'].rk-fond-img", "--logo-grow"):
            with self.subTest(rule=rule):
                self.assertNotIn(rule, home_css)

    def test_frame_logo_backdrops_cover_the_entire_card(self) -> None:
        glass_css = GLASS_CSS.read_text(encoding="utf-8")
        for selector in (
            ".rk-fond-lueur",
            ".rk-market-reading-backdrop",
            ".rk-wealth-reading-backdrop",
            ".rk-freelance-reading-backdrop",
            ".rk-inbox-backdrop",
        ):
            self.assertIn(selector, glass_css)
        self.assertNotIn("background-size: contain;", glass_css)


if __name__ == "__main__":
    unittest.main()
