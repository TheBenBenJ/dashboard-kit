#!/usr/bin/env python3
"""The top of the phone screen stays clear of the iOS status bar and of the blur below it.

« Des fois le haut du Dashboard prend l'encoche en haut », with an iPhone screenshot: the page started at the very top
of the screen, the logo under the clock, the tabs in the blur iOS adds. The background of that screenshot shows that
`env(safe-area-inset-top)` was 59 px; it is 0 in the usual state. The lengths of the style sheets are computed here in
both states. Offline; no iPhone.

python3 -I tests/test_top_clear.py
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from parts import installed  # noqa: E402

BLOCKS = ROOT / "src" / "css" / "blocks"
GLASS_CSS = (BLOCKS / "95-verre.css").read_text(encoding="utf-8")
STATUS_BAR_PX = 59
"""Measured on the screenshot: the blur is gone 82 px from the top of the screen."""
BLUR_END_PX = 82
PICTURE_PX = 30
"""What touches the top of the screen on a phone: style sheet, selector and property."""
TOP_LAYERS = (
    ("src/css/blocks/01-home.css", "body.rk .rk-lecteur", "padding"),
    ("addons/admin/css/07-admin-tickets.css", "body.rk .sy-sch-b.sur", "padding-top"),
    ("addons/admin/css/07-admin-tickets.css", "body.rk .tk-visu", "padding"),
    ("addons/admin/css/07-admin-tickets.css", "body.rk .tk-visu .rk-f-x", "top"),
    ("src/css/blocks/07g-section-chat.css", "body.rk .cx", "padding"),
    ("src/css/blocks/08-stand.css", ":root body.rk .sk", "padding"),
)


def _declared(css: str, selector: str, name: str) -> list[str]:
    """Every value `selector` gives to `name`, in the order of the sheet."""
    rules = re.findall(r"(?:^|[}{/])\s*" + re.escape(selector) + r" \{([^{}]*)\}", css)
    values = [re.search(rf"(?:^|[;\s/]){re.escape(name)}:([^;]+);", rule) for rule in rules]
    return [value.group(1).replace("!important", "").strip() for value in values if value]


def _px(value: str, status_bar: int) -> float:
    """Computes a CSS length in px when iOS gives `status_bar` as the top inset."""
    clear = _declared(GLASS_CSS, ":root body.rk", "--rk-top-clear")[0]
    formula = value.replace("var(--rk-top-clear)", clear).replace("env(safe-area-inset-top, 0px)", str(status_bar))
    formula = formula.replace("calc", "").replace("px", "")
    return float(eval(formula, {"__builtins__": {}, "min": min}))  # noqa: S307


class TopClearTest(unittest.TestCase):
    """The header of a phone, in both places iOS puts the page."""

    def setUp(self) -> None:
        phone = GLASS_CSS[GLASS_CSS.index("/* Phone: the desktop bar, tighter. */") :]
        self.padding = _declared(phone, ":root body.rk .page .rk-barre", "padding-top")[0]
        self.height = _declared(phone, ":root body.rk .page .rk-barre", "min-height")[0]
        self.tabs = _declared(phone, ":root body.rk .page .rk-onglets", "top")[0]
        self.mask = _declared(phone, ":root body.rk header.tete::after", "--v-head")[1]

    def test_nothing_moves_when_the_page_starts_under_the_status_bar(self) -> None:
        header = [_px(value, 0) for value in (self.padding, self.height, self.tabs, self.mask)]
        self.assertEqual(header, [6, 48, 56, 103])

    def test_logo_and_tabs_stay_out_of_the_blur_when_the_page_starts_at_the_top(self) -> None:
        line = _px(self.tabs, STATUS_BAR_PX) - _px(self.padding, STATUS_BAR_PX) - 6
        picture_top = _px(self.padding, STATUS_BAR_PX) + (line - PICTURE_PX) / 2
        self.assertGreaterEqual(picture_top, BLUR_END_PX)
        self.assertGreater(_px(self.tabs, STATUS_BAR_PX), picture_top + PICTURE_PX)

    def test_the_header_moves_as_one_block(self) -> None:
        moved = {
            _px(value, STATUS_BAR_PX) - _px(value, 0) for value in (self.padding, self.height, self.tabs, self.mask)
        }
        self.assertEqual(len(moved), 1)

    def test_what_covers_the_screen_starts_from_the_same_place(self) -> None:
        for sheet, selector, name in installed(TOP_LAYERS):
            with self.subTest(selector=selector, name=name):
                values = _declared((ROOT / sheet).read_text(encoding="utf-8"), selector, name)
                self.assertTrue(any("var(--rk-top-clear)" in value for value in values), values)


if __name__ == "__main__":
    unittest.main()
