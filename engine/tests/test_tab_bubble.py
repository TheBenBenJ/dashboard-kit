#!/usr/bin/env python3
"""The moving bubble of the phone tab bar (src/js/core/04e-tab-bubble.js); its glass is in test_glass_lens.py.

python3 -I tests/test_tab_bubble.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LENS_JS = (ROOT / "src/js/core/04d-glass-lens.js").read_text(encoding="utf-8")
BUBBLE_JS = (ROOT / "src/js/core/04e-tab-bubble.js").read_text(encoding="utf-8")
BAR_CSS = (ROOT / "src/css/blocks/92-tab-bar.css").read_text(encoding="utf-8")
GLASS_CSS = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")


class TabBarGlassTest(unittest.TestCase):
    """What lies over what in the bar."""

    def test_the_veil_lies_over_the_bent_copies_and_under_the_buttons(self) -> None:
        self.assertRegex(BAR_CSS, r"\.rk-tb-capsule::before,\s+body\.rk \.rk-tb-bubble,\s+[^{]*\{\s*z-index: 1;")
        self.assertIn("capsule.prepend(host);", LENS_JS)


class TabBubbleTest(unittest.TestCase):
    """The bubble glides from one group to the next and follows the finger."""

    def test_a_drag_opens_only_when_the_finger_lifts(self) -> None:
        move = re.search(r"'pointermove'.*?\n  \}\);", BUBBLE_JS, re.S)
        self.assertIsNotNone(move)
        self.assertNotIn(".click()", move.group(0))
        self.assertNotIn("open(", move.group(0))
        self.assertIn("open(isOnScreen ? null : carried);", BUBBLE_JS)

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_the_bubble_stays_under_the_finger_within_the_bar(self) -> None:
        # four buttons of 90 px, from 10: the middle of the second one, between two buttons, then past both ends
        rank = re.search(r"^function tabBubbleRankAt\(.*?^}\n", BUBBLE_JS, re.S | re.M)
        self.assertIsNotNone(rank)
        code = rank.group(0) + "const at = (x) => tabBubbleRankAt({ x, left: 10, width: 360, count: 4 });"
        code += "console.log(JSON.stringify([145, 190, -50, 900].map(at)));"
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(json.loads(result.stdout), [1, 1.5, 0, 3])

    def test_only_a_carried_bubble_is_clear(self) -> None:
        self.assertIn("capsule.classList.add('rk-tb-carried');", BUBBLE_JS)
        self.assertIn("capsule.classList.remove('rk-tb-held', 'rk-tb-carried');", BUBBLE_JS)
        rule = re.search(r"\.rk-tb-carried > \.rk-tb-bubble \{([^}]*)\}", GLASS_CSS)
        self.assertIsNotNone(rule)
        self.assertIn("background-color: var(--tb-carried);", rule.group(1))

    def test_the_glide_stops_with_reduced_motion(self) -> None:
        self.assertIn("prefers-reduced-motion: reduce", BAR_CSS)


if __name__ == "__main__":
    unittest.main()
