#!/usr/bin/env python3
"""Text fields are 16 px on a phone or a touch screen, so iOS does not zoom in when one takes the focus.

iOS Safari zooms into any field under 16 px; several fields set a smaller size (some with !important). The rule sits at
the end of `src/css/blocks/95-verre.css`, the last stylesheet, and wins with !important. Offline: reads the stylesheets
only.

python3 -I tests/test_touch_input_zoom.py
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS_BLOCKS = ROOT / "src" / "css" / "blocks"
GLASS_CSS = CSS_BLOCKS / "95-verre.css"
MEDIA = "@media (max-width: 520px), (pointer: coarse) {"


class TouchInputZoomTest(unittest.TestCase):
    """The 16 px rule exists, covers every text field and comes last."""

    css = GLASS_CSS.read_text(encoding="utf-8")

    def _rule(self) -> str:
        start = self.css.rindex(MEDIA)
        return self.css[start:]

    def test_rule_covers_text_fields_at_16px(self) -> None:
        rule = self._rule()
        for field in ("input:not(", "textarea", "select"):
            self.assertIn(field, rule)
        self.assertIn("font-size: var(--fs-lg) !important;", rule)
        self.assertNotIn("[type='text']", rule, "every text-like input type is covered, not only type=text")

    def test_the_size_of_the_rule_is_at_least_16px(self) -> None:
        tokens = (ROOT / "src/css/core/00-tokens.css").read_text(encoding="utf-8")
        size = re.search(r"--fs-lg: ([\d.]+)rem;", tokens)
        self.assertGreaterEqual(float(size.group(1)) * 16, 16, "under 16 px, iOS zooms into the field")

    def test_rule_is_the_last_in_the_last_stylesheet(self) -> None:
        # the page concatenates src/css/core then src/css/blocks, each in alphabetical order (check_css_cascade.py)
        self.assertEqual(sorted(p.name for p in CSS_BLOCKS.glob("*.css"))[-1], GLASS_CSS.name)
        self.assertTrue(self._rule().rstrip().endswith("}\n}"), "nothing may follow the rule")


if __name__ == "__main__":
    unittest.main()
