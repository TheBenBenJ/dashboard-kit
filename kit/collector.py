"""Collects the data of each connection in the background and keeps the last good answer.

A service that fails keeps its former data on screen; only its line in the settings says what is wrong.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

from kit.capabilities import BY_ID
from kit.connections import Connection, Connections
from kit.contract import ProviderError
from kit.merge import merge
from kit.shapes import to_wire
from kit.store import Store

LOOP_SECONDS = 20
RETRY_MINUTES = 10  # after a failure, when the usual wait is longer
SECONDS_PER_MINUTE = 60
WORKERS = 4
UNEXPECTED = "réponse inattendue du service"
LOG = logging.getLogger(__name__)


class Collector:
    """Runs the providers of the saved connections."""

    def __init__(self, store: Store, connections: Connections) -> None:
        self._store = store
        self._connections = connections
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._pool = ThreadPoolExecutor(WORKERS, thread_name_prefix="collect")

    def entry(self, ident: str) -> dict[str, Any]:
        """The last data of a connection and the state of its last collection."""
        return self._store.read_cache(f"{ident}.json", {})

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

    def _collect(self, connection: Connection) -> None:
        before = self.entry(connection.id)
        entry = {**before, "tried": time.time(), "error": ""}
        try:
            module = self._connections.provider(connection.provider).module
            data = module.collect(self._connections.context(connection))
            entry |= {"data": to_wire(data), "collected": datetime.now(self._connections.zone()).isoformat()}
        except ProviderError as error:
            entry["error"] = str(error)
        except Exception:  # noqa: BLE001 - a provider is a plugin: whatever it raises must not stop the others
            LOG.exception("provider %s failed", connection.provider)
            entry["error"] = UNEXPECTED
        if any(item.id == connection.id for item in self._connections.all()):  # it may have been unplugged meanwhile
            self._store.write(f"cache/{connection.id}.json", entry)

    def _collected(self) -> list[Connection]:
        """The connections that have data to collect: neither an AI, nor a service still to authorise."""
        return [
            item
            for item in self._connections.all()
            if BY_ID[self._connections.manifest(item).capability].shape and self._connections.authorised(item)
        ]

    def due(self, now: float) -> list[Connection]:
        """The connections to collect again."""
        found = []
        for connection in self._collected():
            entry = self.entry(connection.id)
            wait = self._connections.manifest(connection).refresh_minutes
            if entry.get("error"):
                wait = min(wait, RETRY_MINUTES)
            if now - float(entry.get("tried") or 0) >= wait * SECONDS_PER_MINUTE:
                found.append(connection)
        return found

    def refresh_all(self) -> None:
        """Collect everything now and wait for the end."""
        list(self._pool.map(self.refresh, self._collected()))

    def refresh_due(self) -> None:
        """Collect what is due and wait for the end."""
        list(self._pool.map(self.refresh, self.due(time.time())))

    def data(self) -> dict[str, dict[str, Any]]:
        """The merged data of each capability that has some."""
        parts: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        for connection in self._collected():
            data = self.entry(connection.id).get("data")
            if data:
                parts[self._connections.manifest(connection).capability].append(data)
        return {capability: merge(capability, found) for capability, found in parts.items()}
