"""The events the local model reads in one conversation, and the rules that never trust it.

A conversation may hold several events (« demain soir chez papa et le 25 chez maman »): the reading is a list. An hour
is kept only when a message states it (`core/stated_times.py`), and an event leaves the page and the calendar sync as
soon as it is over.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, replace

from core.message_calendar import CalendarEventSpec, build_event_times, conversation_event_key, parse_clock_time
from core.messages_relay import Conversation
from core.stated_times import ClockTime, is_stated, stated_times, without_unstated_times
from write_brief_parts.shapes import JsonDict
from write_brief_parts.text import normalize_generated_text
from write_brief_parts.tunables import ISO_DATE_CHARS

APP_NAMES = {"messages": "Messages", "whatsapp": "WhatsApp"}
EVENTS_KEY = "evenements"  # the list of MESSAGE_EVENT_SCHEMA, in the model's answer and in the cache
MIN_EVENT_MINUTES = 30  # « 12h45/13h » is an arrival window: a shorter gap is never an end time
_RELATIVE_DAY = r"\b(?:après-demain|demain|hier|aujourd['\u2019]hui)\b"
_RELATIVE_MOMENT_PATTERN = re.compile(rf"(?:{_RELATIVE_DAY}|\bce(?:t)?\b)\s+(?=(?:soir|matin|midi|après-midi)\b)", re.I)
_RELATIVE_DAY_PATTERN = re.compile(rf"\s*{_RELATIVE_DAY},?", re.I)


@dataclass(slots=True, frozen=True)
class EventReading:
    """One event of a conversation, as the model read it, with the French keys of MESSAGE_EVENT_SCHEMA."""

    when: str
    title: str
    action: str
    detail: str
    is_calendar_event: bool = False
    start_time: str = ""
    end_time: str = ""
    location: str = ""

    def to_dict(self) -> JsonDict:
        """Serialize with the keys of MESSAGE_EVENT_SCHEMA."""
        return {
            "agenda": self.is_calendar_event,
            "quand": self.when,
            "heure": self.start_time,
            "fin": self.end_time,
            "lieu": self.location,
            "titre": self.title,
            "action": self.action,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, data: object) -> EventReading | None:
        """Read one event of a model answer or of the cache; None when it does not follow the schema."""
        if not isinstance(data, dict) or not isinstance(data.get("agenda", False), bool):
            return None
        required = [data.get(key) for key in ("quand", "titre", "action", "detail")]
        optional = [data.get(key, "") for key in ("heure", "fin", "lieu")]
        if not all(isinstance(text, str) for text in (*required, *optional)):
            return None
        when, title, action, detail = (normalize_generated_text(str(text)) for text in required)
        start_time, end_time, location = (normalize_generated_text(str(text)) for text in optional)
        return cls(
            when=when,
            title=title,
            action=action,
            detail=detail,
            is_calendar_event=data.get("agenda", False),
            start_time=start_time,
            end_time=end_time,
            location=location,
        )

    def event_day(self) -> datetime.date | None:
        """The event's day, None when the conversation gives none (or the model wrote no date)."""
        try:
            return datetime.date.fromisoformat(self.when[:ISO_DATE_CHARS])
        except ValueError:
            return None

    def is_over(self, now: datetime.datetime) -> bool:
        """Past: a timed event after its end (one hour when none is said), another one after its day."""
        day = self.event_day()
        if day is None or day > now.date():
            return False
        if day < now.date():
            return True
        _, end = build_event_times(day, self.start_time, self.end_time)
        ends_at = end.get("dateTime")
        return ends_at is not None and datetime.datetime.fromisoformat(ends_at) <= now.replace(tzinfo=None)

    def to_calendar_spec(self, conversation: Conversation, key: str) -> CalendarEventSpec | None:
        """The Google Calendar event of this reading, None for a reminder or without a valid date."""
        day = self.event_day()
        if not self.is_calendar_event or day is None:
            return None
        return CalendarEventSpec(
            key=key,
            source_app=APP_NAMES[conversation.source],
            conversation_name=conversation.name,
            date=day,
            title=self.title or f"Événement avec {conversation.name}",
            start_time=self.start_time,
            end_time=self.end_time,
            location=self.location,
            action=self.action,
            detail=self.detail,
        )


def _clock(raw: str) -> ClockTime | None:
    """The hour and minute of a strict `HH:MM`, None otherwise."""
    parsed = parse_clock_time(raw)
    return (parsed.hour, parsed.minute) if parsed else None


def _minutes(clock: ClockTime) -> int:
    """The minute of the day."""
    return clock[0] * 60 + clock[1]


def _without_relative_days(text: str) -> str:
    """« Dîner chez papa demain soir » → « Dîner chez papa le soir »: the text is read again on the following days."""
    kept = _RELATIVE_DAY_PATTERN.sub("", _RELATIVE_MOMENT_PATTERN.sub("le ", text)).strip()
    return kept[:1].upper() + kept[1:]


def with_checked_words(reading: EventReading, stated: set[ClockTime]) -> EventReading:
    """The reading without the hours nobody wrote, in its fields and sentences, nor « demain » in its sentences."""
    start, end = _clock(reading.start_time), _clock(reading.end_time)
    if start is None or not is_stated(start, stated):
        start = None
    if (
        start is None
        or end is None
        or not is_stated(end, stated)
        or _minutes(end) - _minutes(start) < MIN_EVENT_MINUTES
    ):
        end = None
    title, action, detail = (
        _without_relative_days(without_unstated_times(text, stated))
        for text in (reading.title, reading.action, reading.detail)
    )
    return replace(
        reading,
        start_time=reading.start_time if start else "",
        end_time=reading.end_time if end else "",
        title=title,
        action=action,
        detail=detail,
    )


def read_events(answer: object) -> list[EventReading] | None:
    """The events of a model answer or of the cache, the soonest first; None when it does not follow the schema."""
    raw_events = answer.get(EVENTS_KEY) if isinstance(answer, dict) else None
    if not isinstance(raw_events, list):
        return None
    events = [EventReading.from_dict(raw) for raw in raw_events]
    if any(event is None for event in events):
        return None
    return sorted((event for event in events if event), key=lambda event: (event.when or "9", event.start_time))


def checked_events(answer: object, conversation: Conversation) -> list[EventReading] | None:
    """The events of a model answer, each hour checked against the messages; None off schema."""
    events = read_events(answer)
    if events is None:
        return None
    stated = stated_times("\n".join(message.text for message in conversation.messages))
    return [with_checked_words(event, stated) for event in events]


def keyed_events(conversation: Conversation, events: list[EventReading]) -> list[tuple[str, EventReading]]:
    """Each event with its own key, from its day: a tick or a calendar entry concerns that event only."""
    ranks: dict[str, int] = {}
    keyed = []
    for event in events:
        day = event.event_day()
        base = conversation_event_key(conversation.key, day.isoformat() if day else "")
        ranks[base] = ranks.get(base, 0) + 1
        keyed.append((base if ranks[base] == 1 else f"{base}#{ranks[base]}", event))
    return keyed
