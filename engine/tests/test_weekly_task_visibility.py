#!/usr/bin/env python3
"""Keep completed one-off tasks out of later weeks without losing recurring tasks."""

from __future__ import annotations

import datetime
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.google_tasks import is_visible  # noqa: E402


class WeeklyTaskVisibilityTests(unittest.TestCase):
    def test_completed_one_off_stays_for_its_week_only(self):
        task = {"cle": "one-off", "jusqua_fait": True}
        ticks = {"tache:2026-W48:one-off"}
        self.assertTrue(is_visible(task, datetime.date(2026, 11, 29), "2026-W48", ticks))
        self.assertFalse(is_visible(task, datetime.date(2026, 11, 30), "2026-W49", ticks))

    def test_recurring_task_returns_next_week(self):
        task = {"cle": "recurring"}
        ticks = {"tache:2026-W48:recurring"}
        self.assertTrue(is_visible(task, datetime.date(2026, 11, 30), "2026-W49", ticks))


if __name__ == "__main__":
    unittest.main()
