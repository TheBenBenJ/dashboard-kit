#!/usr/bin/env python3
"""Unit tests of tools/capture_demo_inbox.py: the demo « À traiter » tab of the captures.

python3 -I tests/test_capture_demo_inbox.py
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
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import capture  # noqa: E402
import capture_demo_inbox  # noqa: E402

TODAY = datetime.date(2026, 12, 23)


class DemoInboxTest(unittest.TestCase):
    """The demo shows what the page has to hold: several apps, every priority, and an agenda around today."""

    def setUp(self) -> None:
        self.reading, self.items, self.agenda = capture_demo_inbox.demo_inbox_theme(TODAY)["blocs"]

    def test_the_blocks_are_those_of_the_real_page(self) -> None:
        self.assertEqual(
            [self.reading["sur_titre"], self.items["titre"], self.agenda["titre"]],
            ["Lecture du jour", "Mails et messages", "Agenda"],
        )

    def test_the_items_cover_the_apps_and_the_priorities(self) -> None:
        items = self.items["items"]
        self.assertEqual({item["app"] for item in items}, {"Gmail", "WhatsApp", "Messages", "Téléphone"})
        self.assertEqual({item["priorite"] for item in items}, {"haute", "moyenne", "basse"})
        self.assertEqual(len({item["cle"] for item in items}), len(items))
        self.assertEqual(items[0]["meta"], "Chronopost · aujourd’hui")
        self.assertEqual(items[-1]["meta"], "Orange · 20 déc")

    def test_the_agenda_is_in_order_and_holds_today(self) -> None:
        dates = [day["date"] for day in self.agenda["calendrier"]]
        self.assertEqual(dates, sorted(set(dates)))
        self.assertIn(TODAY.isoformat(), dates)
        self.assertIn(TODAY.isoformat(), self.agenda["meteo"])

    def test_an_event_of_today_has_a_route(self) -> None:
        today = next(day for day in self.agenda["calendrier"] if day["date"] == TODAY.isoformat())
        routes = [event for event in today["evenements"] if "itineraire" in event]
        self.assertEqual([(event["trajet_min"], event["depart"]) for event in routes], [(12, "17:45")])

    def test_only_the_rich_demo_gets_the_tab_first_since_the_page_adds_home_itself(self) -> None:
        def ids(data: dict[str, Any]) -> list[str]:
            return [theme["id"] for theme in data["briefs"][0]["themes"]]

        self.assertEqual(ids(capture._demo_data(0, True))[:2], ["a-traiter", "pacing"])
        self.assertNotIn("a-traiter", ids(capture._demo_data(0, False)))


if __name__ == "__main__":
    unittest.main()
