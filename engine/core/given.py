"""What the program around this one has already read: one file per kind of data in the folder `DASHBOARD_GIVEN` names.

Run inside dashboard-kit, the services (calendar, mailbox, bank, watch, newspapers…) are chosen and read there, each
with its own password and rhythm. What they answered is given here in one shape whatever the service, and the
collector that owns the store takes it in place of its own source. Without that folder, nothing is given and every
collector reads its own source, as on the server. The shapes are in `docs/workflows/given.md`.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

GIVEN_FOLDER = "DASHBOARD_GIVEN"
AI = "ai"
MUSIC = "music"
GROCERIES = "groceries"
GIVEN_SOURCE = "branche"  # `source` of a store whose content was given


@dataclass(frozen=True, slots=True)
class AiModel:
    """A model one can talk with: its name for the server, for the page, and optionally its brand's site."""

    id: str
    name: str
    domain: str = ""

    def to_dict(self) -> dict[str, str]:
        """The shape sent to the page."""
        wire = {"id": self.id, "nom": self.name}
        if self.domain:
            wire["domaine"] = self.domain
        return wire


@dataclass(frozen=True, slots=True)
class GivenAi:
    """The models the person plugged in, and the one allowed to read their data by itself (`writer`, "" for none)."""

    models: tuple[AiModel, ...] = ()
    writer: str = ""


def given_ai() -> GivenAi | None:
    """The models of the program around this one; None when there is none around: this one then has its own."""
    if not is_run_inside():
        return None
    told = given(AI) or {}
    models = tuple(
        AiModel(str(item["id"]), str(item["name"]), str(item.get("domain") or "")) for item in told.get("models", [])
    )
    return GivenAi(models, str(told.get("writer") or ""))


@dataclass(frozen=True, slots=True)
class GivenMusic:
    """What the plugged-in music services can do. Their content is never given: it is asked (`core/around.py`)."""

    tells_what_is_heard: bool
    has_player: bool


def is_run_inside() -> bool:
    """Whether another program chooses and reads the services."""
    return bool(os.environ.get(GIVEN_FOLDER, "").strip())


def given_music() -> GivenMusic | None:
    """None without a music service plugged in around this program."""
    told = given(MUSIC)
    return None if told is None else GivenMusic(bool(told.get("heard")), bool(told.get("player")))


def given_path(name: str) -> Path | None:
    """The file of one kind of data (`calendar`, `mail`…), None when nothing gives it."""
    folder = os.environ.get(GIVEN_FOLDER, "").strip()
    path = Path(folder).expanduser() / f"{name}.json"
    return path if folder and path.is_file() else None


def given(name: str) -> dict[str, Any] | None:
    """What was read of one kind of data, None when nothing gives it: the collector then reads its own source."""
    path = given_path(name)
    if path is None:
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: an object is expected")
    return data


def is_newer(names: tuple[str, ...], store: Path) -> bool:
    """Whether one of these kinds of data was given since `store` was written."""
    written = store.stat().st_mtime if store.exists() else 0.0
    return any(path.stat().st_mtime > written for name in names if (path := given_path(name)))
