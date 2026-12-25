"""Reads iCalendar text (RFC 5545) and unfolds repeated appointments over a window.

Shared by the calendar link and CalDAV providers. Pure: it receives the text, the window and the time zone. It also
writes one appointment, for a chore.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from kit.recurrence import Rule, occurrences, parse_rule
from kit.shapes import Event

# Outlook writes Windows zone names instead of IANA ones.
WINDOWS_ZONES = {
    "Romance Standard Time": "Europe/Paris",
    "W. Europe Standard Time": "Europe/Berlin",
    "Central Europe Standard Time": "Europe/Budapest",
    "Central European Standard Time": "Europe/Warsaw",
    "GMT Standard Time": "Europe/London",
    "Greenwich Standard Time": "Atlantic/Reykjavik",
    "Eastern Standard Time": "America/New_York",
    "Central Standard Time": "America/Chicago",
    "Pacific Standard Time": "America/Los_Angeles",
    "UTC": "UTC",
}
DURATION = re.compile(r"^([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
DAY_CHARS = 8  # YYYYMMDD
LINE_BYTES = 74
Moment = datetime | date


@dataclass(frozen=True, slots=True)
class Window:
    """The period kept, and the time zone of the person reading."""

    start: datetime
    end: datetime
    zone: ZoneInfo


@dataclass(slots=True)
class _Entry:
    """One VEVENT as written, before its repetitions are unfolded."""

    uid: str = ""
    title: str = ""
    place: str = ""
    start: Moment | None = None
    end: Moment | None = None
    duration: timedelta | None = None
    rule: Rule | None = None
    extra: list[Moment] = field(default_factory=list)
    excluded: list[Moment] = field(default_factory=list)
    replaces: Moment | None = None
    cancelled: bool = False


@dataclass(frozen=True, slots=True)
class _Line:
    name: str
    params: dict[str, str]
    value: str


def _lines(text: str) -> Iterator[_Line]:
    """The content lines, unfolded, with their parameters apart."""
    for line in re.sub(r"\r?\n[ \t]", "", text).splitlines():
        match = re.match(r'([\w-]+)((?:;[\w-]+=(?:"[^"]*"|[^;:"]*)(?:,"[^"]*")*)*):(.*)$', line)
        if not match:
            continue
        params = {
            key.upper(): value.strip('"') for key, value in re.findall(r';([\w-]+)=("[^"]*"|[^;:"]*)', match.group(2))
        }
        yield _Line(match.group(1).upper(), params, match.group(3))


def _unescape(value: str) -> str:
    return re.sub(r"\\([,;\\nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), value).strip()


def _zone(name: str, fallback: ZoneInfo) -> ZoneInfo:
    """The zone of a TZID: IANA, Windows, or an IANA name behind a prefix; the person's own when unknown."""
    for candidate in (name, WINDOWS_ZONES.get(name, ""), "/".join(name.split("/")[-2:])):
        try:
            if candidate:
                return ZoneInfo(candidate)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            continue
    return fallback


def _moment(line: _Line, value: str, zone: ZoneInfo) -> Moment:
    day = datetime.strptime(value[:DAY_CHARS], "%Y%m%d").date()
    if line.params.get("VALUE") == "DATE" or len(value) == DAY_CHARS:
        return day
    clock = datetime.strptime(value[DAY_CHARS + 1 : DAY_CHARS + 7], "%H%M%S").time()
    if value.endswith("Z"):
        return datetime.combine(day, clock, UTC)
    return datetime.combine(day, clock, _zone(line.params["TZID"], zone) if "TZID" in line.params else zone)


def _duration(value: str) -> timedelta | None:
    match = DURATION.match(value)
    if not match:
        return None
    weeks, days, hours, minutes, seconds = (int(part or 0) for part in match.groups()[1:])
    length = timedelta(weeks=weeks, days=days, hours=hours, minutes=minutes, seconds=seconds)
    return -length if match.group(1) == "-" else length


def _apply(entry: _Entry, line: _Line, zone: ZoneInfo) -> None:
    """Put one property in the entry; the unknown ones are ignored."""
    match line.name:
        case "UID":
            entry.uid = line.value
        case "SUMMARY":
            entry.title = _unescape(line.value)
        case "LOCATION":
            entry.place = _unescape(line.value)
        case "DTSTART":
            entry.start = _moment(line, line.value, zone)
        case "DTEND":
            entry.end = _moment(line, line.value, zone)
        case "DURATION":
            entry.duration = _duration(line.value)
        case "RRULE":
            entry.rule = parse_rule(line.value)
        case "EXDATE":
            entry.excluded += [_moment(line, value, zone) for value in line.value.split(",")]
        case "RDATE" if line.params.get("VALUE") != "PERIOD":
            entry.extra += [_moment(line, value, zone) for value in line.value.split(",")]
        case "RECURRENCE-ID":
            entry.replaces = _moment(line, line.value, zone)
        case "STATUS":
            entry.cancelled = line.value.upper() == "CANCELLED"


