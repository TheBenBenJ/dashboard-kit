"""When a routine passes: every so often, at chosen hours, or when something new came; on chosen days only.

Pure rules: the moment is always given. Moments are compared as timestamps, since two local hours of the same zone
do not say how much time went by across a clock change.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import datetime, time, timedelta
from typing import Any

from kit.contract import ProviderError

EVERY, AT, NEW = "every", "at", "new"
DEFAULT_HOURS = ("07:30",)
ALL_DAYS = (1, 2, 3, 4, 5, 6, 7)  # as datetime.isoweekday: Monday is 1
MIN_MINUTES, MAX_MINUTES = 5, 7 * 24 * 60
MAX_HOURS = 12
SECONDS_PER_MINUTE = 60
LATE_SECONDS = 10 * SECONDS_PER_MINUTE  # beyond it, a pass at a chosen hour was missed: the machine was off
MAX_RETRIES = 5  # in a row; then the usual rhythm, so that a wrong password does not lock an account
WEEK = 8  # days to look through: the same hour a week later included
CLOCK = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


def _whole(value: Any, low: int, high: int, message: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ProviderError(message)
    return value


def _clock(value: Any) -> str:
    if value and not CLOCK.match(str(value)):
        raise ProviderError("une heure s'écrit comme 07:30")
    return str(value or "")


@dataclass(frozen=True, slots=True)
class Schedule:
    """The rhythm of one routine. `start` and `end` bound the hours of the day for the modes without fixed hours."""

    mode: str = EVERY
    active: bool = True
    minutes: int = 30
    hours: tuple[str, ...] = DEFAULT_HOURS
    days: tuple[int, ...] = ALL_DAYS
    start: str = ""
    end: str = ""
    retry: int = 10  # minutes before another try after a failure; 0 waits for the next pass
    catch_up: bool = True  # whether a pass missed while the machine was off is made at its return

    def to_dict(self) -> dict[str, Any]:
        """Serialize for `config.json` and the page."""
        return asdict(self)

    @classmethod
    def from_payload(cls, raw: Any, modes: tuple[str, ...] = (EVERY, AT)) -> Schedule:
        """Read what the page sent; ProviderError says what does not hold."""
        given = {**cls().to_dict(), **(raw if isinstance(raw, dict) else {})}
        if given["mode"] not in modes:
            raise ProviderError("ce rythme n'existe pas")
        hours = tuple(sorted({_clock(hour) for hour in given["hours"] if hour}))
        days = tuple(day for day in ALL_DAYS if day in given["days"])
        if not days:
            raise ProviderError("choisis au moins un jour")
        if given["mode"] == AT and not 1 <= len(hours) <= MAX_HOURS:
            raise ProviderError(f"choisis entre une et {MAX_HOURS} heures de passage")
        start, end = _clock(given["start"]), _clock(given["end"])
        return cls(
            mode=given["mode"],
            active=bool(given["active"]),
            minutes=_whole(given["minutes"], MIN_MINUTES, MAX_MINUTES, "laisse entre 5 minutes et 7 jours"),
            hours=hours or DEFAULT_HOURS,
            days=days,
            start=start,
            end="" if end == start else end,
            retry=_whole(given["retry"], 0, MAX_MINUTES, "le nouvel essai se compte en minutes"),
            catch_up=bool(given["catch_up"]),
        )

    def is_open(self, moment: datetime) -> bool:
        """Whether a routine without fixed hours may pass at this moment; the window may go over midnight."""
        if moment.isoweekday() not in self.days:
            return False
        clock, start, end = f"{moment:%H:%M}", self.start or "00:00", self.end or "24:00"
        return start <= clock < end if start < end else clock >= start or clock < end

    def _planned(self, now: datetime, offsets: range) -> Iterator[datetime]:
        """The chosen hours of the days around `now`."""
        for offset in offsets:
            day = now.date() + timedelta(days=offset)
            if day.isoweekday() in self.days:
                for hour in self.hours:
                    yield datetime.combine(day, time.fromisoformat(hour), now.tzinfo)

    def _is_retry(self, last: float, failures: int, now: datetime) -> bool:
        waited = now.timestamp() - last >= self.retry * SECONDS_PER_MINUTE
        return 0 < failures <= MAX_RETRIES and self.retry > 0 and waited

    def due(self, last: float, failures: int, now: datetime) -> bool:
        """Whether to pass now, after a last pass at the timestamp `last` and some failures in a row."""
        if not self.active:
            return False
        moment = now.timestamp()
        if self.mode == AT:
            planned = max((item.timestamp() for item in self._planned(now, range(-WEEK, 1)) if item <= now), default=0)
            missed = moment - planned > LATE_SECONDS and not self.catch_up
            return self._is_retry(last, failures, now) or (last < planned and not missed)
        waited = moment - last >= self.minutes * SECONDS_PER_MINUTE
        return self.is_open(now) and (waited or self._is_retry(last, failures, now))

    def next(self, last: float, failures: int, now: datetime) -> datetime | None:
        """The next pass, to be shown; None when it depends on what comes, or when the routine is off."""
        if not self.active or self.mode == NEW:
            return None
        if self.due(last, failures, now):
            return now
        retried = 0 < failures <= MAX_RETRIES and self.retry > 0
        retry = datetime.fromtimestamp(last + self.retry * SECONDS_PER_MINUTE, now.tzinfo) if retried else None
        if self.mode == AT:
            coming = [item for item in self._planned(now, range(WEEK + 1)) if item > now]
            return min([*coming, *([retry] if retry else [])], key=datetime.timestamp, default=None)
        usual = datetime.fromtimestamp(last + self.minutes * SECONDS_PER_MINUTE, now.tzinfo)
        return self._opening(max(now, min(usual, retry or usual, key=datetime.timestamp), key=datetime.timestamp))

    def _opening(self, moment: datetime) -> datetime | None:
        """The first moment from `moment` on when a pass is allowed."""
        if self.is_open(moment):
            return moment
        starts = [
            datetime.combine(moment.date() + timedelta(days=offset), time.fromisoformat(clock), moment.tzinfo)
            for offset in range(WEEK + 1)
            for clock in ("00:00", self.start or "00:00")
        ]
        return min((item for item in starts if item > moment and self.is_open(item)), default=None)
