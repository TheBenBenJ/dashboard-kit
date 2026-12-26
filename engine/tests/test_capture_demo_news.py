#!/usr/bin/env python3
"""The « Actu » tab of the capture demo is as full as in production. Offline.

python3 -I tests/test_capture_demo_news.py
"""

from __future__ import annotations

import datetime
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from capture_demo_news import demo_news_theme  # noqa: E402


class DemoNewsTest(unittest.TestCase):
    """The demo holds what the page has to lay out."""

    def test_a_reading_then_two_full_lists(self) -> None:
        reading, *lists = demo_news_theme(datetime.date(2026, 12, 23))["blocs"]
        self.assertEqual(reading["type"], "analyse")
        self.assertTrue(all(point["ico"] for point in reading["points"]))
        self.assertEqual([block["titre"] for block in lists], ["France", "Monde"])
        self.assertEqual({len(block["items"]) for block in lists}, {6})
        self.assertEqual(lists[0]["items"][0]["date"], "23 déc. 7 h 40")


if __name__ == "__main__":
    unittest.main()