def _entries(text: str, zone: ZoneInfo) -> tuple[list[_Entry], str]:
    """The VEVENTs and the calendar's name. A damaged property leaves only its own event incomplete."""
    entries: list[_Entry] = []
    current: _Entry | None = None
    nested, name = 0, ""
    for line in _lines(text):
        if line.name == "BEGIN" and line.value.upper() == "VEVENT":
            current, nested = _Entry(), 0
        elif line.name == "END" and line.value.upper() == "VEVENT" and current:
            entries.append(current)
            current = None
        elif line.name in ("BEGIN", "END"):
            nested += 1 if line.name == "BEGIN" else -1
        elif current and not nested:
            try:
                _apply(current, line, zone)
            except ValueError:
                continue
        elif line.name == "X-WR-CALNAME":
            name = _unescape(line.value)
    return entries, name


def _instant(moment: Moment, zone: ZoneInfo) -> datetime:
    """A comparable instant: a day starts at midnight where the person is."""
    return moment if isinstance(moment, datetime) else datetime.combine(moment, time(), zone)


def _length(entry: _Entry, zone: ZoneInfo) -> timedelta:
    if entry.start is None:
        return timedelta()
    if entry.end is not None:
        if isinstance(entry.start, datetime):
            return max(_instant(entry.end, zone) - _instant(entry.start, zone), timedelta())
        end = entry.end.date() if isinstance(entry.end, datetime) else entry.end
        return max(end - entry.start, timedelta(days=1))
    if entry.duration is not None:
        return entry.duration
    return timedelta() if isinstance(entry.start, datetime) else timedelta(days=1)


def _starts(entry: _Entry, window: Window) -> list[Moment]:
    """Every start of an entry up to the end of the window, exclusions removed."""
    if entry.start is None:
        return []
    starts: list[Moment] = [entry.start]
    if entry.rule:
        starts = list(occurrences(entry.start, entry.rule, window.end))
    excluded = {_instant(moment, window.zone) for moment in entry.excluded}
    return [moment for moment in {*starts, *entry.extra} if _instant(moment, window.zone) not in excluded]


def _event(entry: _Entry, start: Moment, window: Window, calendar: str) -> Event | None:
    """The event at this start, None when it does not touch the window."""
    all_day = not isinstance(start, datetime)
    begin = _instant(start, window.zone)
    length = _length(entry, window.zone)
    finish = _instant(start + length, window.zone) if all_day else begin.astimezone(UTC) + length
    if begin >= window.end or max(finish, begin + timedelta(seconds=1)) <= window.start:
        return None
    if all_day:
        first, last = start.isoformat(), (start + length).isoformat()
    else:
        first, last = begin.astimezone(window.zone).isoformat(), finish.astimezone(window.zone).isoformat()
    return Event(entry.title or "Sans titre", first, last, all_day, entry.place, calendar)


def read_events(text: str, window: Window, calendar: str = "") -> list[Event]:
    """The appointments of an iCalendar text that touch the window, repetitions unfolded, in order."""
    entries, name = _entries(text, window.zone)
    moved = {
        (entry.uid, _instant(entry.replaces, window.zone))
        for entry in entries
        if entry.replaces is not None and entry.uid
    }
    found: list[Event] = []
    for entry in entries:
        if entry.cancelled:
            continue
        for start in _starts(entry, window):
            if entry.replaces is None and (entry.uid, _instant(start, window.zone)) in moved:
                continue
            event = _event(entry, start, window, calendar or name)
            if event:
                found.append(event)
    return sorted(found, key=lambda event: (event.start, event.title))


def _folded(line: str) -> str:
    """A line cut every 75 bytes at most, without breaking a letter."""
    pieces, piece = [], ""
    for letter in line:
        if len((piece + letter).encode()) > LINE_BYTES:
            pieces.append(piece)
            piece = " "
        piece += letter
    return "\r\n".join([*pieces, piece])


def _escaped(text: str) -> str:
    return re.sub(r"([\\,;])", r"\\\1", text).replace("\n", "\\n")


def written_event(event: Event, ident: str, notes: str, now: datetime) -> str:
    """One appointment as a calendar file. Its hours are in universal time, which every program knows."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//dashboard-kit//FR",
        "BEGIN:VEVENT",
        f"UID:{ident}",
        f"DTSTAMP:{now.astimezone(UTC):%Y%m%dT%H%M%SZ}",
        f"DTSTART{_when(event, event.start)}",
        f"DTEND{_when(event, event.end)}",
        f"SUMMARY:{_escaped(event.title)}",
        f"LOCATION:{_escaped(event.place)}",
        f"DESCRIPTION:{_escaped(notes)}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(f"{_folded(line)}\r\n" for line in lines)


def _when(event: Event, moment: str) -> str:
    if event.all_day:
        return f";VALUE=DATE:{moment.replace('-', '')}"
    return f":{datetime.fromisoformat(moment).astimezone(UTC):%Y%m%dT%H%M%SZ}"
