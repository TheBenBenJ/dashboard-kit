"""The recent WhatsApp and Messages conversations and the missed calls the Mac relays (`dashboard-messages.json`).

Written on the Mac by `collectors/messages.py --relay`, pushed every 5 minutes by the Mac relay (`mac/mac-relay.sh` of
home-server) into the server's relay folder, read by `write_brief_parts/message_pipeline.py`, which turns the upcoming
events they mention and the calls to return into « À traiter » items. The keys are English: a contract between those
two programs only, never sent to the page (the page gets only the items' summaries).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

RELAY_FILE = "dashboard-messages.json"
SOURCE_STATE_OK = "ok"
SOURCE_STATE_MISSING = "missing"  # the app is not installed on the Mac: nothing to report
SOURCE_STATE_DENIED = "denied"  # macOS refused the access (Full Disk Access of « Dashboard messages »)
SOURCE_STATE_NO_JUNK_FILTER = "no junk filter"  # the calls are read, but the junk column is absent: junk is unknown
SOURCES = ("messages", "whatsapp")  # the sources of conversations
CALLS_SOURCE = "calls"  # the Mac's call history: the iPhone's calls, synced through iCloud
READ_SOURCES = (*SOURCES, CALLS_SOURCE)  # every source the Mac's reader reports a state for


def _text(data: dict[str, Any], key: str) -> str:
    """A string field of the relay, "" when absent; any other type is a damaged relay."""
    value = data.get(key, "")
    if not isinstance(value, str):
        raise ValueError(f"{key}: text expected, got {type(value).__name__}")
    return value


@dataclass(slots=True, frozen=True)
class RelayedMessage:
    """One message of a conversation: when, who (empty when the owner wrote it) and what."""

    at: str
    from_me: bool
    sender: str
    text: str
    message_id: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the relay's keys."""
        return {"at": self.at, "from_me": self.from_me, "sender": self.sender, "text": self.text, "id": self.message_id}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RelayedMessage:
        """Read one message of the relay; a missing date or a non-text field raises ValueError."""
        at = _text(data, "at")
        if not at:
            raise ValueError("message without a date")
        return cls(
            at=at,
            from_me=bool(data.get("from_me")),
            sender=_text(data, "sender"),
            text=_text(data, "text"),
            message_id=_text(data, "id"),
        )


@dataclass(slots=True)
class Conversation:
    """One conversation: its stable key (`<source>:<chat>`), the app it comes from, its name and its last messages.

    `contact` is the other person's address for a conversation with one person (a phone number for WhatsApp, a number
    or an e-mail for Messages), empty for a group.
    """

    key: str
    source: str
    name: str
    group: bool
    contact: str
    messages: list[RelayedMessage] = field(default_factory=list)

    @property
    def last_at(self) -> str:
        """The time of the last message, "" without message."""
        return self.messages[-1].at if self.messages else ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the relay's keys."""
        return {
            "key": self.key,
            "source": self.source,
            "name": self.name,
            "group": self.group,
            "contact": self.contact,
            "messages": [message.to_dict() for message in self.messages],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Conversation:
        """Read one conversation of the relay; an unknown source or a damaged message raises ValueError."""
        source = _text(data, "source")
        if source not in SOURCES:
            raise ValueError(f"unknown source {source!r}")
        messages = data.get("messages", [])
        if not isinstance(messages, list):
            raise ValueError("messages: list expected")
        return cls(
            key=_text(data, "key"),
            source=source,
            name=_text(data, "name"),
            group=bool(data.get("group")),
            contact=_text(data, "contact"),
            messages=[RelayedMessage.from_dict(message) for message in messages],
        )


@dataclass(slots=True, frozen=True)
class MissedCall:
    """Someone to call back: calls left unanswered since the last call with them, in either direction.

    `key` is stable per caller (`call:<number's last digits or address>`), `number` what to dial ("" when the caller
    is only known by an e-mail, as on FaceTime), `service` the app that rang ("phone", "facetime", "whatsapp").
    """

    key: str
    caller: str
    number: str
    service: str
    count: int
    last_at: str
    known: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the relay's keys."""
        return {
            "key": self.key,
            "caller": self.caller,
            "number": self.number,
            "service": self.service,
            "count": self.count,
            "last_at": self.last_at,
            "known": self.known,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MissedCall:
        """Read one missed call of the relay; a missing key or date, or a non-text field, raises ValueError."""
        key, last_at = _text(data, "key"), _text(data, "last_at")
        if not key or not last_at:
            raise ValueError("missed call without a key or a date")
        return cls(
            key=key,
            caller=_text(data, "caller"),
            number=_text(data, "number"),
            service=_text(data, "service"),
            count=int(data.get("count") or 1),
            last_at=last_at,
            known=bool(data.get("known")),
        )


@dataclass(slots=True)
class MessagesRelay:
    """What the Mac read: when, over how many days, the state of each source, the conversations, the error of a
    failed reading (the conversations and calls of the last good reading are then kept) and the calls to return."""

    read_at: str
    days: int
    sources: dict[str, str]
    conversations: list[Conversation] = field(default_factory=list)
    error: str = ""
    missed_calls: list[MissedCall] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the relay's keys."""
        return {
            "read_at": self.read_at,
            "days": self.days,
            "sources": dict(self.sources),
            "conversations": [conversation.to_dict() for conversation in self.conversations],
            "error": self.error,
            "missed_calls": [call.to_dict() for call in self.missed_calls],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MessagesRelay:
        """Read the relay document; a damaged shape raises ValueError."""
        if not isinstance(data, dict):
            raise ValueError("relay: object expected")
        sources = data.get("sources", {})
        conversations = data.get("conversations", [])
        missed_calls = data.get("missed_calls", [])  # absent from the relays written before the calls were read
        if not isinstance(sources, dict) or not isinstance(conversations, list) or not isinstance(missed_calls, list):
            raise ValueError("relay: sources object, conversations and missed_calls lists expected")
        return cls(
            read_at=_text(data, "read_at"),
            days=int(data.get("days") or 0),
            sources={str(name): str(state) for name, state in sources.items()},
            conversations=[Conversation.from_dict(conversation) for conversation in conversations],
            error=_text(data, "error"),
            missed_calls=[MissedCall.from_dict(call) for call in missed_calls],
        )


def read_relay(path: Path) -> MessagesRelay | None:
    """The relay at `path`, None when the Mac never sent one; a damaged file raises ValueError."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    return MessagesRelay.from_dict(json.loads(text))
