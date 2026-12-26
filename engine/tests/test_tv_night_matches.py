#!/usr/bin/env python3
"""Every match of the night is in the TV guide, with its channel when the guide has one.

Runs `collectors/sports/tv_schedule/night.py` on canned scoreboards and a small guide. Offline.

python3 -I tests/test_tv_night_matches.py
"""

from __future__ import annotations

import datetime
import json
import sys
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.sports.tv_schedule.night import NIGHT_LEAGUES, NightMatches, competition_label  # noqa: E402

SATURDAY, SUNDAY = "2026-12-19", "2026-12-20"
GUIDE = """<tv>
<programme channel="bein1" start="20261220000000 +0100" stop="20261220024500 +0100">
  <title>Basket-ball : NBA | Charlotte Hornets / Portland Trail Blazers</title></programme>
<programme channel="bein1" start="20261220104500 +0100" stop="20261220124500 +0100">
  <title>Basket-ball : NBA | Atlanta Hawks / Orlando Magic</title></programme>
<programme channel="other" start="20261220010000 +0100" stop="20261220030000 +0100">
  <title>Basket-ball : NBA | Atlanta Hawks / Orlando Magic</title></programme>
</tv>"""


def _event(ident: str, date: str, home: str, away: str, note: str = "", status: str = "STATUS_SCHEDULED") -> dict:
    """One scoreboard event."""
    sides = [("home", home), ("away", away)]
    teams = [{"homeAway": side, "team": {"displayName": name, "logo": f"{name}.png"}} for side, name in sides]
    return {
        "id": ident,
        "date": date,
        "status": {"type": {"name": status}},
        "competitions": [{"altGameNote": note, "competitors": teams}],
    }


NBA = [
    _event("1", "2026-12-19T23:00Z", "Charlotte Hornets", "Portland Trail Blazers"),
    _event("2", "2026-12-20T00:00Z", "Atlanta Hawks", "Orlando Magic"),
    _event("3", "2026-12-19T19:00Z", "Boston Celtics", "Utah Jazz"),
    _event("4", "2026-12-20T01:00Z", "Miami Heat", "Chicago Bulls", status="STATUS_POSTPONED"),
]
SOCCER = [_event("9", "2026-12-20T02:00Z", "Vancouver Whitecaps", "New England Revolution", "MLS, MLS Cup")]


class NightMatchesTest(unittest.TestCase):
    """The grid after the night matches are added."""

    def _grid(self, saturday: list[dict], sunday: list[dict], failing: str = "none") -> dict[str, list[dict]]:
        def fetch(url: str, timeout_s: int = 0) -> bytes:
            if failing in url:
                raise urllib.error.URLError("down")
            events = NBA if "/nba/" in url else SOCCER if "/soccer/all/" in url else []
            return json.dumps({"events": events}).encode()

        collector = NightMatches({"chaines": ["beIN SPORTS 1"]}, fetch, ROOT, {}, today=datetime.date(2026, 12, 19))
        collector.channel_names = {"bein1": "beIN SPORTS 1"}
        grid = {SATURDAY: saturday, SUNDAY: sunday}
        with mock.patch("collectors.sports.tv_schedule.night.report_incident") as self.incident:
            collector._add_night_matches(ET.fromstring(GUIDE), grid)
        return grid

    def test_each_night_match_once_with_its_channel(self) -> None:
        grid = self._grid([], [])
        self.assertEqual(grid[SATURDAY], [])
        rows = [(i["heure"], i["fin"], i["sport"], i["titre"], i["sous_titre"], i["chaine"]) for i in grid[SUNDAY]]
        self.assertEqual(
            rows,
            [
                ("00:00", "02:30", "Basket-ball", "Charlotte Hornets / Portland Trail Blazers", "NBA", "beIN SPORTS 1"),
                # a replay at 10:45 and a channel out of the list give no channel
                ("01:00", "03:30", "Basket-ball", "Atlanta Hawks / Orlando Magic", "NBA", ""),
                ("03:00", "04:55", "Football", "Vancouver Whitecaps / New England Revolution", "MLS · MLS Cup", ""),
            ],
        )
        self.assertEqual(grid[SUNDAY][0]["logos"], ["Charlotte Hornets.png", "Portland Trail Blazers.png"])

    def test_a_match_of_the_guide_is_not_doubled(self) -> None:
        title = "Charlotte Hornets / Portland Trail Blazers"
        listed = {"heure": "00:10", "sport": "Basket-ball", "titre": title, "chaine": "beIN SPORTS 1", "rang": 4}
        items = self._grid([], [listed])[SUNDAY]
        self.assertEqual([item["titre"] for item in items].count(title), 1)
        self.assertEqual(listed["logos"][0], "Charlotte Hornets.png")

    def test_a_league_down_keeps_the_others(self) -> None:
        self.assertEqual([item["sport"] for item in self._grid([], [], failing="/nba/")[SUNDAY]], ["Football"])
        self.assertEqual(self.incident.call_count, 1)
        self.assertGreater(len(NIGHT_LEAGUES), 1)

    def test_competition_names_in_french(self) -> None:
        notes = ("Japanese J1 League", "A-League Women", "Honduran Liga Nacional, Finals", "MLS, MLS Cup", "")
        self.assertEqual(
            [competition_label(note) for note in notes],
            [
                "J1 League (Japon)",
                "A-League féminine (Australie)",
                "Liga Nacional (Honduras) · finale",
                "MLS · MLS Cup",
                "",
            ],
        )


if __name__ == "__main__":
    unittest.main()
