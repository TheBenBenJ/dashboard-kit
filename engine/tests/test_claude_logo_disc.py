#!/usr/bin/env python3
"""The Claude logo fills its mark as a clean disc.

The logo is claude.ai's favicon, an orange tile: inside the white brand mark it left a thin white rim, where the other
agents' logos sit inside the mark. The polish layer drops the mark's background for that image and lets the image fill
the mark, round. Offline: reads the stylesheet only.

python3 -I tests/test_claude_logo_disc.py
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POLISH = ROOT / "src" / "css" / "blocks" / "89-polish.css"
CLAUDE_IMAGE = r"img\[src\*='domain=claude\.ai'\]"


def _rule(selector_pattern: str) -> str:
    """The declarations of the rule whose selector matches."""
    match = re.search(selector_pattern + r"\s*\{([^}]*)\}", POLISH.read_text(encoding="utf-8"))
    if not match:
        raise AssertionError(f"no rule {selector_pattern}")
    return match.group(1)


class ClaudeLogoDiscTest(unittest.TestCase):
    """No white rim around the orange tile: the mark is see-through and the image fills it, round."""

    def test_the_mark_behind_the_claude_logo_is_see_through(self) -> None:
        rule = _rule(r":root body\.rk \.rk-marque:has\(> " + CLAUDE_IMAGE + r"\)")
        self.assertIn("background: transparent;", rule)
        self.assertIn("box-shadow: none;", rule)

    def test_the_claude_logo_fills_the_mark_as_a_disc(self) -> None:
        rule = _rule(r":root body\.rk \.rk-marque > " + CLAUDE_IMAGE)
        for declaration in ("width: 100%;", "height: 100%;", "border-radius: 50%;"):
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, rule)


if __name__ == "__main__":
    unittest.main()
