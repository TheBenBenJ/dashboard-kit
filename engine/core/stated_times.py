"""The clock times a French text really states, so that a model's hour is kept only when somebody wrote it.

The local model once gave a dinner the hour its message was sent: an hour read by a model is checked here against the
words of the conversation, never trusted.
"""

from __future__ import annotations

import re

HOURS_PER_DAY = 24
HALF_DAY_HOURS = 12
NOON = (12, 0)
MIDNIGHT = (0, 0)

ClockTime = tuple[int, int]  # hour, minute

_CLOCK = (
    r"(?<!\d)(?P<hour>\d{1,2})\s*"
    r"(?:(?:heures?|h)(?![a-zà-ÿ])(?:\s*(?P<minute>[0-5]\d))?(?!\d)|:(?P<colon>[0-5]\d)(?!\d))"
)
_CLOCK_PATTERN = re.compile(_CLOCK + r"(?P<fraction>\s+(?:et\s+)?(?:demie?|quart)\b)?", re.I)
_RANGE_START_PATTERN = re.compile(r"(?<!\d)(\d{1,2})\s*(?:-|/|ou)\s*(?=\d{1,2}\s*(?:heures?|h)(?![a-zà-ÿ]))", re.I)
_NOON_PATTERN = re.compile(r"\b(?:à|vers|pour|avant|après|dès)\s+(midi|minuit)\b(\s+(?:et\s+)?demie?\b)?", re.I)
_SPOKEN_TIME_PATTERN = re.compile(r"(?:\s*,)?(?:\s*\b(?:à|vers|dès)\b)?\s*" + _CLOCK, re.I)
_FRACTION_MINUTES = {"demi": 30, "quart": 15}


def _clock_of(match: re.Match[str]) -> ClockTime:
    """The hour and minute of one match of `_CLOCK`."""
    return int(match["hour"]), int(match["minute"] or match["colon"] or 0)


def _fraction_minutes(words: str | None) -> int:
    """Minutes added by « et demie » or « et quart », 0 without them."""
    return next((minutes for word, minutes in _FRACTION_MINUTES.items() if word in (words or "").lower()), 0)


def stated_times(text: str) -> set[ClockTime]:
    """Every clock time written in `text`: « 13h », « 13 h 30 », « 13:30 », « 12h45/13h », « 19-20h », « à midi »."""
    times: set[ClockTime] = set()
    for match in _CLOCK_PATTERN.finditer(text):
        hour, minute = _clock_of(match)
        times.add((hour, minute or _fraction_minutes(match["fraction"])))
    times.update((int(match[1]), 0) for match in _RANGE_START_PATTERN.finditer(text))
    for match in _NOON_PATTERN.finditer(text):
        hour, _ = NOON if match[1].lower() == "midi" else MIDNIGHT
        times.add((hour, _fraction_minutes(match[2])))
    return {(hour % HOURS_PER_DAY, minute) for hour, minute in times if hour <= HOURS_PER_DAY}


def is_stated(clock: ClockTime, stated: set[ClockTime]) -> bool:
    """Whether `clock` was written, « 8h ce soir » standing for 20:00 as well."""
    hour, minute = clock
    return clock in stated or (hour >= HALF_DAY_HOURS and (hour - HALF_DAY_HOURS, minute) in stated)


def without_unstated_times(text: str, stated: set[ClockTime]) -> str:
    """`text` without the clock times nobody wrote (« demain soir à 18h45 » → « demain soir »)."""

    def _kept(match: re.Match[str]) -> str:
        return match[0] if is_stated(_clock_of(match), stated) else ""

    return _SPOKEN_TIME_PATTERN.sub(_kept, text).strip()
