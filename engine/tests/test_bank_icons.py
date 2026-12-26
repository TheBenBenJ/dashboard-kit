#!/usr/bin/env python3
"""Every pictogram the bank screens name is drawn: `createIcon` replaces an unknown one with a neutral drawing.

python3 -I tests/test_bank_icons.py
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

JS = Path(__file__).resolve().parent.parent / "src" / "js"
RULES = {
    "BANK_TX_ICONS": "blocks/01d-bank-tables-bets.js",
    "BANK_ICONS": "blocks/01c-budget.js",
    "ENVELOPE_ICONS": "blocks/01c-budget.js",
}


def table(source: str, name: str, closing: str) -> str:
    """The body of a constant written on several lines."""
    match = re.search(rf"^const {name} = .\n(.*?)^{re.escape(closing)};", source, re.S | re.M)
    if not match:
        raise AssertionError(f"missing table {name}")
    return match.group(1)


class BankIconsTest(unittest.TestCase):
    """The names of the rules against the drawings of the page."""

    def test_each_rule_names_a_drawing(self) -> None:
        source = "\n".join(path.read_text(encoding="utf-8") for path in page_files("js"))
        keys = {
            name: set(re.findall(r"^  '?([\w-]+)'?:", table(source, name, "}"), re.M))
            for name in ("ICONS", "FILLED_ICONS", "RK_PICTOGRAMS")
        }
        drawn = keys["ICONS"] | keys["FILLED_ICONS"] | {f"rk-{name}" for name in keys["RK_PICTOGRAMS"]}
        drawn |= set(re.findall(r"^ICONS\['([\w-]+)'\] =", source, re.M))
        for name, path in RULES.items():
            rules = table((JS / path).read_text(encoding="utf-8"), name, "]")
            with self.subTest(table=name):
                self.assertEqual(set(re.findall(r"icon: '([\w-]+)'", rules)) - drawn, set())


if __name__ == "__main__":
    unittest.main()
