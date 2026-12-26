#!/usr/bin/env python3
"""Unit tests of tools/capture_demo_finances.py: the demo Finances tab of the captures.

python3 -I tests/test_capture_demo_finances.py
"""

from __future__ import annotations

import datetime
import os
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
for folder in (ROOT, ROOT / "tools"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import capture  # noqa: E402
import capture_demo_finances  # noqa: E402

TODAY = datetime.date(2026, 12, 2)
SCALE_IDS = ["24h", "1s", "1m", "1a", "5a"]


class DemoFinancesTest(unittest.TestCase):
    """The demo shows every scale, one line too short for 5 years, and always the same figures."""

    def setUp(self) -> None:
        theme = capture_demo_finances.demo_finances_theme(TODAY)
        _, monthly, self.quotes, bars, self.marks, *_ = theme["blocs"]
        self.curves = monthly["blocs"][1]
        self.performance, self.drawdown = bars["blocs"]

    def test_every_block_offers_the_five_scales(self) -> None:
        for block in (self.curves, self.performance, self.drawdown, *self.quotes["items"]):
            self.assertEqual([period["id"] for period in block["periodes"]], SCALE_IDS)

    def test_the_lines_are_valued_and_the_landmarks_are_not(self) -> None:
        self.assertTrue(all(item["valeur"] for item in self.quotes["items"]))
        self.assertFalse(any("valeur" in item for item in self.marks["items"]))

    def test_the_recent_line_says_since_when(self) -> None:
        labels = {item["nom"]: item["periodes"][-1]["libelle"] for item in self.quotes["items"]}
        self.assertEqual((labels["ETF Monde"], labels["ETF Récent"]), ("5 ans", "Depuis 2024"))
        self.assertNotIn("ETF Récent", self.performance["periodes"][-1]["categories"])

    def test_the_same_day_gives_the_same_theme(self) -> None:
        first, second = (capture_demo_finances.demo_finances_theme(TODAY) for _ in range(2))
        self.assertEqual(first, second)

    def test_only_the_rich_demo_gets_the_tab(self) -> None:
        def ids(data: dict[str, Any]) -> list[str]:
            return [theme["id"] for theme in data["briefs"][0]["themes"]]

        self.assertIn("finances", ids(capture._demo_data(0, True)))
        self.assertNotIn("finances", ids(capture._demo_data(0, False)))


if __name__ == "__main__":
    unittest.main()
