"""Hands the program of the page (`engine/`) what the services of the person answered, and who that person is.

The program has collectors of its own. For what is chosen in the kit (a calendar, a mailbox, a bank, a watch,
newspapers…), it finds here one file per capability, already read, in the shapes of `kit/shapes.py`. A capability
nobody plugged in has no file: the program then does what it does by itself.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kit.collector import Collector
from kit.connections import Connections
from kit.registry import WRITTEN
from kit.shapes import TreatmentData, to_wire

GIVEN = ("calendar", "mail", "bank", "health", "weather", "news", "files")
# Unplugged, these must be emptied: without a file, the program would keep what it last saw.
EMPTIED = ("calendar", "mail")
AI, MUSIC, TREATMENT, NOTES = "ai", "music", "treatment", "notes"
OWNER = "owner.json"
PRIVATE_FILE = 0o600
LOG = logging.getLogger(__name__)


def _text(content: Any) -> str:
    return json.dumps(content, ensure_ascii=False, indent=1)


def _keep(path: Path, text: str) -> bool:
    """Write a file in one go, unless it already says this; whether it changed."""
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    beside = path.with_name(f".{path.name}.new")
    beside.touch(mode=PRIVATE_FILE)
    beside.write_text(text, encoding="utf-8")
    os.replace(beside, path)
    return True


class Giving:
    """What the kit tells the program: `folder` is where it looks for the data, `config` where its settings are."""

    def __init__(self, collector: Collector, connections: Connections, folder: Path, config: Path) -> None:
        self._collector, self._connections = collector, connections
        self._folder, self._config = folder, config
        self._made: dict[str, Callable[[], dict[str, Any] | None]] = {
            AI: self._models,
            MUSIC: self._music,
            TREATMENT: self._treatment,
            NOTES: self._notes,
        }
        self._lock = threading.Lock()  # a change made in the page is told at once, beside the passes

    @property
    def zone(self) -> str:
        """The time zone of the person."""
        return self._connections.zone().key

    def refresh(self) -> set[str]:
        """Write what changed since the last time; the capabilities it concerns."""
        data = {**self._collector.copied(GIVEN), **{name: make() for name, make in self._made.items()}}
        with self._lock:
            return {name for name in (*GIVEN, *self._made) if self._give(name, data.get(name))}

    def tell_change(self, capability: str) -> None:
        """Write one list again, just after the page changed it."""
        with self._lock:
            self._give(capability, self._made[capability]())

    def _treatment(self) -> dict[str, Any] | None:
        """The medicines, and the lists the page of the program may write in."""
        if not self._connections.usable(TREATMENT):
            return None
        read = self._collector.copied((TREATMENT,)).get(TREATMENT) or to_wire(TreatmentData())
        return {**read, "lists": self._lists(TREATMENT)}

    def _notes(self) -> dict[str, Any] | None:
        """Where a note can be written, never what one says: it may hold a password (see `kit/gateway.py`)."""
        return {"lists": self._lists(NOTES)} if self._connections.usable(NOTES) else None

    def _lists(self, capability: str) -> list[dict[str, str]]:
        """Those the page may write in."""
        plugged = self._connections.usable(capability)
        return [{"id": item.id, "name": item.name} for item in plugged if self._connections.feed(item) == WRITTEN]

    def _music(self) -> dict[str, Any] | None:
        """What the music services can do, never what is heard: some forbid writing it (see `kit/gateway.py`)."""
        if not self._connections.usable(MUSIC):
            return None
        return {"heard": True, "player": self._connections.player() is not None}

    def _models(self) -> dict[str, Any] | None:
        """The AIs one can talk with, and the one the person lets read their data by itself."""
        plugged = self._connections.usable(AI)
        if not plugged:
            return None
        writer = self._connections.config()["writer"]
        models = [{"id": item.id, "name": item.name} for item in plugged]
        return {"models": models, "writer": writer if any(item.id == writer for item in plugged) else ""}

    def _give(self, name: str, data: dict[str, Any] | None) -> bool:
        path = self._folder / f"{name}.json"
        if data is not None:
            return _keep(path, _text(data))
        if not path.is_file():
            return False
        if name in EMPTIED:
            return _keep(path, _text({}))
        path.unlink()
        return True

    def introduce(self) -> bool:
        """Give the first name the person wrote here; whether it changed. The rest of that file stays theirs."""
        name, path = self._connections.config()["name"], self._config / OWNER
        try:
            known = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except ValueError as error:
            LOG.warning("%s is unreadable: %s", path, error)
            return False
        if not name or known.get("first_name") == name:
            return False
        return _keep(path, _text({**known, "first_name": name}))
