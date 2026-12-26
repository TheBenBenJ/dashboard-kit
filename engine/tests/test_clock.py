#!/usr/bin/env python3
"""Offline tests for core/clock.py (Europe/Paris helpers, fallback when tzdata missing, and datetime mocking).

python3 -I tests/test_clock.py
"""

from __future__ import annotations

import datetime
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import clock  # noqa: E402


class ClockTests(unittest.TestCase):
    """Europe/Paris helpers of core/clock.py, their fallback and a patched `datetime`."""

    def test_paris_helpers_return_expected_types_and_zones(self) -> None:
        self.assertEqual(clock.PARIS_ZONE_NAME, "Europe/Paris")
        now = clock.paris_now()
        wall = clock.paris_wall_now()
        today = clock.paris_today()
        utc = clock.utc_now()

        self.assertIsNotNone(now.tzinfo)
        self.assertIsNone(wall.tzinfo)
        self.assertEqual(today, now.date())
        self.assertEqual(utc.tzinfo, datetime.UTC)

    def test_another_zone_can_be_chosen(self) -> None:
        told = "import sys; sys.path.insert(0, sys.argv[1]); from core import clock; print(clock.paris_now().tzinfo)"
        env = {**os.environ, "DASHBOARD_TIMEZONE": "America/Montreal"}
        shown = subprocess.run(
            [sys.executable, "-c", told, str(ROOT)], env=env, capture_output=True, text=True, check=True
        )
        self.assertEqual(shown.stdout.strip(), "America/Montreal")

    def test_fallback_when_paris_tz_is_none(self) -> None:
        with mock.patch.object(clock, "PARIS_TZ", None):
            now = clock.paris_now()
            wall = clock.paris_wall_now()
            today = clock.paris_today()
        self.assertIsNotNone(now.tzinfo)
        self.assertIsNone(wall.tzinfo)
        self.assertEqual(today, now.date())

    def test_stdlib_datetime_patch_is_honored(self) -> None:
        orig_datetime = datetime.datetime

        class FakeDateTime(orig_datetime):
            """`datetime` whose `now()` is a fixed moment."""

            @classmethod
            def now(cls, tz: datetime.tzinfo | None = None) -> orig_datetime:
                base = orig_datetime(2026, 11, 24, 8, 30, 0, tzinfo=clock.PARIS_TZ)
                return base.astimezone(tz) if tz is not None else orig_datetime(2026, 11, 24, 8, 30, 0)

        with mock.patch.object(datetime, "datetime", FakeDateTime):
            self.assertEqual(clock.paris_today(), datetime.date(2026, 11, 24))
            self.assertEqual(clock.paris_wall_now(), orig_datetime(2026, 11, 24, 8, 30, 0))
            self.assertEqual(clock.utc_now(), orig_datetime(2026, 11, 24, 7, 30, 0, tzinfo=datetime.UTC))


if __name__ == "__main__":
    unittest.main()
