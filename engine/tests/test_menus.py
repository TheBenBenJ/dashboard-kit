#!/usr/bin/env python3
"""Drop-down menus and top-bar alerts (src/js/core/04c-menus.js): one row drawing, no button inside a button."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from parts import HAS_ADMIN  # noqa: E402

MENUS_JS = (ROOT / "src/js/core/04c-menus.js").read_text(encoding="utf-8")
HEADER_JS = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
MENUS_CSS = (ROOT / "src/css/core/05a-menus.css").read_text(encoding="utf-8")
ALERT_WRITERS = ("src/js/blocks/05-home-control.js", *(["addons/admin/js/11-tickets.js"] if HAS_ADMIN else []))


class MenusTest(unittest.TestCase):
    """What the menus must keep, whatever their look."""

    def test_the_profile_menu_is_beside_its_button(self) -> None:
        """A menu inside the button would nest buttons."""
        self.assertIn("rkAttachMenu(wrapper, pill, menu, onOpen)", HEADER_JS)
        self.assertNotIn("pill.appendChild(menu)", HEADER_JS)

    def test_both_menus_use_the_same_rows(self) -> None:
        """The profile menu and the block menu share rkBuildMenuRow."""
        self.assertIn("rkBuildMenuRow(menu", HEADER_JS)
        self.assertIn("rkBuildMenuRow(menu", MENUS_JS)

    def test_the_alerts_stay_left_of_the_profile(self) -> None:
        """insertBefore needs a direct child of the bar: the wrapper, no longer the button."""
        for name in ALERT_WRITERS:
            source = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("filters.querySelector('.rk-moi-w')", source, name)
            self.assertNotIn("querySelector('.rk-moi-pil')", source, name)

    def test_the_state_is_announced_and_escape_closes(self) -> None:
        """The keyboard and screen readers follow the menu."""
        self.assertIn("'aria-expanded'", MENUS_JS)
        self.assertIn("'Escape'", MENUS_JS)
        self.assertIn("setAttribute('role', 'switch')", MENUS_JS)

    def test_counts_are_grey_text(self) -> None:
        """No amber left in the menus, and the opening respects reduced motion."""
        self.assertNotRegex(MENUS_CSS, re.compile("ambre|orange"))
        self.assertIn("prefers-reduced-motion: reduce", MENUS_CSS)


if __name__ == "__main__":
    unittest.main()
