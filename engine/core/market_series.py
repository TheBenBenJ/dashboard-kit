"""Pure rules on market price histories: Yahoo repairs (splits, missing closes) and time windows."""

from __future__ import annotations

import datetime
import math
from dataclasses import dataclass

Point = tuple[int, float]
Stamped = list[list]

SECONDS_PER_DAY = 86400
SPLIT_DATE_MARGIN_DAYS = 14
SPLIT_LOG_TOLERANCE = 0.2
SPLIT_MIN_LOG_RATIO = 0.4
INTRADAY_SHORT_SPAN = "7d"
INTRADAY_LONG_SPAN = "60d"
INTRADAY_SHORT_DAYS = 7
INTRADAY_KEPT_DAYS = 7
COVERAGE_MIN_SCALE_DAYS = 30
COVERAGE_TOLERANCE_DAYS = 10


@dataclass(slots=True, frozen=True)
class Split:
    """One split announced by the source: `ratio` new shares for one old share."""

    timestamp: int
    ratio: float


def apply_missing_splits(points: list[Point], splits: list[Split]) -> list[Point]:
    """Divide the prices before a split by its ratio when the source left them unadjusted."""
    adjusted = list(points)
    for split in splits:
        if split.ratio <= 0 or abs(math.log(split.ratio)) < SPLIT_MIN_LOG_RATIO:
            continue
        at = _jump_index(adjusted, split)
        if at is not None:
            adjusted = [(t, price / split.ratio) for t, price in adjusted[:at]] + adjusted[at:]
    return adjusted


def _jump_index(points: list[Point], split: Split) -> int | None:
    """Index of the first price after the split's jump, None when no jump of that size is near its date."""
    margin = SPLIT_DATE_MARGIN_DAYS * SECONDS_PER_DAY
    best: tuple[float, int] | None = None
    for i in range(1, len(points)):
        if abs(points[i][0] - split.timestamp) > margin or points[i][1] <= 0 or points[i - 1][1] <= 0:
            continue
        gap = abs(math.log(points[i - 1][1] / points[i][1] / split.ratio))
        if gap <= SPLIT_LOG_TOLERANCE and (best is None or gap < best[0]):
            best = (gap, i)
    return best[1] if best else None


def intraday_span(daily: list[tuple[int, float | None]]) -> str:
    """The Yahoo range of the 15-minute read: the long one only when a missing close is too old for the short one."""
    oldest_gap = next((t for t, close in daily if close is None), None)
    if oldest_gap is not None and daily[-1][0] - oldest_gap > INTRADAY_SHORT_DAYS * SECONDS_PER_DAY:
        return INTRADAY_LONG_SPAN
    return INTRADAY_SHORT_SPAN


def saved_closes(saved_year: Stamped, splits: list[Split]) -> dict[datetime.date, float]:
    """The closes written by an earlier collection, by day, without those a split may have made obsolete."""
    closes = {datetime.date.fromisoformat(day): price for day, price in saved_year}
    if not splits:
        return closes
    latest = _local_day(max(split.timestamp for split in splits))
    guard = latest + datetime.timedelta(days=SPLIT_DATE_MARGIN_DAYS)
    return {day: price for day, price in closes.items() if day > guard}


def fill_missing_closes(
    daily: list[tuple[int, float | None]],
    intraday: list[Point],
    *,
    saved: dict[datetime.date, float] | None = None,
) -> list[Point]:
    """Daily closes without the gaps."""
    fallback = {**(saved or {}), **{_local_day(t): price for t, price in intraday}}
    filled: list[Point] = []
    for t, close in daily:
        price = close if close is not None else fallback.get(_local_day(t))
        if price is not None:
            filled.append((t, price))
    return filled


def _local_day(timestamp: int) -> datetime.date:
    """Local calendar day of a unix timestamp."""
    return datetime.date.fromtimestamp(timestamp)


def window_stamps(stamps: list[str], days: int) -> list[str]:
    """Stamps of the last `days` days, from the last stamp at or before the cutoff: it is the price compared with."""
    if not stamps:
        return []
    cutoff = datetime.datetime.fromisoformat(stamps[-1]) - datetime.timedelta(days=days)
    start = 0
    for i, stamp in enumerate(stamps):
        if datetime.datetime.fromisoformat(stamp) > cutoff:
            break
        start = i
    return stamps[start:]


def window(points: Stamped, days: int) -> Stamped:
    """The points of the last `days` days, with the same start rule as `window_stamps`."""
    kept = window_stamps([stamp for stamp, _ in points], days)
    return points[len(points) - len(kept) :]


def weekly_with_daily(weekly: Stamped, daily: Stamped) -> Stamped:
    """Weekly closes up to the last known one, one point per week stamped with its Monday."""
    by_monday = {_monday(stamp): price for stamp, price in weekly}
    by_monday.update({_monday(stamp): price for stamp, price in daily})
    return [[monday, by_monday[monday]] for monday in sorted(by_monday)]


def _monday(stamp: str) -> str:
    """ISO day of the Monday of a stamp's week."""
    day = datetime.date.fromisoformat(stamp[:10])
    return (day - datetime.timedelta(days=day.weekday())).isoformat()


def history_start_if_short(points: Stamped, days: int) -> str | None:
    """First stamp of a history too short for a scale of `days` days, None when it covers it."""
    if not points or days < COVERAGE_MIN_SCALE_DAYS:
        return None
    first, last = (datetime.datetime.fromisoformat(points[i][0]) for i in (0, -1))
    latest_start = last - datetime.timedelta(days=days - COVERAGE_TOLERANCE_DAYS)
    return None if first <= latest_start else points[0][0]


def thin(points: Stamped, limit: int) -> Stamped:
    """At most `limit` points evenly spread, the first and the last always kept (weight of the page)."""
    if len(points) <= limit:
        return points
    step = (len(points) - 1) / (limit - 1)
    return [points[round(i * step)] for i in range(limit)]
