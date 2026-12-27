"""The dashboard itself: what the page asks, answered from the connections, the collected data and the routines."""

from __future__ import annotations

import logging
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kit.brands import Way, lends, ordered, ways
from kit.capabilities import BY_ID, CAPABILITIES, TASKS_CARD, Capability, offered
from kit.chores import ChoreManifest, discover_chores
from kit.collector import LOOP_SECONDS, Collector
from kit.connections import NAME_CHARS, Connection, Connections, Draft, missing
from kit.contract import KIT_PAGE, PROGRAM_PAGE, ProviderError
from kit.detection import detect
from kit.engine_sources import engine_sources
from kit.files import Download
from kit.inbox import Inbox
from kit.installed import InstalledChores
from kit.needs import Needs
from kit.oauth import Authorisations
from kit.parts import Parts
from kit.registry import Provider, discover
from kit.routines import TEMPLATES, Routines
from kit.runner import Runner
from kit.schedule import Schedule
from kit.shelf import Shelf
from kit.store import Store
from kit.worker import Worker

DEFAULT_PORT = 8787
THIS_MACHINE = "localhost"
INSTALLER_SETTINGS = Path(__file__).resolve().parent.parent / ".env"
LOG = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Install:
    """How this dashboard runs: `kind` is native or docker; `port` and `host` are those the person's browser uses."""

    kind: str
    port: int
    host: str = THIS_MACHINE

    @classmethod
    def from_environment(cls) -> Install:
        """The settings of the process, else those the installer kept: another command finds the same address."""
        port = os.environ.get("KIT_PUBLIC_PORT") or os.environ.get("KIT_PORT") or _installed("KIT_PORT", r"\d+")
        host = os.environ.get("KIT_PUBLIC_HOST") or _installed("KIT_PUBLIC_HOST", r"[\w.-]+")
        kind = "docker" if os.environ.get("KIT_INSTALL") == "docker" else "native"
        return cls(kind, int(port or DEFAULT_PORT), host or THIS_MACHINE)

    @property
    def address(self) -> str:
        """The page, for the person's browser: it may run on another device than the dashboard."""
        return f"http://{self.host}:{self.port}/"

    @property
    def own_address(self) -> str:
        """The page, for a program of this machine."""
        return f"http://{THIS_MACHINE}:{self.port}/"

    @property
    def local_host(self) -> str:
        """The name under which the programs of the machine itself are reached."""
        return "host.docker.internal" if self.kind == "docker" else THIS_MACHINE

    @property
    def callback(self) -> str:
        """Where an OAuth provider comes back: the person declares it in the application they create."""
        return f"http://127.0.0.1:{self.port}/oauth/callback"


def _installed(name: str, shape: str) -> str:
    """A setting the installer kept, empty when there is none of this shape."""
    try:
        found = re.findall(rf"^{name}=({shape})$", INSTALLER_SETTINGS.read_text(encoding="utf-8"), re.MULTILINE)
    except OSError:
        return ""
    return found[-1] if found else ""


