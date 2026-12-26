#!/usr/bin/env python3
"""Freeze the past-week totals of the workout program.

python3 -I tests/test_dto_past_weeks.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build.health import workouts  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class PastWeekTotalsTest(unittest.TestCase):
    """`_build_past_weeks` counts strength, cardio, running distance and minutes per week."""

    def test_three_sessions(self) -> None:
        """Two sessions this week and one the week before; other categories are left out."""
        sessions = [
            {"date": "2026-11-16", "type": "Muscu", "duree_min": 50},
            {"date": "2026-11-23", "type": "Course", "distance_km": 5.26, "duree_min": 31.4},
            {"date": "2026-11-24", "type": "Muscu", "duree_min": 45},
            {"date": "2026-11-24", "type": "Yoga", "duree_min": 30},
        ]
        categories = {"Muscu": "muscu", "Course": "cardio"}
        weeks = workouts._build_past_weeks(
            sessions, datetime.date(2026, 11, 23), lambda kind: categories.get(kind, "autre")
        )
        empty = {"muscu": 0, "cardio": 0, "km": 0, "minutes": 0}
        self.assertEqual(
            _wire(weeks),
            _wire(
                [
                    {"lundi": "2026-11-02", **empty},
                    {"lundi": "2026-11-09", **empty},
                    {"lundi": "2026-11-16", "muscu": 1, "cardio": 0, "km": 0, "minutes": 50},
                    {"lundi": "2026-11-23", "muscu": 1, "cardio": 1, "km": 5.3, "minutes": 76},
                ]
            ),
        )


if __name__ == "__main__":
    unittest.main()
