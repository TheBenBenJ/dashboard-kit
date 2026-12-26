"""The appointments given: whole days and hours, as `collectors/agenda.py` files them."""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class GivenEvent:
    """One appointment, its bounds in the local time of the person; the end of a whole day is the day after."""

    calendar: str
    title: str
    place: str
    start: datetime.datetime
    end: datetime.datetime
    whole_day: bool

    @classmethod
    def from_given(cls, event: dict[str, Any]) -> GivenEvent:
        """Read one appointment of `calendar.json`."""
        whole_day = bool(event.get("all_day"))
        return cls(
            calendar=event.get("calendar") or "",
            title=event["title"],
            place=event.get("place") or "",
            start=_local(event["start"], whole_day),
            end=_local(event["end"], whole_day),
            whole_day=whole_day,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the keys `file_event` reads (those of the EventKit reader)."""
        return {
            "calendrier": self.calendar,
            "titre": self.title,
            "lieu": self.place,
            "journee": self.whole_day,
            "recurrent": False,
        }


def _local(text: str, whole_day: bool) -> datetime.datetime:
    """A moment as a naive local one; a day has no zone and must not be moved."""
    moment = datetime.datetime.fromisoformat(text)
    return moment if whole_day or moment.tzinfo is None else moment.astimezone().replace(tzinfo=None)


def given_events(data: dict[str, Any]) -> list[GivenEvent]:
    """Every appointment of `calendar.json`."""
    return [GivenEvent.from_given(event) for event in data.get("events", [])]
