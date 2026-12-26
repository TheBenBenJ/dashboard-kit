#!/usr/bin/env python3
"""Unit tests of tools/capture_demo_home.py: the demo Accueil of the captures.

python3 -I tests/test_capture_demo_home.py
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

import capture  # noqa: E402
import capture_demo_home  # noqa: E402

TODAY = datetime.date(2026, 12, 23)


class DemoHomeTest(unittest.TestCase):
    """The demo Accueil shows every card of the real one."""

    def setUp(self) -> None:
        self.day = capture._demo_data(0, True)["briefs"][0]

    def test_the_week_starts_today_with_a_weather_curve(self) -> None:
        week = capture_demo_home.demo_home_week(TODAY)
        self.assertEqual([day["num"] for day in week["jours"]], [23, 24, 25, 26, 27, 28, 29])
        self.assertEqual([day["auj"] for day in week["jours"]], [True] + [False] * 6)
        self.assertEqual(week["jours"][0]["nom"], "mercredi")
        self.assertEqual((week["meteo"]["heures"][0]["h"], week["meteo"]["heures"][-1]["h"]), ("07", "23"))

    def test_the_day_has_its_reminders_and_its_four_figures(self) -> None:
        self.assertEqual({tile["priorite"] for tile in self.day["tuiles"]}, {"haute", "moyenne", "basse"})
        self.assertEqual([item["theme"] for item in self.day["chiffres"]], ["pacing", "sante", "budget", "patrimoine"])

    def test_every_section_summed_up_by_home_has_a_reading(self) -> None:
        source = (ROOT / "src/js/blocks/02a-home-summary.js").read_text(encoding="utf-8")
        themes = {theme["id"]: theme for theme in self.day["themes"]}
        for reading in capture_demo_home.READINGS:
            self.assertIn(f"'{reading.theme}'", source)
            self.assertIn("analyse", [block["type"] for block in themes[reading.theme]["blocs"]])
        self.assertEqual(len(themes), len(self.day["themes"]), "a section is never there twice")
        self.assertNotIn("accueil", themes, "the page adds Accueil itself")

    def test_the_photos_are_served_by_the_capture(self) -> None:
        stories = [
            block["items"][0]
            for theme in self.day["themes"]
            if theme["id"] == "actu"
            for block in theme["blocs"]
            if "items" in block
        ]
        for story in stories:
            self.assertIn(b"<svg", capture_demo_home.demo_picture(story["image"]) or b"")
        self.assertIsNone(capture_demo_home.demo_picture("/status"))
        self.assertIsNone(capture_demo_home.demo_picture("/demo-photo/<script>-ffffff.svg"))


if __name__ == "__main__":
    unittest.main()