class Dashboard:
    """The actions of the page. Every method may raise ProviderError, whose text is shown."""

    def __init__(self, store: Store, install: Install) -> None:
        self.store = store
        self._install = install
        self.has_program = False  # whether the page is the one of `engine/`
        self.connections = Connections(store, discover(store.folder / "plugins"), install.local_host)
        self.collector = Collector(store, self.connections)
        self.routines = Routines(self.connections)
        self.runner = Runner(store, self.connections, self.collector, self.routines)
        self._chores = discover_chores(store.folder / "plugins")
        self._needs = Needs(self.connections)
        self.installed = InstalledChores(self.connections, self._chores, self._needs)
        self.worker = Worker(store, self.connections, self.installed, self._needs)
        self.parts = Parts(self.connections, self.collector, Shelf(store))
        self.inbox = Inbox(store)
        self._authorisations = Authorisations()

    def capabilities(self) -> list[Capability]:
        """What can be plugged in here."""
        plugged = [self.connections.manifest(item).capability for item in self.connections.all()]
        served = {provider.manifest.capability for provider in self.providers()}
        return [item for item in offered(has_program=self.has_program, plugged=plugged) if item.id in served]

    def providers(self) -> list[Provider]:
        """The services whose data the page shows, and those already plugged in."""
        page = PROGRAM_PAGE if self.has_program else KIT_PAGE
        used = {item.provider for item in self.connections.all()}
        return [
            provider
            for ident, provider in self.connections.providers.items()
            if ident in used or provider.manifest.shown_by in ("", page)
        ]

    def state(self) -> dict[str, Any]:
        """Everything the page draws. No secret leaves: only the names of those that are set."""
        config, capabilities = self.connections.config(), self.capabilities()
        ids = {item.id for item in capabilities}
        kept = ("name", "timezone", "ready", "tabs", "paused", "logos", "home_order", "home_hidden", "writer")
        return {
            "install": self._install.kind,
            "localHost": self._install.local_host,
            "callback": self._install.callback,
            "address": self._install.address,
            "inbox": self.inbox.path,
            "program": self.has_program,
            "preferences": {key: config[key] for key in kept},
            "capabilities": [capability.to_dict() for capability in capabilities],
            "providers": [
                {
                    **provider.manifest.to_dict(),
                    "detects": provider.detects,
                    "feed": provider.feed,
                }
                for provider in self.providers()
                if provider.manifest.capability in ids
            ],
            "brands": self._brands(ids),
            "engineSources": (
                engine_sources(self.store.folder / "engine") if self.has_program else {"brands": {}, "parts": {}}
            ),
            "connections": [self._public(connection) for connection in self.connections.all()],
            "prepared": self.prepared(),
            "data": self.collector.data(),
            "routines": [self.runner.public(routine) for routine in self.routines.all()],
            "templates": [template.to_dict() for template in TEMPLATES],
            "installed": [self.worker.public(item) for item in self.installed.all()],
            "chores": [
                {**chore.manifest.to_dict(), "needs": self._needs.public(chore.manifest)}
                for chore in self._chores.values()
                if ids.issuperset(need.capability for need in chore.manifest.needs)
            ],
        }

    def _public(self, connection: Connection) -> dict[str, Any]:
        manifest = self.connections.manifest(connection)
        hidden = self.connections.secrets(connection.id)
        return {
            **connection.to_dict(),
            **self.collector.public(connection),
            **self.parts.public(connection),
            "capability": manifest.capability,
            "brand": self.connections.brand(connection).id,
            "sees": sorted(self.connections.providers[connection.provider].sees(connection.settings)),
            "secretsSet": sorted(key for key in manifest.secret_keys() if hidden.get(key)),
            "authorised": self.connections.authorised(connection),
            "muted": connection.id in self.connections.config()["muted"],
        }

    def _brands(self, capabilities: set[str]) -> list[dict[str, Any]]:
        """The squares of the settings. `like` is the service whose access also opens this one, when there is one.

        A part filled by the person belongs to no brand.
        """
        manifests = [item.manifest for item in self.providers() if not item.manifest.records]
        offered = [way for manifest in manifests if manifest.capability in capabilities for way in ways(manifest)]
        return [
            {
                "id": brand.id,
                "name": brand.name,
                "domain": brand.domain,
                "ways": [{**way.to_dict(), "like": self._lender(way)} for way in group],
            }
            for brand, group in ordered(offered)
        ]

    def _lender(self, way: Way) -> str:
        same = (item for item in self.connections.all() if self.connections.brand(item) == way.brand)
        return next((item.id for item in same if lends(way.brand, item.provider, way.provider)), "")

    def test(self, draft: Draft) -> str:
        """Try a draft without saving it; returns what the service answered."""
        return str(self.connections.provider(draft.provider).call("test", self.connections.draft_context(draft)))

    def found(self, capability: str) -> list[dict[str, Any]]:
        """What the machine already has for a capability and is not plugged in yet."""
        return [offer.to_dict() for offer in detect(self.connections, capability)]

    def prepared(self) -> list[dict[str, Any]]:
        """The services the person has to complete, with what they still have to give."""
        found = []
        for item in self.connections.prepared():
            manifest = self.connections.provider(item.provider).manifest
            values = self.connections.values(Draft(item.provider, settings=item.settings))
            facts = {"capability": manifest.capability, "missing": missing(manifest, values)}
            found.append({**item.to_dict(), **facts})
        return found

    def save(self, draft: Draft, prepared: str = "", rhythm: Any = None) -> str:
        """Save a connection, which may complete one that was `prepared`, and collect it at once; returns its id.

        `rhythm` is the schedule chosen in the same form, None when it was left alone.
        """
        schedule = Schedule.from_payload(rhythm) if rhythm else None  # refused before anything is saved
        connection = self.connections.save(draft)
        if schedule:
            self.connections.plan([connection.id], schedule)
        if prepared:
            self.connections.forget_prepared(prepared)
        self._refresh_if_possible(connection)
        return connection.id

    def _refresh_if_possible(self, connection: Connection) -> None:
        manifest = self.connections.manifest(connection)
        if BY_ID[manifest.capability].shape and self.connections.authorised(connection):
            self.collector.refresh(connection)

    def mute(self, ident: str, *, muted: bool) -> None:
        """Leave what a connected service gives out of the screens and of the routines, or show it again."""
        self.connections.get(ident)
        others = [item for item in self.connections.config()["muted"] if item != ident]
        self.connections.change_config(muted=[*others, ident] if muted else others)

    def authorise(self, ident: str, chore: str = "") -> str:
        """The address of the provider's site where the access is granted, for the screens and for the chores.

        `chore` is the one being installed; those already there are counted, or renewing an access would stop them.
        """
        connection = self.connections.get(ident)
        oauth = self.connections.manifest(connection).oauth
        if oauth is None:
            raise ProviderError("ce service ne demande pas d'autorisation")
        users: list[tuple[ChoreManifest, dict[str, str]]] = [
            (self.installed.chore(item).manifest, item.links) for item in self.installed.all()
        ]
        if chore in self._chores:
            manifest = self._chores[chore].manifest
            users.append((manifest, {need.key: ident for need in manifest.needs}))
        scope = self.connections.scope(connection, self._needs.asked_of(connection, users))
        client = self.connections.client(connection)
        return self._authorisations.start(ident, oauth, client, self._install.callback, scope)

    def finish_authorisation(self, address: str) -> str:
        """Take the address the provider's site came back to; returns the connection's id."""
        connection = self.connections.grant(*self._authorisations.answer(address))
        self._refresh_if_possible(connection)
        return connection.id

    def to_copy(self, text: str) -> str:
        """The text a guide gives to copy, with the addresses of this dashboard."""
        inbox = self._install.address + self.inbox.path
        return text.replace("{callback}", self._install.callback).replace("{inbox}", inbox)

    def edit(self, capability: str, change: dict[str, Any]) -> None:
        """Write what the person changed in a screen, and show it."""
        self.collector.refresh_brought(self.connections.edit(capability, change))

    def receive(self, provider: str, sent: dict[str, Any]) -> None:
        """Take what a phone sends by itself, and show it at once."""
        self.collector.refresh_brought(self.connections.receive(provider, sent))

    def download(self, ident: str, file: str) -> Download:
        """The content of a file that a connected service listed: nothing else can be asked."""
        connection = self.connections.get(ident)
        provider = self.connections.provider(connection.provider)
        listed = (self.collector.entry(ident).get("data") or {}).get("files", [])
        if not provider.sends_files or all(item["id"] != file for item in listed):
            raise ProviderError("ce fichier n'est plus dans la liste de ton Dashboard")
        found: Download = provider.call("download", self.connections.context(connection), file)
        return found

    def note(self, ident: str) -> dict[str, Any]:
        """A whole note, asked for by a touch: the list leaves out what one that holds a code says."""
        entry = self.collector.entry(self.connections.get(ident.partition(".")[0]).id)
        found = [note for note in (entry.get("data") or {}).get("notes", []) if note["id"] == ident]
        if not found:
            raise ProviderError("cette note n'existe plus")
        return dict(found[0])

    def drive(self, ident: str, *, is_on: bool) -> None:
        """Turn a device of the home on or off, or start a scene. Only what its service listed can be asked."""
        plugged, _, name = ident.partition(".")
        connection = self.connections.get(plugged)
        data = self.collector.entry(connection.id).get("data") or {}
        if all(item["id"] != ident for key in ("devices", "scenes") for item in data.get(key, [])):
            raise ProviderError("cet accessoire n'est plus dans ta maison")
        self.connections.provider(connection.provider).call("act", self.connections.context(connection), name, is_on)
        self.collector.outdate(connection)

    def save_preferences(self, payload: dict[str, Any]) -> None:
        """Save the choices of the settings screen; an unknown or damaged one is left out."""
        changes: dict[str, Any] = {}
        cards = {item.id for item in CAPABILITIES if item.shape} | {routine.id for routine in self.routines.all()}
        cards.add(TASKS_CARD)
        for key, allowed in (
            ("tabs", {item.id for item in CAPABILITIES if item.tab}),
            ("home_order", cards),
            ("home_hidden", cards),
        ):
            if isinstance(payload.get(key), list):
                changes[key] = [item for item in dict.fromkeys(payload[key]) if item in allowed]
        for key in ("name", "timezone"):
            if isinstance(payload.get(key), str):
                changes[key] = payload[key].strip()[:NAME_CHARS]
        for key in ("ready", "paused", "logos"):
            if isinstance(payload.get(key), bool):
                changes[key] = payload[key]
        writers = {"", *(connection.id for connection in self.connections.of_capability("ai"))}
        if payload.get("writer") in writers:
            changes["writer"] = payload["writer"]
        self.connections.change_config(**changes)

    def plan(self, idents: list[str], schedule: Any) -> None:
        """Choose when some connected services are read; without a schedule, as each provider suggests."""
        self.connections.plan(idents, Schedule.from_payload(schedule) if schedule else None)

    def run(self, ident: str) -> None:
        """Make one pass now, of a routine, a chore or a connected service, whatever its rhythm."""
        routine, chore = self.routines.find(ident), self.installed.find(ident)
        if routine:
            self.runner.run(routine)
            return
        if chore:
            self.worker.run(chore)
            return
        connection = self.connections.get(ident)
        self.collector.refresh(connection)
        error = self.collector.entry(ident).get("error")
        if error:
            raise ProviderError(error)

    def try_routine(self, payload: dict[str, Any]) -> str:
        """The answer the AI gives to a draft: nothing is saved nor sent."""
        return self.runner.attempt(self.routines.draft(payload))

    def save_routine(self, payload: dict[str, Any]) -> str:
        """Save a routine and whether it has its card on the home page; returns its id."""
        saved = self.routines.save(self.routines.draft(payload))
        hidden = [item for item in self.connections.config()["home_hidden"] if item != saved.id]
        self.connections.change_config(home_hidden=hidden if payload.get("home", True) else [*hidden, saved.id])
        return saved.id

    def delete_routine(self, ident: str) -> None:
        """Forget a routine, its answers and its place on the home page."""
        self.routines.delete(ident)
        config = self.connections.config()
        places = {key: [item for item in config[key] if item != ident] for key in ("home_order", "home_hidden")}
        self.connections.change_config(**places)
        self.runner.forget(ident)

    def try_chore(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        """What a chore would do with these settings: nothing is changed, saved nor sent."""
        return self.worker.attempt(self.installed.draft(payload))

    def save_chore(self, payload: dict[str, Any]) -> str:
        """Install a chore, or change one; returns its id."""
        draft = self.installed.draft(payload)
        before = self.installed.find(draft.id)
        saved = self.installed.save(draft)
        if before and not saved.does_the_same_as(before):
            self.worker.start_again(saved.id)
        return saved.id

    def delete_chore(self, ident: str) -> None:
        """Uninstall a chore: its journal goes, what it did stays."""
        self.installed.delete(ident)
        self.worker.forget(ident)

    def is_paused(self) -> bool:
        """Whether the person stopped the passes."""
        return bool(self.connections.config()["paused"])

    def run_background(self, stop: threading.Event) -> None:
        """Make the passes that are due, until `stop` is set; the routines wait for the end of the installation."""
        while not stop.is_set():
            try:
                config = self.connections.config()
                if not config["paused"]:
                    self.collector.refresh_due()
                    if config["ready"]:
                        self.runner.run_due()
                        self.worker.run_due()
            except Exception:  # noqa: BLE001 - the loop must outlive an unforeseen failure (full disk…)
                LOG.exception("background pass failed")
            stop.wait(LOOP_SECONDS)
