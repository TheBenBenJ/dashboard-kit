"""The contract of a chore: a routine that acts by itself, in a folder that says what it depends on.

`chore.json` names its needs (a music service that can create playlists, an AI…), what it changes and what to ask the
person. `chore.py` has two functions: `plan` says what it would do, `apply` does one of these things. A trial stops
after `plan`. A chore never sees a password nor an address: it asks its services for the abilities it declared.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

from kit.abilities import BY_ID
from kit.contract import PROVIDER_ID, Field, ManifestError, ProviderError, read_field
from kit.registry import load_module
from kit.schedule import AT, EVERY, Schedule

BUILT_IN = Path(__file__).resolve().parent.parent / "chores"
MODES = (EVERY, AT)
FIELD_TYPES = ("text", "number", "textarea", "select", "checks")  # a secret belongs to a service
UNEXPECTED = "cette routine a rencontré un problème inattendu"
LOG = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Need:
    """One service a chore depends on: the capability, and what it must be able to do (`kit/abilities.py`)."""

    key: str
    label: str
    capability: str
    does: tuple[str, ...]
    optional: bool = False

    @classmethod
    def read(cls, raw: dict[str, Any]) -> Need:
        """One need of `chore.json`; ManifestError when it asks for something no service of its kind can do."""
        need = cls(**{**raw, "does": tuple(raw.get("does", []))})
        known = [item for item in need.does if item in BY_ID and BY_ID[item].capability == need.capability]
        if not need.does or len(known) < len(need.does):
            raise ManifestError(f"need {need.key}: unknown ability in {', '.join(need.does) or 'nothing'}")
        return need


@dataclass(frozen=True, slots=True)
class ChoreManifest:
    """A chore as its `chore.json` declares it. `effects` says what it changes, and what it never does."""

    id: str
    name: str
    summary: str
    needs: tuple[Need, ...]
    effects: tuple[str, ...]
    schedule: Schedule
    fields: tuple[Field, ...] = ()

    @property
    def uses_ai(self) -> bool:
        """Whether what it reads may go to an AI."""
        return any(need.capability == "ai" for need in self.needs)

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page, without the needs: their state depends on what is plugged in."""
        return {
            "id": self.id,
            "name": self.name,
            "summary": self.summary,
            "effects": list(self.effects),
            "schedule": self.schedule.to_dict(),
            "fields": [item.to_dict() for item in self.fields],
        }


@dataclass(frozen=True, slots=True)
class Change:
    """One thing a chore does: what it fills (`target`, a name of its own), with what, and what `apply` needs for it.

    `items` names what it moves, to be shown; it is not kept when the service forbids a copy.
    """

    target: str
    label: str
    items: tuple[str, ...] = ()
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self, *, named: bool = True) -> dict[str, Any]:
        """Serialize for the page and the journal."""
        return {"target": self.target, "label": self.label, "items": list(self.items) if named else []}


@dataclass(frozen=True, slots=True)
class Service:
    """A service as a chore sees it: its name, and the abilities the chore declared."""

    name: str
    ask: Callable[..., Any]


@dataclass(frozen=True, slots=True)
class Job:
    """What a chore receives.

    `succeeded` is its last pass that went to its end, None before the first. `memory` is its own, to fill: it is given
    back at the next pass, and stays empty when a service forbids a copy.
    """

    settings: dict[str, Any]
    now: datetime
    timezone: ZoneInfo
    services: dict[str, Service]
    succeeded: datetime | None = None
    memory: dict[str, Any] = field(default_factory=dict)

    def text(self, key: str) -> str:
        """A setting as stripped text, empty when it is missing."""
        return str(self.settings.get(key) or "").strip()

    def number(self, key: str, default: int) -> int:
        """A setting as a whole number, `default` when it is missing or unreadable."""
        try:
            return int(self.settings.get(key) or default)
        except (TypeError, ValueError):
            return default


@dataclass(frozen=True, slots=True)
class Chore:
    """A chore ready to pass: its manifest and its loaded module."""

    manifest: ChoreManifest
    module: ModuleType

    def plan(self, job: Job) -> list[Change]:
        """What a pass would do."""
        return list(self._call("plan", job))

    def apply(self, job: Job, change: Change) -> None:
        """Do one of the things planned."""
        self._call("apply", job, change)

    def _call(self, name: str, *arguments: Any) -> Any:
        try:
            return getattr(self.module, name)(*arguments)
        except ProviderError:
            raise
        except Exception as error:
            LOG.exception("chore %s failed", self.manifest.id)
            raise ProviderError(UNEXPECTED) from error


def load_manifest(path: Path) -> ChoreManifest:
    """Read and check one `chore.json`; ManifestError says which rule it breaks."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        manifest = ChoreManifest(
            **{
                **raw,
                "needs": tuple(map(Need.read, raw["needs"])),
                "effects": tuple(raw["effects"]),
                "schedule": Schedule.from_payload(raw["schedule"], MODES),
                "fields": tuple(map(read_field, raw.get("fields", []))),
            }
        )
    except (OSError, ValueError, KeyError, TypeError, ProviderError) as error:
        raise ManifestError(f"{path}: {error}") from error
    if not PROVIDER_ID.match(manifest.id) or manifest.id != path.parent.name:
        raise ManifestError(f"{path}: the id must be the folder's name")
    if not manifest.needs or not manifest.effects:
        raise ManifestError(f"{path}: a chore says what it needs and what it changes")
    if any(item.type not in FIELD_TYPES for item in manifest.fields):
        raise ManifestError(f"{path}: a chore asks for {', '.join(FIELD_TYPES)} only")
    return manifest


def load_chore(folder: Path) -> Chore:
    """Load one chore folder and check it has its two functions."""
    manifest = load_manifest(folder / "chore.json")
    module = load_module(folder / "chore.py", "chore")
    if any(not callable(getattr(module, name, None)) for name in ("plan", "apply")):
        raise ManifestError(f"{manifest.id}: chore.py lacks plan or apply")
    return Chore(manifest, module)


def discover_chores(*extra: Path) -> dict[str, Chore]:
    """Every valid chore by id: those of `chores/`, then those the person dropped. A broken one is logged, left out."""
    found: dict[str, Chore] = {}
    for path in _folders((BUILT_IN, *extra)):
        try:
            chore = load_chore(path)
        except Exception as error:  # noqa: BLE001 - loading runs the plugin's code: it may raise anything
            LOG.error("chore %s ignored: %s", path.name, error)
            continue
        found[chore.manifest.id] = chore
    return found


def _folders(roots: Iterable[Path]) -> list[Path]:
    return [path.parent for root in roots for path in sorted(root.glob("*/chore.json"))]
