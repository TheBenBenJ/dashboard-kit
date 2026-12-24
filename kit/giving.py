"""Hands the program of the page (`engine/`) what the services of the person answered, and who that person is.

The program has collectors of its own. For what is chosen in the kit (a calendar, a mailbox, a bank, a watch,
newspapers…), it finds here one file per capability, already read, in the shapes of `kit/shapes.py`. A capability
nobody plugged in has no file: the program then does what it does by itself.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from kit.collector import Collector
from kit.connections import Connections

GIVEN = ("calendar", "mail", "bank", "health", "weather", "news")
# Unplugged, these must be emptied: without a file, the program would keep what it last saw.
EMPTIED = ("calendar", "mail")
AI, MUSIC = "ai", "music"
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

    @property
    def zone(self) -> str:
        """The time zone of the person."""
        return self._connections.zone().key

    def refresh(self) -> set[str]:
        """Write what changed since the last time; the capabilities it concerns."""
        data = {**self._collector.copied(GIVEN), AI: self._models(), MUSIC: self._music()}
        return {name for name in (*GIVEN, AI, MUSIC) if self._give(name, data.get(name))}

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
