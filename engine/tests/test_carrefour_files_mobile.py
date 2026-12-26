"""Offline regression tests of the actions of the Carrefour list."""

from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestCarrefourAndFilesMobile(unittest.TestCase):
    """Pin the harmonized Carrefour action pills (#161)."""

    def test_carrefour_list_uses_canonical_badge_and_primary_button(self) -> None:
        groceries = (ROOT / "src/js/blocks/01f-groceries-drive.js").read_text(encoding="utf-8")
        verre = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        self.assertIn("const count = rkStatusBadge('');", groceries)
        self.assertNotIn("el('a', 'btn plein'", groceries)
        self.assertIn("primary: true,", groceries)
        self.assertIn(":root body.rk .liste-actions > :is(.liste-compte, .rk-btn)", verre)


if __name__ == "__main__":
    unittest.main()
