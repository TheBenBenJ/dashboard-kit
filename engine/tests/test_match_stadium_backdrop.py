#!/usr/bin/env python3
"""The match poster keeps its stadium photo when the server's config names the stadium without its club.

The live `routine-config.json` survives deploys: its `foot.stades` entry for Roazhon Park was written before `club`
existed. That entry used to replace the default one whole, so a card naming no stadium (the routine's own card on
match day, « Stade Rennais - AS Monaco ») no longer found its home ground and lost the photo.

python3 -I tests/test_match_stadium_backdrop.py
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build_pipeline import sports  # noqa: E402
from core.stadiums import DEFAULT_STADIUMS  # noqa: E402

SERVER_STADIUMS = {
    "Roazhon Park": {
        "image": "https://example.org/roazhon.jpg",
        "credit": "Photo de la config",
    },
    "Stade Imaginaire": {"club": "Nulle Part", "image": "https://example.org/x.jpg"},
}


class MergedStadiumsTest(unittest.TestCase):
    """A configured stadium completes its default instead of replacing it."""

    def test_configured_entry_keeps_the_default_club(self) -> None:
        stadiums = sports.merged_stadiums(SERVER_STADIUMS)
        self.assertEqual(stadiums["Roazhon Park"]["club"], "Rennes")
        self.assertEqual(stadiums["Roazhon Park"]["image"], "https://example.org/roazhon.jpg")
        self.assertEqual(stadiums["Stade Imaginaire"]["club"], "Nulle Part")
        self.assertEqual(set(DEFAULT_STADIUMS) - set(stadiums), set())

    def test_match_day_card_without_stadium_gets_the_home_ground(self) -> None:
        block = {"type": "match", "domicile": "Stade Rennais", "exterieur": "AS Monaco", "logos": ["a", "b"]}
        sports._decorate_match(block, sports.merged_stadiums(SERVER_STADIUMS))
        self.assertEqual(block["stade"], "Roazhon Park")
        self.assertEqual(block["image"], "https://example.org/roazhon.jpg")
        self.assertEqual(block["credit"], "Photo de la config")
        self.assertFalse(block.get("stade_repli"))

    def test_away_rennes_match_without_stadium_gets_roazhon_park_placeholder(self) -> None:
        block = {"type": "match", "domicile": "Sablé FC", "exterieur": "Stade Rennais", "logos": [None, "b"]}
        sports._decorate_match(block, sports.merged_stadiums(SERVER_STADIUMS))
        self.assertNotIn("stade", block)
        self.assertNotIn("lieu", block)
        self.assertEqual(block["image"], "https://example.org/roazhon.jpg")
        self.assertEqual(block["credit"], "Photo de la config")
        self.assertTrue(block["stade_repli"])


if __name__ == "__main__":
    unittest.main()
