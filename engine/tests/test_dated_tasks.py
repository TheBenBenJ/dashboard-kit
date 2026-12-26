#!/usr/bin/env python3
"""Offline tests of the dated one-off tasks on the week strip (build/calendar/week.py).

python3 -I tests/test_dated_tasks.py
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
sys.path.insert(0, str(ROOT))

from build.calendar.models import WeekMarker  # noqa: E402
from build.calendar.week import _add_week_task_markers  # noqa: E402

TODAY = datetime.date(2026, 12, 24)  # Thursday of week 2026-W52


class DatedTaskMarkersTests(unittest.TestCase):
    """Which tasks appear on a day, and what the page gets to move them."""

    def marks(self, items: list[dict[str, Any]], ticked: tuple[str, ...] = ()) -> list[tuple[str, dict[str, Any]]]:
        """The marks added for these tasks, as (day, wire mark)."""
        found: list[tuple[str, dict[str, Any]]] = []

        def mark(day: str, marker: WeekMarker) -> None:
            found.append((day, marker.to_dict()))

        config = {"mails": {"traites": [{"cle": key} for key in ticked]}, "taches_semaine": {"items": items}}
        _add_week_task_markers(mark, config, TODAY)
        return found

    def test_shopping_shows_its_list_on_its_day_even_next_week(self) -> None:
        shopping = {
            "cle": "t-1",
            "libelle": "Courses",
            "jusqua_fait": True,
            "echeance": "2027-01-01",
            "liste": ["Lait", "Pain"],
        }
        [(day, mark)] = self.marks([shopping])
        self.assertEqual(
            (day, mark["titre"], mark["detail"], mark["ico"]), ("2027-01-01", "Courses", "2 produits", "courses")
        )
        self.assertEqual((mark["tache"]["cle"], mark["tache"]["liste"]), ("t-1", ["Lait", "Pain"]))
        self.assertEqual((mark["tache"]["echeance"], mark["tache"]["sous"]), ("2027-01-01", "pour le 1er janv."))

    def test_tasks_without_a_day_or_done_earlier_are_left_out(self) -> None:
        items = [
            {"cle": "weekly", "libelle": "Lessive"},
            {"cle": "t-1", "libelle": "Sans date", "jusqua_fait": True},
            {"cle": "t-2", "libelle": "Faite", "jusqua_fait": True, "echeance": "2026-12-26"},
        ]
        self.assertEqual(self.marks(items, ("tache:2026-W51:t-2",)), [])

    def test_a_task_ticked_this_week_stays_as_done(self) -> None:
        task = {"cle": "t-2", "libelle": "Faite", "jusqua_fait": True, "echeance": "2026-12-26"}
        [(_day, mark)] = self.marks([task], ("tache:2026-W52:t-2",))
        self.assertTrue(mark["fait"])


if __name__ == "__main__":
    unittest.main()
