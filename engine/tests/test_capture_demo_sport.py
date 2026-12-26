#!/usr/bin/env python3
"""The « Sport » tab of the capture demo fills its five parts. Offline.

python3 -I tests/test_capture_demo_sport.py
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

from capture_demo_sport import demo_sport_theme  # noqa: E402

TODAY = datetime.date(2026, 12, 23)


class DemoSportTest(unittest.TestCase):
    """The demo holds what the page has to lay out."""

    def setUp(self) -> None:
        self.theme = demo_sport_theme(TODAY)
        self.blocks = self.theme["blocs"]

    def test_every_part_has_a_block(self) -> None:
        self.assertEqual([part["id"] for part in self.theme["parties"]], ["accueil", "foot", "f1", "omnisports", "tv"])
        self.assertEqual({block["partie"] for block in self.blocks}, {part["id"] for part in self.theme["parties"]})

    def test_the_match_is_today_with_its_lineups(self) -> None:
        match = next(block for block in self.blocks if block["type"] == "match")
        self.assertEqual(match["date"], TODAY.isoformat())
        self.assertEqual({len(match["compos"][side]["joueurs"]) for side in ("domicile", "exterieur")}, {11})

    def test_the_articles_know_their_sport_their_tab_and_their_hour(self) -> None:
        items = [item for block in self.blocks if block["type"] == "liens" for item in block["items"]]
        articles = [item for item in items if "quand" in item]  # the bets are links too
        self.assertEqual({item["partie"] for item in articles}, {"foot", "f1", "omnisports", ""})
        self.assertEqual(len({item["lien"] for item in articles}), len(articles))
        self.assertTrue(all(item["quand"] < f"{TODAY.isoformat()}T12:00" for item in articles))

    def test_the_standings_are_ranked_by_points(self) -> None:
        table = next(block for block in self.blocks if block.get("vue") == "classement")
        points = [row["points"] for row in table["classement"]["lignes"]]
        self.assertEqual(points, sorted(points, reverse=True))
        self.assertEqual(len(points), 18)


if __name__ == "__main__":
    unittest.main()
