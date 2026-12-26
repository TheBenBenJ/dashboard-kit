#!/usr/bin/env python3
"""Freeze the KPI cards and the blocks of the Foot theme.

python3 -I tests/test_dto_sports_section.py
"""

from __future__ import annotations

import datetime
import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from write_brief_parts import sports_section  # noqa: E402

TODAY = datetime.date(2026, 11, 24)
NEXT_MATCH = {"affiche": "Rennes - Lyon", "quand": "samedi, 21 h"}
EVENING = [
    {"competition": "Ligue 1", "heure": "21:00"},
    {"competition": "Coupe", "heure": "18:45"},
    {"competition": None, "heure": "20:00"},
]


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class SportsSectionTest(unittest.TestCase):
    """KPIs, then the reading, then the links only when there are articles."""

    def test_kpis(self) -> None:
        """With and without a next match, with and without evening matches."""
        next_kpi = {"libelle": "Prochain match", "valeur": "Rennes - Lyon", "note": "samedi, 21 h"}
        evening_kpi = {"libelle": "Ce soir", "valeur": "3 matchs", "note": "Coupe, Ligue 1, dès 18:45"}
        self.assertEqual(
            _wire(sports_section.kpi_items({"prochain": NEXT_MATCH}, EVENING)), _wire([next_kpi, evening_kpi])
        )
        self.assertEqual(_wire(sports_section.kpi_items({}, EVENING)), _wire([evening_kpi]))
        self.assertEqual(sports_section.kpi_items({}, []), [])

    def test_blocks(self) -> None:
        """The empty KPI strip is kept; the links block only comes with articles."""
        reading = {"type": "analyse"}
        articles = [{"titre": "Avant-match", "lien": "https://example.test"}]
        with mock.patch.object(sports_section, "match_blocks", return_value=[{"type": "match"}]):
            blocks = sports_section.football_blocks({}, [], reading, None, articles, TODAY)
            without = sports_section.football_blocks({}, [], reading, None, [], TODAY)
        first = [{"type": "kpis", "items": []}, reading, {"type": "match"}]
        self.assertEqual(_wire(without), _wire(first))
        self.assertEqual(_wire(blocks), _wire([*first, {"type": "liens", "titre": "À lire", "items": articles}]))


if __name__ == "__main__":
    unittest.main()
