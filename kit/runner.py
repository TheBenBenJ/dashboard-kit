"""Runs the routines of the person: reads the services, asks the AI, keeps the answer and sends it where they want."""

from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
from typing import Any

from kit.collector import Collector
from kit.connections import Connection, Connections
from kit.contract import ProviderError
from kit.journal import DONE, FAILED, NOTHING, last_pass, recorded
from kit.question import Material, is_nothing
from kit.routines import Routine, Routines
from kit.schedule import NEW
from kit.shapes import Message
from kit.store import Store

MAX_CHARS = 4000
SEEN_KEPT = 500
LOG = logging.getLogger(__name__)


class Runner:
    """Makes the passes. In the background, one at a time for each AI: a local model answers one question at once."""

    def __init__(self, store: Store, connections: Connections, collector: Collector, routines: Routines) -> None:
        self._store = store
        self._connections = connections
        self._collector = collector
        self._routines = routines
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)
        self._queued: set[str] = set()
        self._queues: defaultdict[str, ThreadPoolExecutor] = defaultdict(partial(ThreadPoolExecutor, 1, "routine"))

    def entry(self, ident: str) -> dict[str, Any]:
        """The last answer of a routine and its last passes."""
        return self._store.read_cache(f"{ident}.json", {})

    def answers(self) -> list[dict[str, str]]:
        """The last answers the person keeps on the home page, in the order they chose."""
        config = self._connections.config()
        ranks = {ident: rank for rank, ident in enumerate(config["home_order"])}
        kept = [item for item in self._routines.all() if item.id not in config["home_hidden"]]
        kept.sort(key=lambda item: ranks.get(item.id, len(ranks)))
        return [{"name": item.name, "text": self.entry(item.id).get("text", "")} for item in kept]

    def public(self, routine: Routine) -> dict[str, Any]:
        """The routine as the page shows it."""
        entry = self.entry(routine.id)
        last, failures = self._last(routine, entry)
        coming = routine.schedule.next(last, failures, datetime.now(self._connections.zone()))
        kept = {key: entry.get(key, "") for key in ("text", "written", "error")}
        return {
            **routine.to_dict(),
            **kept,
            "runs": entry.get("runs", []),
            "next": coming.isoformat() if coming else "",
            "running": self._locks[routine.id].locked(),
        }

    def _ai(self, routine: Routine) -> Connection:
        """The AI of a routine. One that was unplugged is never replaced by another: it may read private data."""
        plugged = self._connections.of_capability("ai")
        if not plugged:
            raise ProviderError("branche d'abord une IA dans les réglages")
        if not routine.ai:
            return plugged[0]
        found = next((item for item in plugged if item.id == routine.ai), None)
        if found is None:
            raise ProviderError("l'IA choisie pour cette routine n'est plus branchée : choisis-en une autre")
        return found

    def _material(self, routine: Routine) -> Material:
        now = datetime.now(self._connections.zone())
        return Material.of(self._collector.data(routine.reads), now, routine.agenda_days)

    def _ask(self, routine: Routine, material: Material) -> str:
        if not material.parts:
            raise ProviderError("il n'y a encore rien à lire")
        ai = self._ai(routine)
        now = datetime.now(self._connections.zone())
        asked = material.question(routine.instruction, now, quiet=routine.quiet)
        answer = self._connections.provider(ai.provider).call("ask", self._connections.context(ai), asked)
        return str(answer).strip()[:MAX_CHARS]

    def attempt(self, routine: Routine) -> str:
        """The answer to a draft, without keeping nor sending anything."""
        if routine.fresh:
            self._collector.refresh_read(routine.reads)
        answer = self._ask(routine, self._material(routine))
        return "Rien à signaler : cette routine resterait silencieuse." if self._silent(routine, answer) else answer

    @staticmethod
    def _silent(routine: Routine, answer: str) -> bool:
        return routine.quiet and is_nothing(answer)

    def run(self, routine: Routine, *, only_new: bool = False) -> None:
        """One pass. A failure is kept with the routine, then raised for whoever asked."""
        with self._locks[routine.id]:
            entry, begun = self.entry(routine.id), time.time()
            zone = self._connections.zone()
            try:
                changes, state, detail = self._pass(routine, entry, only_new)
            except ProviderError as error:
                self._keep(routine, recorded(entry, begun, zone, FAILED, str(error)))
                raise
            self._keep(routine, {**recorded(entry, begun, zone, state, detail), **changes})

    def _pass(self, routine: Routine, entry: dict[str, Any], only_new: bool) -> tuple[dict[str, Any], str, str]:
        """What the pass changes in the entry, its state and its detail."""
        if routine.fresh:
            self._collector.refresh_read(routine.reads)
        material = self._material(routine)
        keys = material.keys()
        seen = set(entry.get("seen", []))
        answer = self._ask(routine, material.without(seen) if only_new else material)
        changes: dict[str, Any] = {"seen": list(dict.fromkeys([*keys, *entry.get("seen", [])]))[:SEEN_KEPT]}
        if self._silent(routine, answer):
            return {**changes, "text": ""}, NOTHING, ""
        changes |= {"text": answer, "written": datetime.now(self._connections.zone()).isoformat()}
        problem = self._send(routine, answer)
        return {**changes, "error": problem}, DONE, problem

    def _send(self, routine: Routine, text: str) -> str:
        """Send the answer where the routine says; returns what went wrong, since the answer itself is good."""
        problems = []
        plugged = {item.id: item for item in self._connections.of_capability("notify")}
        for ident in routine.notify:
            try:
                if ident not in plugged:
                    raise ProviderError("elle n'est plus branchée")
                context = self._connections.context(plugged[ident])
                provider = self._connections.provider(plugged[ident].provider)
                provider.call("send", context, Message(routine.name, text))
            except ProviderError as error:
                problems.append(f"notification non envoyée : {error}")
        return ", ".join(problems)

    def _keep(self, routine: Routine, entry: dict[str, Any]) -> None:
        if self._routines.find(routine.id):  # it may have been deleted meanwhile
            self._store.write(f"cache/{routine.id}.json", entry)

    def forget(self, ident: str) -> None:
        """Erase the answers of a routine that was deleted."""
        self._store.delete(f"cache/{ident}.json")

    @staticmethod
    def _last(routine: Routine, entry: dict[str, Any]) -> tuple[float, int]:
        last, failures = last_pass(entry)
        return max(last, routine.since), failures

    def is_due(self, routine: Routine, now: datetime) -> bool:
        """Whether a routine has to pass by itself."""
        if self._locks[routine.id].locked() or not self._connections.of_capability("ai"):
            return False
        entry = self.entry(routine.id)
        if not routine.schedule.due(*self._last(routine, entry), now):
            return False
        return routine.schedule.mode != NEW or self._has_news(routine, entry)

    def _has_news(self, routine: Routine, entry: dict[str, Any]) -> bool:
        """Whether something came since the last pass; what is there at the start is not new."""
        keys = self._material(routine).keys()
        if "seen" not in entry:
            if keys:
                self._store.write(f"cache/{routine.id}.json", {**entry, "seen": keys})
            return False
        return not set(keys) <= set(entry["seen"])

    def run_due(self) -> None:
        """Queue the routines that have to pass, without waiting for them: the services are read meanwhile."""
        now = datetime.now(self._connections.zone())
        plugged = self._connections.of_capability("ai")
        for routine in self._routines.all():
            if routine.id not in self._queued and self.is_due(routine, now):
                self._queued.add(routine.id)
                self._queues[routine.ai or plugged[0].id].submit(self._run_queued, routine)

    def _run_queued(self, routine: Routine) -> None:
        try:
            self.run(routine, only_new=routine.schedule.mode == NEW)
        except ProviderError as error:
            LOG.warning("routine %s: %s", routine.id, error)
        except Exception:  # noqa: BLE001 - nobody waits for this pass: its failure must be written somewhere
            LOG.exception("routine %s failed", routine.id)
        finally:
            self._queued.discard(routine.id)
