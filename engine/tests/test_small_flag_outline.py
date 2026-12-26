#!/usr/bin/env python3
"""Small flags have no hairline: the rows of Sport draw them as round crests.

python3 -I tests/test_small_flag_outline.py
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPORTS_CSS = (ROOT / "src" / "css" / "blocks" / "02-sports.css").read_text(encoding="utf-8")
SPORTS_JS = (ROOT / "src" / "js" / "blocks" / "02-home-sports.js").read_text(encoding="utf-8")
RK_INFO_JS = (ROOT / "src" / "js" / "blocks" / "03b-modals-treatments-recovery.js").read_text(encoding="utf-8")


class SmallFlagOutlineTests(unittest.TestCase):
    def test_the_rows_of_sport_do_not_use_the_outlined_flag(self) -> None:
        # `.sp-drap` draws the hairline: only the crests of the Ligue 1 table still use it, and a crest has none
        calls = re.findall(r"(?<!function )sportFlag\((.*?)\)", SPORTS_JS)
        self.assertEqual(calls, ["standingLine.logo, standingLine.nom, 'sp-club'"])
        self.assertRegex(SPORTS_CSS, r"body\.rk \.sp-drap\.ecu::after \{\s*display: none;")

    def test_rk_info_is_gone(self) -> None:
        self.assertNotIn("rkInfo", RK_INFO_JS)


if __name__ == "__main__":
    unittest.main()
