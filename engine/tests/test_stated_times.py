#!/usr/bin/env python3
"""Offline tests for core/stated_times.py: the clock times a French text really states.

python3 -I tests/test_stated_times.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.stated_times import is_stated, stated_times, without_unstated_times  # noqa: E402


class StatedTimesTests(unittest.TestCase):
    """What counts as an hour somebody wrote."""

    def test_the_ways_people_write_an_hour(self) -> None:
        cases = {
            "12h45/13h": {(12, 45), (13, 0)},
            "vers 13 h 30": {(13, 30)},
            "RDV 9:05": {(9, 5)},
            "19-20h chez moi": {(19, 0), (20, 0)},
            "à 20 heures": {(20, 0)},
            "8h et demie": {(8, 30)},
            "on mange à midi": {(12, 0)},
            "avant minuit": {(0, 0)},
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(stated_times(text), expected)

    def test_what_is_not_an_hour(self) -> None:
        for text in ("le 25, chez maman le midi", "3 hommes", "2026-12-24", "colis 1845", "99h"):
            with self.subTest(text=text):
                self.assertEqual(stated_times(text), set())

    def test_an_evening_hour_said_on_twelve_hours(self) -> None:
        self.assertTrue(is_stated((20, 0), {(8, 0)}))
        self.assertFalse(is_stated((8, 0), {(20, 0)}))
        self.assertFalse(is_stated((18, 45), {(12, 45)}))

    def test_unstated_hours_leave_the_sentence(self) -> None:
        text = "Dîner à 18h45, puis visio à 21 h."
        self.assertEqual(without_unstated_times(text, {(21, 0)}), "Dîner, puis visio à 21 h.")


if __name__ == "__main__":
    unittest.main()
