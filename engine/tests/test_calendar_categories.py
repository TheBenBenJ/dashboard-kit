#!/usr/bin/env python3
"""Offline tests for the Google Calendar color code rules (core/calendar_categories.py)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import calendar_categories as categories  # noqa: E402


def padded(text: str) -> str:
    """The normalized form the collector passes: lower-case ASCII words padded with spaces."""
    return f" {text} "


class CategorizeTests(unittest.TestCase):
    """The first matching category wins, in the documented order."""

    def test_tv_mark_and_matches_win_over_everything(self) -> None:
        self.assertIs(categories.categorize(padded("football"), workout=True, tv_mark=True), categories.SCREEN)
        self.assertIs(categories.categorize(padded("match psg"), workout=False, tv_mark=False), categories.SCREEN)

    def test_health_wins_over_a_strength_word(self) -> None:
        self.assertIs(categories.categorize(padded("kine dos"), workout=True, tv_mark=False), categories.HEALTH)

    def test_workout_verdict_comes_from_the_caller(self) -> None:
        self.assertIs(categories.categorize(padded("seance ef"), workout=True, tv_mark=False), categories.WORKOUT)
        self.assertIs(categories.categorize(padded("seance ef"), workout=False, tv_mark=False), categories.OTHER)

    def test_word_categories_and_fallback(self) -> None:
        cases = {
            "rdv notaire": categories.ADMIN,
            "entretien voiture": categories.ADMIN,
            "vol lisbonne": categories.TRAVEL,
            "reunion client": categories.WORK,
            "diner famille": categories.SOCIAL,
            "volley": categories.OTHER,  # whole words only: « vol » does not match « volley »
        }
        for title, expected in cases.items():
            self.assertIs(categories.categorize(padded(title), workout=False, tv_mark=False), expected, title)

    def test_every_category_has_a_distinct_google_color(self) -> None:
        color_ids = [category.color_id for category in categories.ALL_CATEGORIES]
        self.assertEqual(len(color_ids), len(set(color_ids)))
        self.assertTrue(all(1 <= int(color) <= 11 for color in color_ids))
        self.assertEqual(categories.WORKOUT.color_id, "6")  # Tangerine


if __name__ == "__main__":
    unittest.main()
