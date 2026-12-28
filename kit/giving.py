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

from kit.brands import brand_of
from kit.collector import Collector
from kit.connections import Connections
from kit.registry import WRITTEN
from kit.runner import Runner
from kit.shapes import TreatmentData, to_wire

GIVEN = ("calendar", "mail", "bank", "health", "news", "files")
# Unplugged, these must be emptied: without a file, the program would keep what it last saw.
EMPTIED = ("calendar", "mail")
# The page asks for it each time it opens: only its coming and going changes what is built.
AI, MUSIC, TREATMENT, NOTES, WEATHER, HOME = "ai", "music", "treatment", "notes", "weather", "home"
CAR, GROCERIES = "car", "groceries"
# The parts whose records (« fiches ») complete the screens of the program, in one file.
RECORDS, RECORDED = "records", ("wealth", CAR, GROCERIES, "medical")
LIVE = (CAR,)
ROUTINES = "routines"  # no capability: what the AI wrote for the home page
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

    def __init__(
        self, collector: Collector, connections: Connections, runner: Runner, folder: Path, config: Path
    ) -> None:
        self._collector, self._connections, self._runner = collector, connections, runner
        self._folder, self._config = folder, config
        self._made: dict[str, Callable[[], dict[str, Any] | None]] = {
            AI: self._models,
            MUSIC: self._music,
            TREATMENT: self._treatment,
            NOTES: self._notes,
            WEATHER: self._weather,
            HOME: self._home,
            CAR: self._car,
            GROCERIES: self._groceries,
            ROUTINES: self._answers,
            RECORDS: self._records,
        }
        self._town = self._place()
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

    def _weather(self) -> dict[str, Any] | None:
        """The forecast, and the services that ask to be named beside it."""
        read = self._collector.copied((WEATHER,)).get(WEATHER)
        return {**read, "credits": self._connections.credits(WEATHER)} if read else None

    def _answers(self) -> dict[str, Any] | None:
        """What the routines wrote for the home page, when one of them wrote something."""
        answers = [answer for answer in self._runner.answers() if answer["text"]]
        return {"answers": answers} if answers else None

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

    def _home(self) -> dict[str, Any] | None:
        """That a home can be driven. What is on changes at any time: it is asked (see `kit/gateway.py`)."""
        return {"driven": True} if self._connections.usable(HOME) else None

    def _car(self) -> dict[str, Any] | None:
        """The last reading of the car: what the person wrote about it is in the records."""
        cars = self._collector.copied((CAR,)).get(CAR, {}).get("read")
        return cars[0] if cars else None

    def _groceries(self) -> dict[str, Any] | None:
        """The mails of the shops, when a mailbox is read for them."""
        if all(self._connections.manifest(item).records for item in self._connections.usable(GROCERIES)):
            return None
        read = self._collector.copied((GROCERIES,)).get(GROCERIES)
        return {"mails": read["mails"]} if read else None

    def _records(self) -> dict[str, Any] | None:
        """What the person wrote or imported, by part, with what they answered beside it."""
        read = self._collector.copied(RECORDED)
        told = {part: read[part] for part in RECORDED if read.get(part, {}).get("records")}
        if not told:
            return None
        kept = ("id", "kind", "values")
        records = {part: [{key: item[key] for key in kept} for item in data["records"]] for part, data in told.items()}
        settings = {part: data["settings"] for part, data in told.items() if data["settings"]}
        return {**records, "settings": settings}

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
        counts: dict[str, int] = {}
        for item in plugged:
            counts[item.name] = counts.get(item.name, 0) + 1
        models: list[dict[str, str]] = []
        seen: dict[str, int] = {}
        for item in plugged:
            if counts[item.name] == 1:
                label = item.name
            else:
                model_name = str(item.settings.get("model") or "").strip()
                seen[item.name] = seen.get(item.name, 0) + 1
                suffix = model_name or str(seen[item.name])
                label = f"{item.name} ({suffix})"
                if any(entry["name"] == label for entry in models):
                    label = f"{item.name} ({seen[item.name]})"
            entry = {"id": item.id, "name": label}
            domain = brand_of(self._connections.manifest(item), item.settings).domain
            if domain:
                entry["domain"] = domain
            models.append(entry)
        return {"models": models, "writer": writer if any(item.id == writer for item in plugged) else ""}

    def _give(self, name: str, data: dict[str, Any] | None) -> bool:
        path = self._folder / f"{name}.json"
        if data is not None:
            was_there = path.is_file()
            return _keep(path, _text(data)) and not (was_there and name in LIVE)
        if not path.is_file():
            return False
        if name in EMPTIED:
            return _keep(path, _text({}))
        path.unlink()
        return True

    def _place(self) -> str:
        """The town whose weather the program was last given."""
        try:
            given = json.loads((self._folder / f"{WEATHER}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        return str(given.get("place") or "")

    def _said(self, known: dict[str, Any]) -> dict[str, Any]:
        """What the person chose here, among what the program knows of them (`known`).

        Their town is the one of the weather, unless they wrote another one in the file.
        """
        config, town = self._connections.config(), self._place()
        said = {"first_name": config["name"]} if config["name"] else {}
        if town and known.get("city", "") in ("", self._town):
            said["city"] = town
        self._town = town
        return said if config["logos"] == known.get("logos", True) else {**said, "logos": config["logos"]}

    def introduce(self) -> bool:
        """Tell who the person is and what they refuse; whether it changed. The rest of that file stays theirs."""
        path = self._config / OWNER
        try:
            known = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except ValueError as error:
            LOG.warning("%s is unreadable: %s", path, error)
            return False
        told = {**known, **self._said(known)}
        return told != known and _keep(path, _text(told))
