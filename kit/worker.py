"""Makes the passes of the installed chores: what each would do, then these things one by one, and what was done."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from functools import partial
from typing import Any

from kit.abilities import BY_ID as ABILITIES
from kit.capabilities import BY_ID as CAPABILITIES
from kit.chores import Change, Job, Service
from kit.connections import Connection, Connections
from kit.contract import ProviderError
from kit.installed import Installed, InstalledChores
from kit.journal import DONE, FAILED, NOTHING
from kit.needs import Needs
from kit.passes import Outcome, Passes
from kit.shapes import Message
from kit.store import Store

CHANGES_KEPT = 50
LINES_TOLD = 12  # in a notification
QUEUE = "chores"  # one at a time: two chores may fill the same place


def told(changes: list[Change]) -> str:
    """What was done, one line each."""
    lines = [f"{change.target} : {change.label}" for change in changes[:LINES_TOLD]]
    left = len(changes) - LINES_TOLD
    return "\n".join([*lines, f"et {left} de plus"] if left > 0 else lines)


class Worker(Passes[Installed]):
    """The passes of the chores."""

    def __init__(self, store: Store, connections: Connections, installed: InstalledChores, needs: Needs) -> None:
        super().__init__(store, connections)
        self._installed = installed
        self._needs = needs

    def items(self) -> list[Installed]:
        """The chores the person installed."""
        return self._installed.all()

    def _is_ready(self, item: Installed) -> bool:
        return True  # what is missing is worth a line in its journal

    def _queue_of(self, item: Installed) -> str:
        return QUEUE

    def public(self, item: Installed) -> dict[str, Any]:
        """An installed chore as the page shows it."""
        return {**item.to_dict(), **self.times(item), "changes": self.entry(item.id).get("changes", [])}

    def _services(self, item: Installed) -> dict[str, Connection]:
        return self._needs.resolved(self._installed.chore(item).manifest, item.links)

    def _job(self, item: Installed, plugged: dict[str, Connection], memory: dict[str, Any], *, may_write: bool) -> Job:
        zone = self._connections.zone()
        needs = {need.key: need for need in self._installed.chore(item).manifest.needs}
        since = self.entry(item.id).get("succeeded") if item.id else None
        return Job(
            settings=item.settings,
            now=datetime.now(zone),
            timezone=zone,
            services={
                key: Service(connection.name, partial(self._ask, connection, needs[key].does, may_write))
                for key, connection in plugged.items()
            },
            succeeded=datetime.fromisoformat(since) if since else None,
            memory=memory,
        )

    def _memory(self, item: Installed) -> dict[str, Any]:
        """What a chore kept for itself: a copy, so that a pass that breaks leaves it as it was."""
        return deepcopy(self.entry(item.id).get("memory", {})) if item.id else {}

    def _ask(self, connection: Connection, does: tuple[str, ...], may_write: bool, name: str, *given: Any) -> Any:
        """Use one ability of a service: one that was declared, and never one that writes during a trial."""
        if name not in does or (ABILITIES[name].writes and not may_write):
            raise ProviderError(
                f"cette routine n'a pas le droit de {ABILITIES[name].label if name in ABILITIES else name}"
            )
        provider = self._connections.provider(connection.provider)
        return provider.call(name, self._connections.context(connection), *given)

    def attempt(self, item: Installed) -> list[dict[str, Any]]:
        """What a draft would do: nothing is changed at the services, nothing is kept."""
        job = self._job(item, self._services(item), self._memory(item), may_write=False)
        return [change.to_dict() for change in self._installed.chore(item).plan(job)]

    def _pass(self, item: Installed, entry: dict[str, Any], only_new: bool) -> Outcome:
        """Plan, then do. What was done before a failure is told, and the next pass takes up the rest."""
        chore, plugged, memory = self._installed.chore(item), self._services(item), self._memory(item)
        begun = datetime.now(self._connections.zone()).isoformat()
        planned = chore.plan(self._job(item, plugged, memory, may_write=False))
        job, done, failure = self._job(item, plugged, memory, may_write=True), [], ""
        for change in planned:
            try:
                chore.apply(job, change)
            except ProviderError as error:
                failure = f"{change.target} : {error}"
                break
            done.append(change)
        named = all(self._may_copy(connection) for connection in plugged.values())
        # Something half done, a playlist created and left empty: the next pass looks at everything again.
        kept: dict[str, Any] = {"succeeded": "" if failure else begun, "memory": memory if named else {}}
        if not done:
            return Outcome(FAILED if failure else NOTHING, failure, kept)
        kept["changes"] = [change.to_dict(named=named) for change in done[:CHANGES_KEPT]]
        problem = self._send(item.notify, Message(item.name, told(done)))
        if failure:
            return Outcome(FAILED, failure, kept)
        return Outcome(DONE, " · ".join([*told(done).split("\n"), *([problem] if problem else [])]), kept)

    def _may_copy(self, connection: Connection) -> bool:
        """Whether the names of what a service holds may be written in the journal."""
        manifest = self._connections.manifest(connection)
        return "disk" not in manifest.forbids and CAPABILITIES[manifest.capability].copied

    def start_again(self, ident: str) -> None:
        """Have the next pass look at everything: its work is no longer the same."""
        entry = {key: value for key, value in self.entry(ident).items() if key != "succeeded"}
        self._store.write(f"cache/{ident}.json", entry)
