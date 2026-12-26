#!/usr/bin/env python3
"""Unit tests of core/market_series.py: Yahoo repairs and time windows.

python3 -I tests/test_market_series.py
"""

from __future__ import annotations

import datetime
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import market_series as ms  # noqa: E402

DAY = ms.SECONDS_PER_DAY
START = int(datetime.datetime(2026, 11, 2, 12).timestamp())


def daily(prices: list[float]) -> list[ms.Point]:
    """One point per day from the first day of the tests."""
    return [(START + i * DAY, price) for i, price in enumerate(prices)]


def day_of(index: int) -> datetime.date:
    """Calendar day of the `index`-th point of the tests."""
    return datetime.date.fromtimestamp(START + index * DAY)


class TestMissingCloses(unittest.TestCase):
    """A day Yahoo lists without a close is read elsewhere, never before a split."""

    def test_short_read_without_gap_or_with_a_recent_one(self) -> None:
        self.assertEqual(ms.intraday_span(daily([1.0] * 20)), "7d")
        recent = daily([1.0] * 20)
        recent[12] = (recent[12][0], None)
        self.assertEqual(ms.intraday_span(recent), "7d")
        self.assertEqual(ms.intraday_span([]), "7d")

    def test_long_read_for_a_gap_older_than_a_week(self) -> None:
        old = daily([1.0] * 20)
        old[11] = (old[11][0], None)
        self.assertEqual(ms.intraday_span(old), "60d")

    def test_saved_closes_stop_around_a_split(self) -> None:
        saved = [[day_of(i).isoformat(), float(i)] for i in range(40)]
        self.assertEqual(len(ms.saved_closes(saved, [])), 40)
        kept = ms.saved_closes(saved, [ms.Split(START + 2 * DAY, 2.0), ms.Split(START + 10 * DAY, 60.0)])
        self.assertEqual(min(kept), day_of(10 + ms.SPLIT_DATE_MARGIN_DAYS + 1))

    def test_a_gap_takes_the_intraday_price_then_the_saved_one_else_is_dropped(self) -> None:
        points = [(START, 1.0), (START + DAY, None), (START + 2 * DAY, None), (START + 3 * DAY, None)]
        filled = ms.fill_missing_closes(points, [(START + DAY, 5.0)], saved={day_of(1): 7.0, day_of(2): 8.0})
        self.assertEqual(filled, [(START, 1.0), (START + DAY, 5.0), (START + 2 * DAY, 8.0)])


class TestLongHistories(unittest.TestCase):
    """The 5-year curve reaches the last close, and a short history says so."""

    def test_weekly_closes_are_carried_to_the_last_daily_one(self) -> None:
        weekly = [["2026-11-02", 1.0], ["2026-11-09", 2.0]]
        year = [["2026-11-10", 3.0], ["2026-11-13", 4.0], ["2026-11-25", 5.0], ["2026-12-01", 6.0]]
        expected = [["2026-11-02", 1.0], ["2026-11-09", 4.0], ["2026-11-23", 5.0], ["2026-11-30", 6.0]]
        self.assertEqual(ms.weekly_with_daily(weekly, year), expected)

    def test_a_history_starting_well_after_the_cutoff_is_short(self) -> None:
        points = [["2024-01-08", 1.0], ["2026-11-30", 2.0]]
        self.assertEqual(ms.history_start_if_short(points, 1826), "2024-01-08")
        self.assertIsNone(ms.history_start_if_short(points, 365))
        self.assertIsNone(ms.history_start_if_short([["2026-11-30", 1.0], ["2026-12-01", 2.0]], 7))
        self.assertIsNone(ms.history_start_if_short([], 365))


class TestSplits(unittest.TestCase):
    """A split the source announced without applying it is applied, and only that one."""

    def test_unapplied_split_dated_a_week_late_is_applied(self) -> None:
        points = daily([294.0, 295.0, 288.75, 4.775, 4.64])
        fixed = ms.apply_missing_splits(points, [ms.Split(START + 10 * DAY, 60.0)])
        self.assertAlmostEqual(fixed[0][1], 4.9)
        self.assertAlmostEqual(fixed[2][1], 4.8125)
        self.assertEqual(fixed[3:], points[3:])

    def test_reverse_split(self) -> None:
        fixed = ms.apply_missing_splits(daily([1.0, 1.0, 10.1]), [ms.Split(START + 2 * DAY, 0.1)])
        self.assertAlmostEqual(fixed[0][1], 10.0)

    def test_already_applied_or_far_away_changes_nothing(self) -> None:
        points = daily([10.0, 10.2, 10.1])
        self.assertEqual(ms.apply_missing_splits(points, [ms.Split(START + DAY, 10.0)]), points)
        jump = daily([100.0, 10.0])
        self.assertEqual(ms.apply_missing_splits(jump, [ms.Split(START + 60 * DAY, 10.0)]), jump)

    def test_a_crash_without_split_is_kept(self) -> None:
        crash = daily([100.0, 50.0])
        self.assertEqual(ms.apply_missing_splits(crash, []), crash)


class TestGaps(unittest.TestCase):
    """A listed day without close takes its last intraday price."""

    def test_gap_filled_or_dropped(self) -> None:
        days = [(START, 10.0), (START + DAY, None), (START + 2 * DAY, None), (START + 3 * DAY, 13.0)]
        intraday = [(START + 2 * DAY, 11.0), (START + 2 * DAY + 3600, 12.0)]
        self.assertEqual(
            ms.fill_missing_closes(days, intraday),
            [(START, 10.0), (START + 2 * DAY, 12.0), (START + 3 * DAY, 13.0)],
        )


class TestWindows(unittest.TestCase):
    """A window starts at the last price known at its cutoff."""

    def test_window_over_a_closed_night_keeps_the_previous_close(self) -> None:
        points = [["2026-11-27T17:15", 1], ["2026-11-27T17:30", 2], ["2026-11-30T09:00", 3], ["2026-11-30T10:00", 4]]
        self.assertEqual(ms.window(points, 1), points[1:])

    def test_window_longer_than_the_history(self) -> None:
        points = [["2026-11-27", 1], ["2026-11-30", 2]]
        self.assertEqual(ms.window(points, 365), points)
        self.assertEqual(ms.window([], 1), [])

    def test_thin_keeps_both_ends(self) -> None:
        points = [[str(i), i] for i in range(200)]
        kept = ms.thin(points, 50)
        self.assertEqual((len(kept), kept[0], kept[-1]), (50, points[0], points[-1]))
        self.assertEqual(ms.thin(points[:10], 50), points[:10])


if __name__ == "__main__":
    unittest.main()
