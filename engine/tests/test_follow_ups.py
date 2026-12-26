#!/usr/bin/env python3
"""Dated follow-ups (core/follow_ups.py): which ones are due, their id, and the tick from the page.

Offline, temporary files only.  python3 -I tests/test_follow_ups.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from api.write import health  # noqa: E402
from build_pipeline import tiles  # noqa: E402
from core import follow_ups  # noqa: E402
from core import problem_answers as problems  # noqa: E402

TODAY = datetime.date(2026, 12, 19)
TODAY_NOON_EPOCH = 1797678000  # 2026-12-19 12:00:00 Europe/Paris
DOCUMENT = {
    "follow_ups": [
        {"date": "2026-12-08", "text": "CFE", "todo": "Moduler"},
        {"date": "2026-11-22", "text": " Assurance pro "},
        {"date": "2026-12-20", "text": "Demain"},
        {"date": "pas une date", "text": "x"},
        {"date": "2026-12-01"},
        "junk",
    ]
}


class FollowUpsTests(unittest.TestCase):
    """Due entries, the home tiles and the tick."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "follow-ups.json").write_text(json.dumps(DOCUMENT), encoding="utf-8")
        for target, name, value in (
            (problems, "LIST", self.folder / "problems.json"),
            (health, "store_path", lambda name, **_: self.folder / name),
            (tiles, "store_path", lambda name, **_: self.folder / name),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(health, "paris_today", lambda: TODAY)
        patch.start()
        self.addCleanup(patch.stop)
        patch_time = mock.patch.object(problems.time, "time", lambda: TODAY_NOON_EPOCH)
        patch_time.start()
        self.addCleanup(patch_time.stop)

    def test_due_entries_are_the_valid_ones_up_to_today_oldest_first(self) -> None:
        due = follow_ups.due_follow_ups(DOCUMENT, TODAY)
        self.assertEqual([item.text for item in due], ["Assurance pro", "CFE"])
        tomorrow = follow_ups.due_follow_ups(DOCUMENT, TODAY + datetime.timedelta(days=1))
        self.assertEqual([item.text for item in tomorrow], ["Assurance pro", "CFE", "Demain"])
        self.assertEqual(follow_ups.due_follow_ups({}, TODAY), [])
        self.assertEqual(follow_ups.due_follow_ups(None, TODAY), [])

    def test_the_id_is_the_one_already_stored_by_past_ticks(self) -> None:
        self.assertEqual(follow_ups.follow_up_id(TODAY, "abc"), "follow-up:2026-12-19:a9993e3647")

    def test_a_tick_is_remembered_and_the_tile_leaves_the_next_day(self) -> None:
        first = tiles._follow_up_tiles(TODAY)[0]
        self.assertEqual((first["titre"], first["fait"], first["theme"]), ("Assurance pro", False, "a-traiter"))
        self.assertEqual(health.write_treatments({"rappel": first["rappel"], "fait": True})["fait"], True)
        ticked = tiles._follow_up_tiles(TODAY)
        self.assertEqual([tile["fait"] for tile in ticked if tile["titre"] == "Assurance pro"], [True])
        later = tiles._follow_up_tiles(TODAY + datetime.timedelta(days=1))
        self.assertNotIn("Assurance pro", [tile["titre"] for tile in later])
        self.assertEqual(health.write_treatments({"rappel": first["rappel"], "fait": False})["fait"], False)
        unticked = tiles._follow_up_tiles(TODAY)
        self.assertEqual([tile["fait"] for tile in unticked if tile["titre"] == "Assurance pro"], [False])

    def test_an_unknown_follow_up_or_a_bad_value_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "rappel inconnu"):
            health.write_treatments({"rappel": "follow-up:2026-01-01:0", "fait": True})
        with self.assertRaisesRegex(ValueError, "oui ou non"):
            health.write_treatments({"rappel": "follow-up:2026-01-01:0"})


if __name__ == "__main__":
    unittest.main()
