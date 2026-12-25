"""Runs the routines of the person: reads the services, asks the AI, keeps the answer and sends it where they want."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from kit.collector import Collector
from kit.connections import Connection, Connections
from kit.contract import ProviderError
from kit.journal import DONE, NOTHING
from kit.passes import Outcome, Passes
from kit.question import Material, is_nothing
from kit.routines import Routine, Routines
from kit.shapes import Message
from kit.store import Store

MAX_CHARS = 4000
SEEN_KEPT = 500


class Runner(Passes[Routine]):
    """Makes the passes. In the background, one at a time for each AI: a local model answers one question at once."""

    def __init__(self, store: Store, connections: Connections, collector: Collector, routines: Routines) -> None:
        super().__init__(store, connections)
        self._collector = collector
        self._routines = routines

    def items(self) -> list[Routine]:
        """The routines the person wrote."""
        return self._routines.all()

    def _is_ready(self, item: Routine) -> bool:
        return bool(self._connections.of_capability("ai"))

    def _queue_of(self, item: Routine) -> str:
        return item.ai or self._connections.of_capability("ai")[0].id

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
        kept = {key: entry.get(key, "") for key in ("text", "written")}
        return {**routine.to_dict(), **kept, **self.times(routine)}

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

    def _pass(self, item: Routine, entry: dict[str, Any], only_new: bool) -> Outcome:
        """Ask the AI, keep its answer, send it."""
        if item.fresh:
            self._collector.refresh_read(item.reads)
        material = self._material(item)
        keys = material.keys()
        seen = set(entry.get("seen", []))
        answer = self._ask(item, material.without(seen) if only_new else material)
        kept: dict[str, Any] = {"seen": list(dict.fromkeys([*keys, *entry.get("seen", [])]))[:SEEN_KEPT]}
        if self._silent(item, answer):
            return Outcome(NOTHING, kept={**kept, "text": ""})
        problem = self._send(item.notify, Message(item.name, answer))
        kept |= {"text": answer, "written": datetime.now(self._connections.zone()).isoformat(), "error": problem}
        return Outcome(DONE, problem, kept)

    def _has_news(self, item: Routine, entry: dict[str, Any]) -> bool:
        """Whether something came since the last pass; what is there at the start is not new."""
        keys = self._material(item).keys()
        if "seen" not in entry:
            if keys:
                self._store.write(f"cache/{item.id}.json", {**entry, "seen": keys})
            return False
        return not set(keys) <= set(entry["seen"])
