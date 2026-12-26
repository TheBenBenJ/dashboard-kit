"""Conversations and memory cards of the « Discuter » panel: their shapes, their two stores and the 30-day rule.

The Dashboard keeps the conversations itself instead of resuming a session of the `claude` program: that would leave
them in its own folder, outside `data/`, and freeze the figures of the first message. They are private: never logged,
never copied to a ticket. The memory cards hold what the owner wrote or validated and are backed up at night
(tools/backup_records.py); the conversations are not, and leave 30 days after their last message.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.json_store import NEW_FILE_MODE, write_json_atomic
from core.paths import store_path

USER, MODEL = "toi", "modele"
RUNNING, DONE, STOPPED, INTERRUPTED, LIMITED, SIGNED_OUT, FAILED = (
    "en_cours",
    "fini",
    "arrete",
    "interrompu",
    "limite",
    "deconnecte",
    "echec",
)
RETRYABLE = (STOPPED, INTERRUPTED, LIMITED, SIGNED_OUT, FAILED)
KEEP_SECONDS = 30 * 86400  # a conversation leaves 30 days after its last message
ARCHIVE_MAX = 30  # previous conversations kept per section
PREVIEW_MAX_CHARS = 90
CARD_MAX_CHARS = 15_000


def conversations_file() -> Path:
    """Where the conversations live."""
    return store_path("section-chats.json")


def cards_file() -> Path:
    """Where the memory cards live."""
    return store_path("section-memory.json")


@dataclass(slots=True)
class ChatMessage:
    """One message; `status` and what follows only matter for the model's."""

    id: str
    role: str
    text: str
    at: int
    model: str = ""
    status: str = DONE
    resumes_at: int | None = None  # when Claude's usage limit ends (Unix seconds)
    relaunches: int = 0  # automatic relaunches after a restart of the server
    validated: dict[str, str] = field(default_factory=dict)  # result of each validated proposal, by its rank

    def to_dict(self) -> dict[str, Any]:
        """The wire and store form (French keys)."""
        return {
            "id": self.id,
            "role": self.role,
            "texte": self.text,
            "quand": self.at,
            "modele": self.model,
            "etat": self.status,
            "retour": self.resumes_at,
            "relances": self.relaunches,
            "validees": self.validated,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ChatMessage:
        """A message read back from the store."""
        return cls(
            id=str(raw["id"]),
            role=str(raw["role"]),
            text=str(raw["texte"]),
            at=int(raw["quand"]),
            model=str(raw.get("modele") or ""),
            status=str(raw.get("etat") or DONE),
            resumes_at=raw.get("retour"),
            relaunches=int(raw.get("relances") or 0),
            validated=dict(raw.get("validees") or {}),
        )


@dataclass(slots=True)
class PreviousChat:
    """A line of the list of previous conversations."""

    id: str
    title: str
    at: int

    def to_dict(self) -> dict[str, Any]:
        """The wire form (French keys)."""
        return {"id": self.id, "titre": self.title, "quand": self.at}


@dataclass(slots=True)
class SectionChats:
    """The current conversation of one section and the previous ones, latest first."""

    current: list[ChatMessage] = field(default_factory=list)
    previous: list[list[ChatMessage]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """The store form."""
        return {
            "messages": [message.to_dict() for message in self.current],
            "anciennes": [[message.to_dict() for message in chat] for chat in self.previous],
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SectionChats:
        """The conversations of one section read back from the store."""
        return cls(
            current=[ChatMessage.from_dict(message) for message in raw.get("messages", [])],
            previous=[[ChatMessage.from_dict(message) for message in chat] for chat in raw.get("anciennes", [])],
        )

    def find(self, message_id: Any) -> ChatMessage:
        """An answer by its id, even if its conversation was archived meanwhile."""
        for message in (message for chat in (self.current, *self.previous) for message in chat):
            if message.id == message_id and message.role == MODEL:
                return message
        raise ValueError("réponse introuvable")

    def archive(self) -> None:
        """Put the current conversation at the head of the previous ones and start an empty one."""
        if self.current:
            self.previous = [self.current, *self.previous][:ARCHIVE_MAX]
        self.current = []

    def reopen(self, chat_id: str) -> None:
        """Make a previous conversation the current one; the current one takes its place among the previous."""
        chat = next((chat for chat in self.previous if chat[0].id == chat_id), None)
        if chat is None:
            raise ValueError("discussion introuvable : elle a peut-être plus de 30 jours")
        self.previous = [other for other in self.previous if other is not chat]
        self.archive()
        self.current = chat

    def forget_old(self, now: int) -> bool:
        """Drop the conversations silent for 30 days; True when something left."""
        kept = [chat for chat in self.previous if chat and now - chat[-1].at < KEEP_SECONDS]
        current = self.current if self.current and now - self.current[-1].at < KEEP_SECONDS else []
        changed = len(kept) != len(self.previous) or len(current) != len(self.current)
        self.previous, self.current = kept, current
        return changed

    def previews(self) -> list[PreviousChat]:
        """The previous conversations as the panel lists them: first question and date of the last message."""
        return [
            PreviousChat(id=chat[0].id, title=" ".join(chat[0].text.split())[:PREVIEW_MAX_CHARS], at=chat[-1].at)
            for chat in self.previous
        ]


@dataclass(slots=True)
class MemoryCard:
    """What the owner wants the model to know in a section, in one free text they paste and corrects.

    The model reads it; what it proposes to add only enters by the owner's button.
    """

    text: str = ""
    changed_at: int | None = None

    def with_addition(self, text: str, day: str, now: int) -> MemoryCard:
        """The card with a dated line at its end; ValueError when it is full."""
        return MemoryCard.from_request(f"{self.text}\n\n{day} : {text}", now)

    def to_dict(self) -> dict[str, Any]:
        """The wire and store form (French keys)."""
        return {"texte": self.text, "modifiee": self.changed_at}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> MemoryCard:
        """A card read back from the store."""
        return cls(text=str(raw.get("texte") or ""), changed_at=raw.get("modifiee"))

    @classmethod
    def from_request(cls, text: Any, now: int) -> MemoryCard:
        """A card sent by the panel; ValueError when it is not a text or is too long."""
        if not isinstance(text, str):
            raise ValueError("fiche illisible")
        if len(text) > CARD_MAX_CHARS:
            raise ValueError(f"fiche trop longue : {CARD_MAX_CHARS} caractères au plus")
        return cls(text.strip(), now)


def _read(path: Path) -> dict[str, Any]:
    """The sections of a store, {} when it does not exist yet.

    A damaged file raises: falling back to an empty store would let the next write erase everything.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    return json.loads(text)["rubriques"]


def _write(path: Path, sections: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, {"rubriques": sections}, indent=1, trailing_newline=True, mode=NEW_FILE_MODE)


def load_chats(section: str) -> SectionChats:
    """The conversations of `section`."""
    return SectionChats.from_dict(_read(conversations_file()).get(section, {}))


def save_chats(section: str, chats: SectionChats) -> None:
    """Replace the conversations of `section`, the other sections kept."""
    path = conversations_file()
    _write(path, {**_read(path), section: chats.to_dict()})


def load_card(section: str) -> MemoryCard:
    """The memory card of `section`."""
    return MemoryCard.from_dict(_read(cards_file()).get(section, {}))


def save_card(section: str, card: MemoryCard) -> None:
    """Replace the memory card of `section`, the other sections kept."""
    path = cards_file()
    _write(path, {**_read(path), section: card.to_dict()})
