"""Collects the data of each connection in the background and keeps the last good answer.

A service that fails keeps its former data on screen; only its line in the settings says what is wrong. The data of a
service that forbids copies, and the notes, stay in memory: they are read again when the dashboard starts.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, cast

from kit.capabilities import BY_ID
from kit.connections import Connection, Connections
from kit.contract import Manifest, ProviderError
from kit.journal import DONE, FAILED, last_pass, recorded
from kit.merge import merge
from kit.registry import READ, SENT
from kit.shapes import RecordsData, to_wire
from kit.store import Store

LOOP_SECONDS = 20
WORKERS = 4
FRESH_SECONDS = 120  # a routine does not have a service read again when it was read this recently


def _shapes(manifest: Manifest) -> tuple[type, ...]:
    """What a provider may answer: the data of its capability, or the records it declares."""
    shape = BY_ID[manifest.capability].shape
    return (*((shape,) if shape else ()), *((RecordsData,) if manifest.records else ()))


class Collector:
    """Runs the providers of the saved connections."""

    def __init__(self, store: Store, connections: Connections) -> None:
        self._store = store
        self._connections = connections
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._memory: dict[str, Any] = {}  # by connection, the data that must not be written
        self._outdated: set[str] = set()  # those something was changed in since they were read
        self._pool = ThreadPoolExecutor(WORKERS, thread_name_prefix="collect")

    def entry(self, ident: str) -> dict[str, Any]:
        """The last data of a connection and the state of its last collection."""
        entry: dict[str, Any] = self._store.read_cache(f"{ident}.json", {})
        return {**entry, "data": self._memory[ident]} if ident in self._memory else entry

    def _forbids(self, connection: Connection, use: str) -> bool:
        return use in self._connections.manifest(connection).forbids

    def _is_copied(self, connection: Connection) -> bool:
        """Whether its data may be written on the disk."""
        return BY_ID[self._connections.manifest(connection).capability].copied and not self._forbids(connection, "disk")

    def refresh(self, connection: Connection) -> None:
        """Collect one connection now; a collection already under way is waited for, not repeated."""
        lock = self._locks[connection.id]
        if not lock.acquire(blocking=False):
            with lock:
                return
        try:
            self._collect(connection)
        finally:
            lock.release()

    def refresh_brought(self, connection: Connection) -> None:
        """Collect what was just sent or written: a collection already under way may have missed it."""
        with self._locks[connection.id]:
            self._collect(connection)

    def _collect(self, connection: Connection) -> None:
        before, begun, zone = self.entry(connection.id), time.time(), self._connections.zone()
        try:
            provider = self._connections.provider(connection.provider)
            data: Any = provider.call("collect", self._connections.context(connection))
            if not isinstance(data, _shapes(provider.manifest)):
                raise ProviderError("ce service ne rend pas les données attendues : son code est à corriger")
            fresh = {"data": to_wire(cast(Any, data)), "collected": datetime.now(zone).isoformat()}
            entry = {**recorded(before, begun, zone, DONE), **fresh}
        except ProviderError as error:
            entry = recorded(before, begun, zone, FAILED, str(error))
        if all(item.id != connection.id for item in self._connections.all()):  # it was unplugged meanwhile
            return
        if not self._is_copied(connection):
            self._memory[connection.id] = entry.pop("data", None)
        self._store.write(f"cache/{connection.id}.json", entry)

    def _collected(self) -> list[Connection]:
        """The connections that have data to collect: neither an AI, nor a service still to authorise or turned off."""
        muted = self._connections.config()["muted"]
        return [
            item
            for item in self._connections.all()
            if item.id not in muted
            and BY_ID[self._connections.manifest(item).capability].shape
            and self._connections.authorised(item)
        ]

    def _is_brought(self, connection: Connection) -> bool:
        """Whether its data comes by itself; without its cache, what was sent before is read again."""
        return self._connections.feed(connection) != READ and "data" in self.entry(connection.id)

    def _read(self) -> list[Connection]:
        """Those to go and read: a phone sends its measures when it wants to."""
        return [item for item in self._collected() if not self._is_brought(item)]

    def due(self, now: datetime) -> list[Connection]:
        """The connections to collect again, each at its own rhythm."""
        return [item for item in self._read() if self._connections.schedule(item).due(*self._last_pass(item), now)]

    def _fresh_since(self, connection: Connection) -> str:
        """The moment of the data on screen; for what is sent, that of the last sending that brought some."""
        entry = self.entry(connection.id)
        if self._connections.feed(connection) != SENT:
            return str(entry.get("collected", ""))
        has_some = any((entry.get("data") or {}).values())
        return self._connections.received_at(connection.id) if has_some else ""

    def _last_pass(self, connection: Connection) -> tuple[float, int]:
        """When a connection was last read and its failures since; never, when its data left with the memory."""
        begun, failures = last_pass(self.entry(connection.id))
        is_lost = not self._is_copied(connection) and connection.id not in self._memory
        return 0.0 if is_lost else begun, failures

    def public(self, connection: Connection) -> dict[str, Any]:
        """The passes of a connection, as the page shows them."""
        entry, schedule = self.entry(connection.id), self._connections.schedule(connection)
        coming = schedule.next(*last_pass(entry), datetime.now(self._connections.zone()))
        return {
            "schedule": schedule.to_dict(),
            "advised": self._connections.advised(connection).minutes,
            "error": entry.get("error", ""),
            "collected": self._fresh_since(connection),
            "runs": entry.get("runs", []),
            "next": coming.isoformat() if coming and not self._is_brought(connection) else "",
            "running": self._locks[connection.id].locked(),
        }

    def _read_by(self, reads: Iterable[str]) -> list[Connection]:
        """The connections a routine reads: named themselves, or by their capability; never one that refuses an AI."""
        wanted = set(reads)
        return [
            item
            for item in self._collected()
            if wanted & {item.id, self._connections.manifest(item).capability} and not self._forbids(item, "ai")
        ]

    def refresh_read(self, reads: Iterable[str]) -> None:
        """Read again what a routine is about to use, unless it has just been."""
        limit = time.time() - FRESH_SECONDS
        asked = [item for item in self._read_by(reads) if not self._is_brought(item)]
        old = [item for item in asked if last_pass(self.entry(item.id))[0] < limit]
        list(self._pool.map(self.refresh, old))

    def outdate(self, connection: Connection) -> None:
        """What was read is no longer true: something was just changed there."""
        self._outdated.add(connection.id)

    def current(self, capability: str, seconds: float) -> dict[str, Any]:
        """The merged data of a capability whose state changes by itself: read again when it is older than this."""
        limit = time.time() - seconds
        plugged = [item for item in self._read() if self._connections.manifest(item).capability == capability]
        old = [item for item in plugged if last_pass(self.entry(item.id))[0] < limit or item.id in self._outdated]
        self._outdated.difference_update(item.id for item in old)  # before: a change made meanwhile is still to be read
        list(self._pool.map(self.refresh_brought, old))
        return self._merged(plugged).get(capability, {})

    def refresh_all(self) -> None:
        """Collect everything now and wait for the end."""
        list(self._pool.map(self.refresh, self._read()))

    def refresh_due(self) -> None:
        """Collect what is due and wait for the end."""
        for ident in set(self._memory) - {item.id for item in self._connections.all()}:
            self._memory.pop(ident, None)
        list(self._pool.map(self.refresh, self.due(datetime.now(self._connections.zone()))))

    def data(self, reads: Iterable[str] | None = None) -> dict[str, dict[str, Any]]:
        """The merged data of each capability that has some; only that of `reads` when it is given."""
        return self._merged(self._collected() if reads is None else self._read_by(reads))

    def copied(self, capabilities: Iterable[str]) -> dict[str, dict[str, Any]]:
        """The merged data of these capabilities that may be written on the disk and read by an AI: whoever takes this
        copy no longer knows which service each line comes from, nor what its terms say."""
        wanted = set(capabilities)
        return self._merged(
            item
            for item in self._collected()
            if self._connections.manifest(item).capability in wanted
            and self._is_copied(item)
            and not self._forbids(item, "ai")
        )

    def _merged(self, connections: Iterable[Connection]) -> dict[str, dict[str, Any]]:
        parts: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        for connection in connections:
            data = self.entry(connection.id).get("data")
            if data:
                parts[self._connections.manifest(connection).capability].append(data)
        return {capability: merge(capability, found) for capability, found in parts.items()}
