#!/usr/bin/env python3
"""Characterization test of the Dashboard's French date formatter (core/dates_fr.py).

The expected texts were produced by the implementation that existed before the readability refactoring (a matrix of 240
inputs gave the same text as the new code), with a fixed « today » (2026-11-24). They must not change: the page and the
daily brief show these exact strings, no-break spaces included.

python3 -I tests/test_dates_fr.py
"""

from __future__ import annotations

import datetime
import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.dates_fr import date_fr  # noqa: E402

# The formatter shows the machine's local time: the test pins it to the time of the server and the Mac.
os.environ["TZ"] = "Europe/Paris"
time.tzset()
TODAY = datetime.date(2026, 11, 24)
# [input, style, expected text]
GOLDEN = [
    ["2026-11-26", "", "jeu. 26 nov."],
    ["2026-11-26T19:51", "", "jeu. 26 nov., 19 h 51"],
    ["2026-11-26T19:00:00", "", "jeu. 26 nov., 19 h"],
    ["2026-11-26T19:51", "date", "jeu. 26 nov."],
    ["2026-11-01", "", "dim. 1er nov."],
    ["2025-03-01", "", "sam. 1er mars 2025"],
    ["2026-11-26", "jour", "Jeudi 26 novembre"],
    ["2026-11-01", "jour", "Dimanche 1er novembre"],
    ["2025-03-01", "jour", "Samedi 1er mars 2025"],
    ["2026-11-24", "rel", "aujourd’hui"],
    ["2026-11-25", "rel", "demain"],
    ["2026-11-23", "rel", "hier"],
    ["2026-12-03", "rel", "dans 9 jours"],
    ["2026-11-14", "rel", "il y a 10 jours"],
    ["2027-01-10", "rel", "dans 2 mois"],
    ["2029-03-01", "rel", "dans 2 ans"],
    ["2026-11-26", "date+rel", "jeu. 26 nov. · dans 2 jours"],
    ["2026-11-26T19:51", "heure", "19 h 51"],
    ["2026-11-26T19:00", "heure", "19 h"],
    ["19:51", "", "19 h 51"],
    ["9:05", "", "9 h 05"],
    ["07:00", "", "7 h"],
    ["00:00", "", "0 h"],
    ["2026-11-26", "mois", "novembre"],
    ["2025-03-01", "mois", "mars 2025"],
    ["2026-11-26", "axe", "26/11"],
    ["2026-11-05", "axe", "05/11"],
    [None, "", ""],
    ["", "", ""],
    ["2026-11-26 07:05", "heure", "7 h 05"],
    ["2026-11-26T19:51:00Z", "axe", "26/11"],
]


class DateFrTests(unittest.TestCase):
    """French dates against a golden table, timestamps, objects, years and non-breaking spaces."""

    def test_golden_table(self) -> None:
        """Every value and style of the golden table gives its French text."""
        for value, style, expected in GOLDEN:
            with self.subTest(value=value, style=style):
                self.assertEqual(date_fr(value, style, today=TODAY), expected)

    def test_a_timestamp_in_milliseconds_equals_the_same_in_seconds(self) -> None:
        self.assertEqual(date_fr(1700000000, "date", today=TODAY), date_fr(1700000000000, "date", today=TODAY))

    def test_a_datetime_and_a_date_object_give_what_their_text_gives(self) -> None:
        self.assertEqual(date_fr(datetime.date(2026, 11, 26), today=TODAY), date_fr("2026-11-26", today=TODAY))
        self.assertEqual(
            date_fr(datetime.datetime(2026, 11, 26, 19, 51), today=TODAY), date_fr("2026-11-26T19:51", today=TODAY)
        )

    def test_the_year_is_shown_only_outside_the_current_one(self) -> None:
        self.assertNotIn("2026", date_fr("2026-03-01", today=TODAY))
        self.assertIn("2025", date_fr("2025-03-01", today=TODAY))
        self.assertIn("2027", date_fr("2027-03-01", today=TODAY))

    def test_a_date_and_an_hour_never_split(self) -> None:
        text = date_fr("2026-11-26T19:51", today=TODAY)
        self.assertNotIn(" ", text.replace(", ", ""), "only the comma is followed by a plain space")

    def test_without_today_it_uses_the_machines_day(self) -> None:
        self.assertEqual(date_fr(datetime.date.today(), "rel"), "aujourd’hui")


if __name__ == "__main__":
    unittest.main()
