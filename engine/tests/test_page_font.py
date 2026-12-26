#!/usr/bin/env python3
"""The page's font comes with its stylesheet: no other site is asked before the first screen shows.

python3 -I tests/test_page_font.py
"""

from __future__ import annotations

import base64
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build.assemble import STYLE_FILES, assemble_template  # noqa: E402
from build.shell_assets import build_shell_assets  # noqa: E402


class PageFontTests(unittest.TestCase):
    def test_the_stylesheet_carries_the_font(self) -> None:
        css = build_shell_assets(ROOT).css_bytes.decode("utf-8")
        for name in ("geist-latin.woff2", "geist-latin-ext.woff2"):
            self.assertIn(base64.b64encode((ROOT / "assets/fonts" / name).read_bytes()).decode("ascii"), css)
        self.assertFalse([marker for marker in STYLE_FILES if marker in css])

    def test_the_page_asks_no_site_for_a_font(self) -> None:
        shell = build_shell_assets(ROOT).shell_html_bytes.decode("utf-8")
        for page in (shell, assemble_template(ROOT)):
            self.assertNotIn("fonts.googleapis.com", page)
            self.assertNotIn("fonts.gstatic.com", page)

    def test_the_licence_travels_with_the_font(self) -> None:
        self.assertIn("SIL Open Font License", (ROOT / "assets/fonts/OFL.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
