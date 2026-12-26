#!/usr/bin/env python3
"""The squad/lineups card uses the bundled football pitch grass image offline; the stadium stays recognizable."""

from __future__ import annotations

import base64
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

from build.assemble import FOOTBALL_PITCH_MARKER, assemble_template  # noqa: E402
from build.shell_assets import build_shell_assets  # noqa: E402


class ComposPitchBackdropTest(unittest.TestCase):
    @needs("assets/sports/football-pitch.jpg")
    def test_pitch_image_is_bundled_in_both_page_formats(self) -> None:
        image = base64.b64encode((ROOT / "assets/sports/football-pitch.jpg").read_bytes()).decode("ascii")
        assembled = assemble_template(ROOT)
        assets = build_shell_assets(ROOT)
        self.assertIn(image, assembled)
        self.assertNotIn(FOOTBALL_PITCH_MARKER, assembled)
        self.assertIn(image.encode(), assets.css_bytes)
        self.assertNotIn(FOOTBALL_PITCH_MARKER.encode(), assets.css_bytes)

    def test_backdrop_has_light_and_dark_styles(self) -> None:
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        self.assertIn(":root body.rk .carte.compos::before", css)
        self.assertIn(":root[data-theme='dark'] body.rk .carte.compos::before", css)
        block = css.split(":root body.rk .carte.compos::before", 1)[1].split("}", 1)[0]
        self.assertIn(FOOTBALL_PITCH_MARKER, block)
        self.assertIn("blur(", block)

    def test_match_stadium_backdrop_uses_lighter_blur(self) -> None:
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        selector = ":root body.rk .carte.affiche.rk-fond-img:not(.rk-fond-logo)::before"
        self.assertIn(selector, css)
        self.assertIn(":root[data-theme='dark'] body.rk .carte.affiche.rk-fond-img:not(.rk-fond-logo)::before", css)
        block = css.split(selector, 1)[1].split("}", 1)[0]
        self.assertIn("blur(6px)", block)


if __name__ == "__main__":
    unittest.main()
