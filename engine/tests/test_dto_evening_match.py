#!/usr/bin/env python3
"""Freeze tonight's matches read from the bets file.

python3 -I tests/test_dto_evening_match.py
"""

from __future__ import annotations

import datetime
import json
import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from write_brief_parts import sports_pipeline  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402

NOW = datetime.datetime(2026, 11, 24, 9, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


def _evening(bets: dict[str, Any]) -> list[dict[str, Any]]:
    """evening_sports_matches() on this bets file."""
    ctx = RunContext(now=NOW, config={}, cache={}, previous_day={})
    ctx.read_json = lambda name, default=None: bets  # type: ignore[method-assign]
    return sports_pipeline.evening_sports_matches(ctx)


class EveningMatchTest(unittest.TestCase):
    """Rank and form are written as null unless both teams have them."""

    def test_complete_then_bare_match(self) -> None:
        """A full match, then one with only a key and a title."""
        full = {
            "cle": "42",
            "titre": "Rennes - Lyon",
            "competition": "Ligue 1",
            "heure": "21:00",
            "dom": "Rennes",
            "ext": "Lyon",
            "rang": [1, 5],
            "forme": ["WWDLW", "LLLDW"],
        }
        bare = {"cle": "43", "titre": "Nice - Lens", "dom": "Nice", "ext": "Lens", "rang": [None, 3]}
        self.assertEqual(
            _wire(_evening({"date": "2026-11-24", "matchs": [full, bare]})),
            _wire(
                [
                    {
                        "cle": "42",
                        "affiche": "Rennes - Lyon",
                        "competition": "Ligue 1",
                        "heure": "21:00",
                        "classement": "Rennes 1er, Lyon 5e",
                        "forme_5_derniers": "Rennes : 3 victoires, 1 nul, 1 défaite ; "
                        "Lyon : 1 victoire, 1 nul, 3 défaites",
                    },
                    {
                        "cle": "43",
                        "affiche": "Nice - Lens",
                        "competition": None,
                        "heure": None,
                        "classement": None,
                        "forme_5_derniers": None,
                    },
                ]
            ),
        )

    def test_another_day(self) -> None:
        """A bets file of another day gives nothing."""
        self.assertEqual(_evening({"date": "2026-11-23", "matchs": [{}]}), [])


if __name__ == "__main__":
    unittest.main()
