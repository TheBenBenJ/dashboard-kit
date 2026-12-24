"""Repetition rules of iCalendar (RRULE): the parts real calendars write, from « every day » to « last Friday ».

Dates are computed on the wall clock of the first occurrence, so a 9:00 meeting stays at 9:00 across the change of
hour. Pure module.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

WEEKDAYS = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
# The shortest length of a period, in days: how many periods can hold in a window.
PERIOD_DAYS = {"DAILY": 1, "WEEKLY": 7, "MONTHLY": 28, "YEARLY": 365}
MONTHS_IN_YEAR = 12


@dataclass(frozen=True, slots=True)
class Rule:
    """A parsed RRULE. `by_day` pairs an ordinal (0 for every one) with a weekday."""

    frequency: str
    interval: int = 1
    count: int | None = None
    until: datetime | date | None = None
    by_day: tuple[tuple[int, int], ...] = ()
    by_month_day: tuple[int, ...] = ()
    by_month: tuple[int, ...] = ()
    by_position: tuple[int, ...] = ()
    week_start: int = 0


def _numbers(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in value.split(",") if part)


def _until(value: str) -> datetime | date | None:
    if not value:
        return None
    day = datetime.strptime(value[:8], "%Y%m%d").date()
    if "T" not in value:
        return day
    moment = datetime.combine(day, datetime.strptime(value[9:15], "%H%M%S").time())
    return moment.replace(tzinfo=UTC) if value.endswith("Z") else moment


def _weekdays(value: str) -> tuple[tuple[int, int], ...]:
    found = re.findall(r"([+-]?\d+)?(MO|TU|WE|TH|FR|SA|SU)", value)
    return tuple((int(ordinal or 0), WEEKDAYS.index(day)) for ordinal, day in found)


def parse_rule(text: str) -> Rule | None:
    """A rule, or None for a frequency that no personal calendar uses (hourly and below); ValueError when damaged."""
    parts = dict(part.split("=", 1) for part in text.upper().split(";") if "=" in part)
    if parts.get("FREQ") not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY"):
        return None
    return Rule(
        frequency=parts["FREQ"],
        interval=max(int(parts.get("INTERVAL", "1")), 1),
        count=int(parts["COUNT"]) if "COUNT" in parts else None,
        until=_until(parts.get("UNTIL", "")),
        by_day=_weekdays(parts.get("BYDAY", "")),
        by_month_day=_numbers(parts.get("BYMONTHDAY", "")),
        by_month=_numbers(parts.get("BYMONTH", "")),
        by_position=_numbers(parts.get("BYSETPOS", "")),
        week_start=WEEKDAYS.index(parts["WKST"]) if parts.get("WKST") in WEEKDAYS else 0,
    )


def _month_days(rule: Rule, year: int, month: int, anchor: int) -> list[date]:
    """The days of one month that a monthly or yearly rule keeps; `anchor` is the day of the first occurrence."""
    last = calendar.monthrange(year, month)[1]
    days = [date(year, month, number) for number in range(1, last + 1)]
    if not rule.by_day and not rule.by_month_day:
        return [day for day in days if day.day == anchor]
    if rule.by_month_day:
        wanted = {number if number > 0 else last + 1 + number for number in rule.by_month_day}
        days = [day for day in days if day.day in wanted]
    if rule.by_day:
        kept = set()
        for ordinal, weekday in rule.by_day:
            same = [day for day in days if day.weekday() == weekday]
            if not ordinal:
                kept.update(same)
            elif abs(ordinal) <= len(same):
                kept.add(same[ordinal - 1 if ordinal > 0 else ordinal])
        days = sorted(kept)
    return days


def _positions(rule: Rule, days: list[date]) -> list[date]:
    if not rule.by_position:
        return days
    kept = {days[p - 1 if p > 0 else p] for p in rule.by_position if p and abs(p) <= len(days)}
    return sorted(kept)


def _daily(rule: Rule, first: date, index: int) -> list[date]:
    day = first + timedelta(days=index * rule.interval)
    weekdays = {weekday for _, weekday in rule.by_day}
    kept = (not weekdays or day.weekday() in weekdays) and (not rule.by_month or day.month in rule.by_month)
    return [day] if kept and (not rule.by_month_day or day.day in rule.by_month_day) else []


def _weekly(rule: Rule, first: date, index: int) -> list[date]:
    monday = first - timedelta(days=(first.weekday() - rule.week_start) % 7) + timedelta(weeks=index * rule.interval)
    weekdays = {weekday for _, weekday in rule.by_day} or {first.weekday()}
    days = [monday + timedelta(days=offset) for offset in range(7)]
    return [day for day in days if day.weekday() in weekdays and (not rule.by_month or day.month in rule.by_month)]


def _monthly(rule: Rule, first: date, index: int) -> list[date]:
    months = first.year * MONTHS_IN_YEAR + first.month - 1 + index * rule.interval
    year, month = months // MONTHS_IN_YEAR, months % MONTHS_IN_YEAR + 1
    return _month_days(rule, year, month, first.day) if not rule.by_month or month in rule.by_month else []


def _yearly(rule: Rule, first: date, index: int) -> list[date]:
    year = first.year + index * rule.interval
    return [
        day for month in sorted(rule.by_month or (first.month,)) for day in _month_days(rule, year, month, first.day)
    ]


_PERIODS = {"DAILY": _daily, "WEEKLY": _weekly, "MONTHLY": _monthly, "YEARLY": _yearly}


def _after_until(moment: datetime | date, until: datetime | date | None) -> bool:
    if until is None:
        return False
    if not isinstance(until, datetime) or not isinstance(moment, datetime):
        day = moment.date() if isinstance(moment, datetime) else moment
        return day > (until.date() if isinstance(until, datetime) else until)
    return moment > (until if until.tzinfo else until.replace(tzinfo=moment.tzinfo))


def _candidates(first: date, rule: Rule, limit: date) -> Iterator[date]:
    """The days the rule keeps, period after period; bounded, since a rule may match nothing at all."""
    periods = (limit - first).days // (PERIOD_DAYS[rule.frequency] * rule.interval) + 2
    for index in range(max(periods, 0)):
        yield from _positions(rule, _PERIODS[rule.frequency](rule, first, index))


def occurrences(start: datetime | date, rule: Rule, end: datetime) -> Iterator[datetime | date]:
    """The occurrences from `start` (always the first one) up to `end`, in order."""
    first = start.date() if isinstance(start, datetime) else start
    limit = end.date() + timedelta(days=1)
    yield start
    given = 1
    for day in _candidates(first, rule, limit):
        if day > limit or (rule.count is not None and given >= rule.count):
            return
        if day <= first:
            continue
        moment = datetime.combine(day, start.timetz()) if isinstance(start, datetime) else day
        if _after_until(moment, rule.until):
            return
        given += 1
        yield moment
