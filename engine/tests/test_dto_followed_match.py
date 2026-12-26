#!/usr/bin/env python3
"""Freeze the matches of the followed teams, from the TV guide and the LFP calendar.

python3 -I tests/test_dto_followed_match.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import types
import unittest
import xml.etree.ElementTree
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from collectors.sports.tv_schedule import grid  # noqa: E402

GUIDE = """<tv>
<programme start="20261122210000 +0100" channel="c1"><title>x</title></programme>
</tv>"""


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class FollowedTeamMatchTest(unittest.TestCase):
    """`matches` stays a list of dicts, sorted by date then time."""

    def _collect(self, league_matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The followed matches of a one-programme guide and these LFP matches."""
        parsed = types.SimpleNamespace(sport="Football", title="PSG / Arsenal", subtitle="Ligue des champions")
        collector: Any = types.SimpleNamespace(
            config={"foot": {"equipes": ["PSG"]}},
            channel_names={"c1": "Canal+"},
            today=datetime.date(2026, 11, 21),
            lfp_matches=league_matches,
            lfp=types.SimpleNamespace(is_same_team=lambda name, team: name == team["court"].lower()),
            parse_program=lambda _programme: parsed,
            _not_live_reason=lambda *_args: ("", ""),
        )
        return grid.BroadcastGrid._collect_followed_team_matches(collector, xml.etree.ElementTree.fromstring(GUIDE))

    def test_guide_then_league(self) -> None:
        """One match of each source, the league one first by date."""
        league = {
            "date": "2026-11-21",
            "heure": "19:00",
            "etat": "preMatch",
            "domicile": {"court": "Rennes"},
            "exterieur": {"court": "Lyon"},
            "journee": 12,
            "chaines": [],
        }
        from_guide = {
            "date": "2026-11-22",
            "heure": "21:00",
            "titre": "PSG / Arsenal",
            "sous_titre": "Ligue des champions",
            "chaine": "Canal+",
        }
        from_league = {
            "date": "2026-11-21",
            "heure": "19:00",
            "titre": "Rennes / Lyon",
            "sous_titre": "Ligue 1 · 12e journée",
            "chaine": "Ligue 1+",
        }
        self.assertEqual(_wire(self._collect([])), _wire([from_guide]))
        self.assertEqual(_wire(self._collect([league])), _wire([from_league, from_guide]))


if __name__ == "__main__":
    unittest.main()
