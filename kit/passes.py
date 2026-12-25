"""What passes by itself at its rhythm, a question to an AI or a chore: one at a time, in a queue, with its journal."""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from typing import Any, Generic, Protocol, TypeVar

from kit.connections import Connections
from kit.contract import ProviderError
from kit.journal import FAILED, last_pass, recorded
from kit.schedule import NEW, Schedule
from kit.shapes import Message
from kit.store import Store

LOG = logging.getLogger(__name__)


class Planned(Protocol):
    """What can pass by itself. An hour already gone the day its rhythm is chosen (`since`) is not caught up."""

    @property
    def id(self) -> str:
        """Its name in the settings and in the journal."""

    @property
    def name(self) -> str:
        """The one the person gave it."""

    @property
    def schedule(self) -> Schedule:
        """When it passes."""

    @property
    def since(self) -> float:
        """The timestamp of its last change of rhythm."""


Item = TypeVar("Item", bound=Planned)


@dataclass(frozen=True, slots=True)
class Outcome:
    """How a pass went: its state for the journal, a word on it, and what it changes in what is kept of the item."""

    state: str
    detail: str = ""
    kept: dict[str, Any] = field(default_factory=dict)


class Passes(Generic[Item]):
    """Makes the passes of some items. Whoever inherits says what they are, when they are ready and what one does."""

    def __init__(self, store: Store, connections: Connections) -> None:
        self._store = store
        self._connections = connections
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._queued: set[str] = set()
        self._queues: defaultdict[str, ThreadPoolExecutor] = defaultdict(partial(ThreadPoolExecutor, 1, "routine"))

    def items(self) -> list[Item]:
        """Those the person has."""
        raise NotImplementedError

    def _is_ready(self, item: Item) -> bool:
        """Whether a pass has a chance to work."""
        raise NotImplementedError

    def _queue_of(self, item: Item) -> str:
        """The queue an item waits in: two items of the same queue never pass together."""
        raise NotImplementedError

    def _pass(self, item: Item, entry: dict[str, Any], only_new: bool) -> Outcome:
        """One pass, with what the former ones kept."""
        raise NotImplementedError

    def entry(self, ident: str) -> dict[str, Any]:
        """What is kept of an item: its last result and its last passes."""
        return self._store.read_cache(f"{ident}.json", {})

    def times(self, item: Item) -> dict[str, Any]:
        """When an item passed and will pass, for the page."""
        entry = self.entry(item.id)
        coming = item.schedule.next(*self._last(item, entry), datetime.now(self._connections.zone()))
        return {
            "error": entry.get("error", ""),
            "runs": entry.get("runs", []),
            "next": coming.isoformat() if coming else "",
            "running": self._locks[item.id].locked(),
        }

    def run(self, item: Item, *, only_new: bool = False) -> None:
        """One pass. A failure is kept with the item, then raised for whoever asked."""
        with self._locks[item.id]:
            entry, begun = self.entry(item.id), time.time()
            zone = self._connections.zone()
            try:
                outcome = self._pass(item, entry, only_new)
            except ProviderError as error:
                self._keep(item, recorded(entry, begun, zone, FAILED, str(error)))
                raise
            self._keep(item, {**recorded(entry, begun, zone, outcome.state, outcome.detail), **outcome.kept})
        if outcome.state == FAILED:
            raise ProviderError(outcome.detail)

    def _keep(self, item: Item, entry: dict[str, Any]) -> None:
        if any(other.id == item.id for other in self.items()):  # it may have been deleted meanwhile
            self._store.write(f"cache/{item.id}.json", entry)

    def forget(self, ident: str) -> None:
        """Erase what is kept of an item that was deleted."""
        self._store.delete(f"cache/{ident}.json")

    def _send(self, services: tuple[str, ...], message: Message) -> str:
        """Send a message where the person wants it; returns what went wrong, since the pass itself is good."""
        problems = []
        plugged = {item.id: item for item in self._connections.of_capability("notify")}
        for ident in services:
            try:
                if ident not in plugged:
                    raise ProviderError("elle n'est plus branchée")
                provider = self._connections.provider(plugged[ident].provider)
                provider.call("send", self._connections.context(plugged[ident]), message)
            except ProviderError as error:
                problems.append(f"notification non envoyée : {error}")
        return ", ".join(problems)

    @staticmethod
    def _last(item: Item, entry: dict[str, Any]) -> tuple[float, int]:
        last, failures = last_pass(entry)
        return max(last, item.since), failures

    def is_due(self, item: Item, now: datetime) -> bool:
        """Whether an item has to pass by itself."""
        if self._locks[item.id].locked() or not self._is_ready(item):
            return False
        entry = self.entry(item.id)
        if not item.schedule.due(*self._last(item, entry), now):
            return False
        return item.schedule.mode != NEW or self._has_news(item, entry)

    def _has_news(self, item: Item, entry: dict[str, Any]) -> bool:
        """Whether something came since the last pass, for an item that waits for news."""
        raise NotImplementedError

    def run_due(self) -> None:
        """Queue the items that have to pass, without waiting for them: the services are read meanwhile."""
        now = datetime.now(self._connections.zone())
        for item in self.items():
            if item.id not in self._queued and self.is_due(item, now):
                self._queued.add(item.id)
                self._queues[self._queue_of(item)].submit(self._run_queued, item)

    def _run_queued(self, item: Item) -> None:
        try:
            self.run(item, only_new=item.schedule.mode == NEW)
        except ProviderError as error:
            LOG.warning("routine %s: %s", item.id, error)
        except Exception:  # noqa: BLE001 - nobody waits for this pass: its failure must be written somewhere
            LOG.exception("routine %s failed", item.id)
        finally:
            self._queued.discard(item.id)
