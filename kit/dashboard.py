"""The dashboard itself: what the page asks, answered from the connections, the collected data and the AI."""

from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from kit.capabilities import BY_ID, CAPABILITIES
from kit.collector import LOOP_SECONDS, UNEXPECTED, Collector
from kit.connections import NAME_CHARS, Connection, Connections, Draft
from kit.contract import ProviderError
from kit.oauth import Authorisations
from kit.registry import discover
from kit.store import Store
from kit.summary import MAX_CHARS, question

SUMMARY_FILE = "summary.json"
CLOCK = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
LOG = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Install:
    """How this dashboard runs: `kind` is native or docker; `port` is the one the person's browser uses."""

    kind: str
    port: int

    @property
    def local_host(self) -> str:
        """The name under which the programs of the machine itself are reached."""
        return "host.docker.internal" if self.kind == "docker" else "localhost"


class Dashboard:
    """The actions of the page. Every method may raise ProviderError, whose text is shown."""

    def __init__(self, store: Store, install: Install) -> None:
        self._store = store
        self._install = install
        self.connections = Connections(store, discover(store.folder / "plugins"), install.local_host)
        self.collector = Collector(store, self.connections)
        self._authorisations = Authorisations()
        self._summary_lock = threading.Lock()
        self._summary_tried = ""  # when the daily summary was last attempted, so a failure is not repeated all day

    def state(self) -> dict[str, Any]:
        """Everything the page draws. No secret leaves: only the names of those that are set."""
        config = self.connections.config()
        kept = ("name", "timezone", "ready", "tabs", "ai_shares", "summary_at")
        return {
            "install": self._install.kind,
            "localHost": self._install.local_host,
            "preferences": {key: config[key] for key in kept},
            "capabilities": [capability.to_dict() for capability in CAPABILITIES],
            "providers": [provider.manifest.to_dict() for provider in self.connections.providers.values()],
            "connections": [self._public(connection) for connection in self.connections.all()],
            "data": self.collector.data(),
            "summary": self._store.read_cache(SUMMARY_FILE, {}),
        }

    def _public(self, connection: Connection) -> dict[str, Any]:
        manifest = self.connections.manifest(connection)
        hidden = self.connections.secrets(connection.id)
        entry = self.collector.entry(connection.id)
        return {
            **connection.to_dict(),
            "capability": manifest.capability,
            "secretsSet": sorted(key for key in manifest.secret_keys() if hidden.get(key)),
            "authorised": self.connections.authorised(connection),
            "error": entry.get("error", ""),
            "collected": entry.get("collected", ""),
        }

    def test(self, draft: Draft) -> str:
        """Try a draft without saving it; returns what the service answered."""
        provider = self.connections.provider(draft.provider)
        return str(self._call(provider.module.test, self.connections.draft_context(draft)))

    def _call(self, function: Any, *arguments: Any) -> Any:
        """Call a provider; what it did not foresee becomes a readable failure, with its trace in the journal."""
        try:
            return function(*arguments)
        except ProviderError:
            raise
        except Exception as error:
            LOG.exception("provider failed")
            raise ProviderError(UNEXPECTED) from error

    def save(self, draft: Draft) -> str:
        """Save a connection and collect it at once; returns its id."""
        connection = self.connections.save(draft)
        self._refresh_if_possible(connection)
        return connection.id

    def _refresh_if_possible(self, connection: Connection) -> None:
        manifest = self.connections.manifest(connection)
        if BY_ID[manifest.capability].shape and self.connections.authorised(connection):
            self.collector.refresh(connection)

    def authorise(self, ident: str) -> str:
        """The address of the provider's site where the access is granted."""
        connection = self.connections.get(ident)
        oauth = self.connections.manifest(connection).oauth
        if oauth is None:
            raise ProviderError("ce service ne demande pas d'autorisation")
        redirect = f"http://127.0.0.1:{self._install.port}/oauth/callback"
        return self._authorisations.start(ident, oauth, self.connections.client(connection), redirect)

    def finish_authorisation(self, address: str) -> str:
        """Take the address the provider's site came back to; returns the connection's id."""
        connection = self.connections.grant(*self._authorisations.answer(address))
        self._refresh_if_possible(connection)
        return connection.id

    def save_preferences(self, payload: dict[str, Any]) -> None:
        """Save the choices of the settings screen; an unknown or damaged one is left out."""
        changes: dict[str, Any] = {}
        for key, allowed in (
            ("tabs", {item.id for item in CAPABILITIES if item.tab}),
            ("ai_shares", {item.id for item in CAPABILITIES if item.shape}),
        ):
            if isinstance(payload.get(key), list):
                changes[key] = [item for item in dict.fromkeys(payload[key]) if item in allowed]
        for key in ("name", "timezone"):
            if isinstance(payload.get(key), str):
                changes[key] = payload[key].strip()[:NAME_CHARS]
        if payload.get("summary_at") == "" or CLOCK.match(str(payload.get("summary_at") or "")):
            changes["summary_at"] = payload["summary_at"]
        if isinstance(payload.get("ready"), bool):
            changes["ready"] = payload["ready"]
        self.connections.change_config(**changes)

    def write_summary(self) -> None:
        """Ask the chosen AI for the summary of the day and keep it."""
        chosen = self.connections.of_capability("ai")
        if not chosen:
            raise ProviderError("branche d'abord une IA dans les réglages")
        now = datetime.now(self.connections.zone())
        asked = question(self.collector.data(), self.connections.config()["ai_shares"], now)
        if asked is None:
            raise ProviderError("il n'y a encore rien à résumer")
        with self._summary_lock:
            module = self.connections.provider(chosen[0].provider).module
            text = str(self._call(module.ask, self.connections.context(chosen[0]), asked))
            self._store.write(f"cache/{SUMMARY_FILE}", {"text": text[:MAX_CHARS], "written": now.isoformat()})

    def _summary_due(self) -> bool:
        """Whether the daily summary is wanted and not written (nor tried) since its hour."""
        hour = self.connections.config()["summary_at"]
        now = datetime.now(self.connections.zone())
        if not hour or not self.connections.of_capability("ai") or f"{now:%H:%M}" < hour:
            return False
        written = self._store.read_cache(SUMMARY_FILE, {}).get("written", "")
        return max(written, self._summary_tried) < f"{now:%Y-%m-%d}T{hour}"

    def run_background(self, stop: threading.Event) -> None:
        """Collect what is due and write the daily summary, until `stop` is set."""
        while not stop.is_set():
            try:
                self.collector.refresh_due()
                if self._summary_due():
                    self._summary_tried = datetime.now(self.connections.zone()).isoformat()
                    self.write_summary()
            except ProviderError as error:
                LOG.warning("daily summary: %s", error)
            except Exception:  # noqa: BLE001 - the loop must outlive an unforeseen failure (full disk…)
                LOG.exception("background pass failed")
            stop.wait(LOOP_SECONDS)
