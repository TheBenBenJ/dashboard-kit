#!/usr/bin/env python3
"""Télécommande tiles on a phone have the Home app's size.

Below 860 px the `.maison-accs` grid holds two compact tiles per row (38 px picto, name on up to two lines, the ⟳ in the
top corner); the car's command tiles (`.vt-tuiles`), which hold buttons, keep their own layout. Offline: reads
`src/css/blocks/95-verre.css` only.

python3 -I tests/test_home_compact_tiles.py
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"
PHONE_QUERY = "@media (max-width: 860px)"
TILE = ":root body.rk .maison-accs > .maison-acc-carte"


def _phone_block() -> str:
    """The phone media block that sizes the Télécommande tiles."""
    css = GLASS_CSS.read_text(encoding="utf-8")
    for match in re.finditer(re.escape(PHONE_QUERY) + r" \{\n(.*?)\n\}", css, re.S):
        if ".maison-accs" in match.group(1):
            return match.group(1)
    raise AssertionError("no phone block for .maison-accs in 95-verre.css")


def _rule(block: str, selector: str) -> str:
    """The declarations of one selector inside the block."""
    match = re.search(re.escape(selector) + r" \{([^}]*)\}", block)
    if not match:
        raise AssertionError(f"missing rule {selector}")
    return match.group(1)


class CompactHomeTilesTest(unittest.TestCase):
    def test_two_tiles_per_row_on_a_phone(self) -> None:
        grid = _rule(_phone_block(), ":root body.rk .maison-accs")
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr));", grid)

    def test_compact_tile_and_picto(self) -> None:
        block = _phone_block()
        self.assertIn("min-height: 62px;", _rule(block, TILE))
        self.assertIn("width: 38px;", _rule(block, TILE + " .tete i"))

    def test_long_name_wraps_on_two_lines(self) -> None:
        name = _rule(_phone_block(), TILE + " .tete b")
        self.assertIn("-webkit-line-clamp: 2;", name)
        self.assertIn("white-space: normal;", name)

    def test_reboot_sits_in_the_corner(self) -> None:
        self.assertIn("position: absolute;", _rule(_phone_block(), TILE + " > .maison-reboot"))

    def test_car_tiles_are_left_alone(self) -> None:
        self.assertNotIn("vt-tuile", _phone_block())


if __name__ == "__main__":
    unittest.main()
