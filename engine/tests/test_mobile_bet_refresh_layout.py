#!/usr/bin/env python3
"""Keep the phone refresh glyph centered and bet chips readable offline."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def rule(path: str, selector: str) -> str:
    """Find the declarations for the narrowly scoped phone rule."""
    css = (ROOT / path).read_text(encoding="utf-8")
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    if not match:
        raise AssertionError(f"Missing rule: {selector}")
    return match.group(1)


class MobileLayoutTest(unittest.TestCase):
    def test_icon_only_refresh_has_no_side_margin(self) -> None:
        css = (ROOT / "src/css/blocks/01-home.css").read_text(encoding="utf-8")
        phone_rule = "@media (max-width: 700px) {\n  body.rk .actualiser .ico"
        self.assertIn(phone_rule, css)
        self.assertIn("margin: 0;", rule("src/css/blocks/01-home.css", "body.rk .actualiser .ico"))

    def test_bet_details_and_chips_scroll_on_one_line_on_phone(self) -> None:
        path = "src/css/blocks/02-sports.css"
        css = (ROOT / path).read_text(encoding="utf-8")
        selector = "body.rk .rk-liste .tv-li.pr-ev > .rk-li-dr"
        self.assertGreater(css.index(selector), css.index("@media (max-width: 600px)"))
        chips = rule(path, selector)
        self.assertIn("grid-column: 2 / 4;", chips)
        self.assertIn("grid-row: 3;", chips)
        self.assertIn("flex-wrap: nowrap;", chips)
        self.assertIn("overflow-x: auto;", chips)
        labels = rule(path, "body.rk .rk-liste .tv-li.pr-ev .rk-li-dr > :is(.rk-etat, .chaine)")
        self.assertIn("flex: none;", labels)
        self.assertIn("white-space: nowrap;", labels)
        detail = rule(path, "body.rk .rk-liste .tv-li.pr-ev > .rk-li-tx > small")
        self.assertIn("white-space: nowrap;", detail)
        self.assertIn("overflow-x: auto;", detail)
        phone_detail = css[css.index("@media (max-width: 600px)") :]
        self.assertRegex(phone_detail, r"\.pr-ev > \.rk-li-tx > small\s*\{\s*grid-column: 2 / 4;")


if __name__ == "__main__":
    unittest.main()
