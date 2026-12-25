"""The chores a person installed: which services each uses, its settings, when it passes and who hears of it."""

from __future__ import annotations

import secrets
import time
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from kit.chores import MODES, Chore
from kit.connections import NAME_CHARS, Connections, check, completed
from kit.contract import ProviderError
from kit.needs import Needs
from kit.schedule import Schedule


@dataclass(frozen=True, slots=True)
class Installed:
    """One chore at work. `links` gives a connection to each need; empty, the first service that can."""

    id: str
    chore: str
    name: str
    schedule: Schedule
    links: dict[str, str] = field(default_factory=dict)
    settings: dict[str, Any] = field(default_factory=dict)
    notify: tuple[str, ...] = ()
    since: float = 0  # when its rhythm was chosen: an hour already gone that day is not caught up

    def to_dict(self) -> dict[str, Any]:
        """Serialize for `config.json` and the page."""
        return {**asdict(self), "schedule": self.schedule.to_dict(), "notify": list(self.notify)}

    def does_the_same_as(self, other: Installed) -> bool:
        """Whether a change leaves its work as it was: only its name, its rhythm or who hears of it moved."""
        return (self.links, self.settings) == (other.links, other.settings)


def _stored(raw: dict[str, Any]) -> Installed:
    schedule = Schedule.from_payload(raw.get("schedule"), MODES)
    return Installed(**{**raw, "schedule": schedule, "notify": tuple(raw.get("notify", ()))})


class InstalledChores:
    """Reads and changes the chores of one dashboard."""

    def __init__(self, connections: Connections, chores: dict[str, Chore], needs: Needs) -> None:
        self._connections = connections
        self._chores = chores
        self._needs = needs
        self._lock = connections.guard

    def all(self) -> list[Installed]:
        """Those whose chore is still there."""
        return [item for item in self._saved() if item.chore in self._chores]

    def _saved(self) -> list[Installed]:
        """All of them: one whose plugin is away for a while keeps its settings."""
        return [_stored(raw) for raw in self._connections.config()["chores"]]

    def find(self, ident: str) -> Installed | None:
        """One installed chore, None when it is gone."""
        return next((item for item in self.all() if item.id == ident), None)

    def chore(self, item: Installed) -> Chore:
        """What an installed chore does."""
        if item.chore not in self._chores:
            raise ProviderError("cette routine n'existe plus")
        return self._chores[item.chore]

    def draft(self, payload: dict[str, Any]) -> Installed:
        """Read the page's form; ProviderError says what is missing, a service or a setting."""
        manifest = self.chore(Installed("", str(payload.get("chore")), "", Schedule())).manifest
        links = payload.get("links") if isinstance(payload.get("links"), dict) else {}
        found = self._needs.resolved(manifest, {key: str(value or "") for key, value in (links or {}).items()})
        given = payload.get("settings")
        settings = completed(manifest, given if isinstance(given, dict) else {})
        check(manifest, settings)
        told = payload.get("notify") if isinstance(payload.get("notify"), list) else []
        plugged = {item.id for item in self._connections.of_capability("notify")}
        return Installed(
            id=str(payload.get("id") or ""),
            chore=manifest.id,
            name=str(payload.get("name") or "").strip()[:NAME_CHARS] or manifest.name,
            schedule=Schedule.from_payload(payload.get("schedule") or manifest.schedule.to_dict(), MODES),
            links={key: connection.id for key, connection in found.items()},
            settings=settings,
            notify=tuple(item for item in dict.fromkeys(map(str, told or [])) if item in plugged),
        )

    def save(self, draft: Installed) -> Installed:
        """Install a chore, or replace the one that has this id."""
        with self._lock:
            items = self._saved()
            before = next((item for item in items if item.id == draft.id), None)
            if draft.id and before is None:
                raise ProviderError("cette routine n'existe plus")
            kept = before is not None and before.schedule == draft.schedule
            saved = replace(
                draft,
                id=draft.id or f"chore-{secrets.token_hex(4)}",
                since=before.since if before and kept else time.time(),
            )
            changed = [saved if item.id == saved.id else item for item in items]
            self._write(changed if before else [*items, saved])
        return saved

    def delete(self, ident: str) -> None:
        """Forget an installed chore; what it did stays done."""
        with self._lock:
            self._write([item for item in self._saved() if item.id != ident])

    def _write(self, items: list[Installed]) -> None:
        self._connections.change_config(chores=[item.to_dict() for item in items])
