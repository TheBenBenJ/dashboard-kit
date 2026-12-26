#!/usr/bin/env python3
"""The old Home tiles are gone, and the Agenda fallback panel that shared their styles stays."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
REMOVED_NAMES = (
    "IN_TILE_MODE",
    "TILE_CHOICE",
    "renderTilesGrid",
    "renderTilesSection",
    "renderBudgetMonthTile",
    "renderBudgetWeeksTile",
    "renderEasyHeartTile",
    "programRenderCompact",
    "fitWidthInBox",
    "CALENDAR_TILE_STATE",
)
REMOVED_CLASSES = ("mosaique", "bkm", "vg", "vgc", "rk-fit", "sc-vignette", "cf-vg")


def _read(folder: str, pattern: str) -> str:
    """Every source of a folder, in one text."""
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted((SRC / folder).rglob(pattern)))


class HomeTilesRemovedTest(unittest.TestCase):
    """The JavaScript is one concatenated script: a forgotten reference only breaks at run time."""

    def test_no_tile_function_nor_flag_is_left(self) -> None:
        scripts = _read("js", "*.js")
        for name in REMOVED_NAMES:
            with self.subTest(name=name):
                self.assertNotRegex(scripts, rf"\b{name}\b")

    def test_every_tile_helper_still_called_is_defined(self) -> None:
        # the investments list borrows the logo cell of the old price tiles
        scripts = _read("js", "*.js")
        called = set(re.findall(r"\b(tile[A-Z]\w*)\(", scripts))
        defined = set(re.findall(r"^function (tile[A-Z]\w*)\(", scripts, re.M))
        self.assertEqual(called - defined, set())
        self.assertIn("tileMarketLogo", defined)

    def test_no_tile_style_is_left(self) -> None:
        styles = _read("css", "*.css")
        for name in REMOVED_CLASSES:
            with self.subTest(name=name):
                self.assertNotRegex(styles, rf"\.{name}(?![\w-])")

    def test_the_agenda_fallback_panel_stays(self) -> None:
        self.assertIn("function renderAgendaPanel(", _read("js", "*.js"))
        styles = _read("css", "*.css")
        for selector in (".panneau", ".vg-texte", ".vg-meta", "body.rk .vgc-logo"):
            with self.subTest(selector=selector):
                self.assertRegex(styles, rf"(?m)^{re.escape(selector)} \{{")


if __name__ == "__main__":
    unittest.main()
