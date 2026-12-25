"""The services a person plugged in: their settings, their secrets, and what a provider receives from them.

A connection is one use of a provider (two calendars are two connections). Its plain settings are in `config.json`,
its secrets in `secrets/<id>.json`: the page learns which secrets are set, never their value.
"""

from __future__ import annotations

import secrets
import threading
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from kit.brands import Brand, brand_of, lends, lent
from kit.capabilities import BY_ID, CAPABILITIES
from kit.contract import Context, Field, Manifest, ProviderError, is_visible
from kit.oauth import AccessLost, Client, redeem, refreshed
from kit.oauth import Pending as PendingAuthorisation
from kit.records import Written, changed
from kit.registry import READ, SENT, WRITTEN, Provider
from kit.schedule import MIN_MINUTES, Schedule
from kit.store import Guard, Store

CONFIG_FILE = "config.json"
TOKEN_KEY = "$token"
DEFAULT_ZONE = "Europe/Paris"
NAME_CHARS, NOTE_CHARS = 60, 200


@dataclass(frozen=True, slots=True)
class Connection:
    """One plugged-in service."""

    id: str
    provider: str
    name: str
    settings: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize for `config.json`."""
        return {"id": self.id, "provider": self.provider, "name": self.name, "settings": self.settings}


@dataclass(frozen=True, slots=True)
class Draft:
    """What the form sends: a new connection when `id` is empty. An empty secret keeps the one already saved.

    `like` is another connection of the same account: what the form does not say is taken from it.
    """

    provider: str
    id: str = ""
    name: str = ""
    settings: dict[str, Any] = field(default_factory=dict)
    like: str = ""

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> Draft:
        """Read the page's request."""
        settings = payload.get("settings")
        return cls(
            provider=str(payload.get("provider") or ""),
            id=str(payload.get("id") or ""),
            name=str(payload.get("name") or "").strip()[:NAME_CHARS],
            settings=settings if isinstance(settings, dict) else {},
            like=str(payload.get("like") or ""),
        )


@dataclass(frozen=True, slots=True)
class Prepared:
    """A service found or begun for the person, who still has to complete it. It never holds a secret."""

    id: str
    provider: str
    name: str
    settings: dict[str, Any] = field(default_factory=dict)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize for `config.json` and the page."""
        return asdict(self)


def default_config() -> dict[str, Any]:
    """The settings of a dashboard nobody has set up yet."""
    return {
        "name": "",
        "timezone": DEFAULT_ZONE,
        "ready": False,
        "tabs": [capability.id for capability in CAPABILITIES if capability.tab and capability.usual],
        "paused": False,  # whether nothing passes by itself
        "logos": True,  # whether the logos of the companies are asked to Google, by the name of their site
        "home_order": [],  # cards of the home page, capabilities and routines; the others come after
        "home_hidden": [],
        "muted": [],  # connections turned off: neither read nor shown
        "writer": "",  # the AI that may read mails and figures by itself to write the page
        "routines": None,  # until the first change, the ones a new dashboard starts with
        "chores": [],  # the routines that act, installed from `chores/` or from a plugin
        "schedules": {},  # the rhythm chosen for a connection, by id
        "connections": [],
        "prepared": [],  # services to complete
    }


class HasFields(Protocol):
    """What has a form: a provider or a chore."""

    @property
    def fields(self) -> tuple[Field, ...]:
        """What is asked."""


def _filled(item: Field, fields: tuple[Field, ...], values: dict[str, Any]) -> Any:
    """The value a field takes when the person gave none: the one its preset fills, else its default."""
    for other in fields:
        chosen = next((option for option in other.options if option.value == values.get(other.key)), None)
        if chosen and item.key in chosen.fill:
            return chosen.fill[item.key]
    return item.default


def completed(manifest: HasFields, given: dict[str, Any]) -> dict[str, Any]:
    """The declared fields only, with presets and defaults where nothing was given."""
    values: dict[str, Any] = {}
    for item in manifest.fields:
        value = given.get(item.key)
        missing = value is None or (value == "" and not is_visible(item.when, {**given, **values}))
        values[item.key] = _filled(item, manifest.fields, {**given, **values}) if missing else value
    return values


def usual_name(manifest: Manifest, values: dict[str, Any]) -> str:
    """The name of a connection the person did not name: the service chosen in the form, else the provider."""
    item = manifest.preset()
    if item is None or not is_visible(item.when, values):
        return manifest.name
    chosen = next((option for option in item.options if option.value == values[item.key]), None)
    return chosen.label if chosen and chosen.value != "other" else manifest.name


def missing(manifest: HasFields, values: dict[str, Any]) -> list[str]:
    """The labels of the visible required fields that are empty."""
    return [
        item.label
        for item in manifest.fields
        if item.required and is_visible(item.when, values) and not values[item.key]
    ]


def check(manifest: HasFields, values: dict[str, Any]) -> None:
    """ProviderError when a visible required field is empty."""
    empty = missing(manifest, values)
    if empty:
        raise ProviderError(f"il manque : {', '.join(empty)}")


class Connections:
    """Reads and changes the connections of one dashboard."""

    def __init__(self, store: Store, providers: dict[str, Provider], local_host: str) -> None:
        self._store = store
        self._local_host = local_host
        self._lock = store.guard
        self._token_lock = threading.Lock()
        self.providers = providers

    @property
    def guard(self) -> Guard:
        """What is held while `config.json` is read, changed and written."""
        return self._lock

    def config(self) -> dict[str, Any]:
        """The dashboard's settings, completed when a newer version added some."""
        return {**default_config(), **self._store.read(CONFIG_FILE, {})}

    def change_config(self, **changes: Any) -> None:
        """Replace some of the settings."""
        with self._lock:
            self._store.write(CONFIG_FILE, {**self.config(), **changes})

    def all(self) -> list[Connection]:
        """The connections whose provider is still installed."""
        found = [Connection(**raw) for raw in self.config()["connections"]]
        return [connection for connection in found if connection.provider in self.providers]

    def get(self, ident: str) -> Connection:
        """One connection; ProviderError when it is gone."""
        found = next((connection for connection in self.all() if connection.id == ident), None)
        if found is None:
            raise ProviderError("cette connexion n'existe plus")
        return found

    def of_capability(self, capability: str) -> list[Connection]:
        """The connections that serve one capability."""
        return [item for item in self.all() if self.manifest(item).capability == capability]

    def usable(self, capability: str) -> list[Connection]:
        """Those of a capability that are not turned off."""
        muted = self.config()["muted"]
        return [item for item in self.of_capability(capability) if item.id not in muted]

    def player(self) -> Connection | None:
        """The music service whose playback the page can drive, when there is one."""
        found = (item for item in self.usable("music") if self.provider(item.provider).plays and self.authorised(item))
        return next(found, None)

    def manifest(self, connection: Connection) -> Manifest:
        """The manifest of a connection's provider."""
        return self.providers[connection.provider].manifest

    def provider(self, ident: str) -> Provider:
        """One provider; ProviderError when it is not installed."""
        if ident not in self.providers:
            raise ProviderError("ce service n'est pas installé")
        return self.providers[ident]

    def secrets(self, ident: str) -> dict[str, Any]:
        """The secrets of a connection, for the server only."""
        return self._store.read(f"secrets/{ident}.json", {}) if ident else {}

    def prepared(self) -> list[Prepared]:
        """The services the person has to complete, whose provider is still installed."""
        found = [Prepared(**raw) for raw in self.config()["prepared"]]
        return [item for item in found if item.provider in self.providers]

    def prepare(self, draft: Draft, note: str = "") -> Prepared:
        """Leave a form begun, in place of the one of the same name; a secret is left out, whoever gave it."""
        manifest = self.provider(draft.provider).manifest
        values = self.values(draft)
        plain = {key: value for key, value in values.items() if key not in manifest.secret_keys()}
        name = draft.name or usual_name(manifest, values)
        saved = Prepared(f"prepared-{secrets.token_hex(4)}", manifest.id, name, plain, note.strip()[:NOTE_CHARS])
        with self._lock:
            kept = [item for item in self.prepared() if (item.provider, item.name) != (saved.provider, saved.name)]
            self.change_config(prepared=[item.to_dict() for item in [*kept, saved]])
        return saved

    def forget_prepared(self, ident: str) -> None:
        """Drop a form that was completed, or that the person does not want."""
        with self._lock:
            self.change_config(prepared=[item.to_dict() for item in self.prepared() if item.id != ident])

    def values(self, draft: Draft) -> dict[str, Any]:
        """The full settings of a draft, for the server only: an empty secret takes the saved one."""
        manifest = self.provider(draft.provider).manifest
        saved = self.secrets(self.get(draft.id).id) if draft.id else {}
        given = {**self._lent(draft, manifest), **draft.settings}
        for key in manifest.secret_keys():
            given[key] = given.get(key) or saved.get(key, "")
        values = completed(manifest, given)
        return {
            key: value.replace("{local}", self._local_host) if isinstance(value, str) else value
            for key, value in values.items()
        }

    def _lent(self, draft: Draft, manifest: Manifest) -> dict[str, Any]:
        """What another service of the same account already knows: never that of another brand."""
        if not draft.like:
            return {}
        lender = self.get(draft.like)
        known = {**lender.settings, **self.secrets(lender.id)}
        brand = brand_of(manifest, draft.settings)
        if brand != self.brand(lender) or not lends(brand, lender.provider, manifest.id):
            raise ProviderError("ces deux services n'ont pas le même accès")
        return lent(brand, known, manifest.id)

    def brand(self, connection: Connection) -> Brand:
        """Whose service a connection is."""
        return brand_of(self.manifest(connection), connection.settings)

    def save(self, draft: Draft) -> Connection:
        """Save a draft; the secrets go to their own file. A changed application loses its former access."""
        manifest = self.provider(draft.provider).manifest
        with self._lock:
            if draft.id and self.get(draft.id).provider != draft.provider:
                raise ProviderError("cette connexion appartient à un autre service")
            values = self.values(draft)
            check(manifest, values)
            ident = draft.id or f"{manifest.id}-{secrets.token_hex(4)}"
            hidden = {key: values[key] for key in manifest.secret_keys()}
            before = self.secrets(draft.id)
            if TOKEN_KEY in before and not self._client_changed(draft.id, manifest, values, before):
                hidden[TOKEN_KEY] = before[TOKEN_KEY]
            plain = {key: value for key, value in values.items() if key not in hidden}
            saved = Connection(ident, manifest.id, draft.name or usual_name(manifest, values), plain)
            self._store.write(f"secrets/{ident}.json", hidden)
            self._replace(saved, manifest)
        return saved

    def _client_changed(self, ident: str, manifest: Manifest, values: dict[str, Any], before: dict[str, Any]) -> bool:
        old = {**self.get(ident).settings, **before}
        return manifest.oauth is not None and any(old.get(k) != values.get(k) for k in ("client_id", "client_secret"))

    def _replace(self, saved: Connection, manifest: Manifest) -> None:
        """Put the connection in the settings; a capability served by one service only drops the former one."""
        kept, replaced = [], False
        for other in self.all():
            if other.id == saved.id:
                kept.append(saved)
                replaced = True
            elif not BY_ID[manifest.capability].multiple and self.manifest(other).capability == manifest.capability:
                self._forget(other.id)
            else:
                kept.append(other)
        if not replaced:
            kept.append(saved)
        shown = {} if self.of_capability(manifest.capability) else self._shown(manifest.capability)
        self.change_config(connections=[connection.to_dict() for connection in kept], **shown)

    def _shown(self, capability: str) -> dict[str, list[str]]:
        """The menu with the screen of a capability: its first service puts it there."""
        tabs = self.config()["tabs"]
        return {"tabs": [*tabs, capability]} if BY_ID[capability].tab and capability not in tabs else {}

    def credits(self, capability: str) -> list[dict[str, Any]]:
        """How the services plugged in for a capability ask to be named next to their data."""
        manifests = {item.id: item for item in map(self.manifest, self.usable(capability))}
        return [{"provider": item.id, **item.credit.to_dict()} for item in manifests.values() if item.credit]

    def schedule(self, connection: Connection) -> Schedule:
        """The rhythm of a connection: the one chosen, else the one its provider suggests."""
        chosen = self.config()["schedules"].get(connection.id)
        return Schedule.from_payload(chosen) if chosen else self.advised(connection)

    def advised(self, connection: Connection) -> Schedule:
        """The rhythm its provider suggests."""
        return Schedule(minutes=max(self.manifest(connection).refresh_minutes, MIN_MINUTES))

    def plan(self, idents: Iterable[str], schedule: Schedule | None) -> None:
        """Choose the rhythm of some connections; None goes back to the one each provider suggests."""
        with self._lock:
            known, wanted = {connection.id for connection in self.all()}, set(idents)
            if not wanted <= known:
                raise ProviderError("cette connexion n'existe plus")
            if any(self.feed(self.get(ident)) != READ for ident in wanted):
                raise ProviderError("ce service n'est pas relu : ses données arrivent d'elles-mêmes")
            others = {key: value for key, value in self.config()["schedules"].items() if key in known - wanted}
            chosen = dict.fromkeys(sorted(wanted), schedule.to_dict()) if schedule else {}
            self.change_config(schedules={**others, **chosen})

    def _forget(self, ident: str) -> None:
        self._store.delete(f"secrets/{ident}.json")
        self._store.delete(f"cache/{ident}.json")
        self._store.delete(f"received/{ident}.json")
        self._store.delete_folder(f"papers/{ident}")

    def delete(self, ident: str) -> None:
        """Unplug a service and erase its secrets and its data."""
        with self._lock:
            self.get(ident)
            self.change_config(connections=[item.to_dict() for item in self.all() if item.id != ident])
            self._forget(ident)

    def zone(self) -> ZoneInfo:
        """The person's time zone."""
        try:
            return ZoneInfo(self.config()["timezone"])
        except (ZoneInfoNotFoundError, ValueError, OSError):
            return ZoneInfo(DEFAULT_ZONE)

    def draft_context(self, draft: Draft) -> Context:
        """What the provider receives to test a draft that may not be saved yet."""
        manifest = self.provider(draft.provider).manifest
        values = self.values(draft)
        check(manifest, values)
        return self._context(Connection(draft.id, manifest.id, draft.name or usual_name(manifest, values)), values)

    def context(self, connection: Connection) -> Context:
        """What the provider receives to serve a saved connection."""
        values = completed(self.manifest(connection), {**connection.settings, **self.secrets(connection.id)})
        return self._context(connection, values)

    def _context(self, connection: Connection, values: dict[str, Any]) -> Context:
        zone, ident, manifest = self.zone(), connection.id, self.manifest(connection)
        authorised = manifest.oauth is not None and TOKEN_KEY in self.secrets(ident)
        return Context(
            settings=values,
            now=datetime.now(zone),
            timezone=zone,
            access_token=(lambda: self._access_token(ident)) if authorised else None,
            linked=self._linked(manifest, values),
            received=self.received(ident),
            connection=ident,
            name=connection.name,
        )

    def received(self, ident: str) -> dict[str, Any]:
        """What was kept of what was sent to a connection."""
        kept: dict[str, Any] = self._store.read(f"received/{ident}.json", {}).get("kept", {}) if ident else {}
        return kept

    def received_at(self, ident: str) -> str:
        """When something was last sent to a connection; empty when nothing ever was."""
        return str(self._store.read(f"received/{ident}.json", {}).get("at", ""))

    def feed(self, connection: Connection) -> str:
        """How its data comes: read, sent or written."""
        return self.providers[connection.provider].feed

    def receive(self, provider: str, sent: dict[str, Any]) -> Connection:
        """Let a provider keep what it wants of what was sent to it."""
        found = next((item for item in self.all() if item.provider == provider), None)
        if found is None or self.feed(found) != SENT:
            raise ProviderError("ce service n'est pas branché : enregistre-le d'abord dans ton Dashboard")
        with self._lock:
            kept = self.providers[provider].call("receive", self.context(found), self.received(found.id), sent)
            self.keep(found, kept)
        return found

    def keep(self, connection: Connection, kept: dict[str, Any]) -> None:
        """Replace what is kept of what was sent to a connection, or written in it."""
        moment = datetime.now(self.zone()).isoformat()
        self._store.write(f"received/{connection.id}.json", {"at": moment, "kept": kept})

    def edit(self, capability: str, change: dict[str, Any]) -> Connection:
        """Write a change made in the page: in the list it names (`list`), else in the one that knows its subject."""
        written = [item for item in self.of_capability(capability) if self.feed(item) == WRITTEN]
        lists = [item for item in written if item.id == change.get("list")] or written
        with self._lock:
            for item in lists:
                kept = self.edited(item, self.received(item.id), change)
                if kept is not None:
                    self.keep(item, kept)
                    return item
        raise ProviderError("cette ligne n'existe plus" if lists else "branche d'abord une liste dans Services")

    def edited(self, connection: Connection, kept: dict[str, Any], change: dict[str, Any]) -> dict[str, Any] | None:
        """What a list becomes after one gesture; None when it is about another list."""
        provider = self.providers[connection.provider]
        if isinstance(provider.module, Written):
            return changed(provider.manifest.records, kept, change)
        after: dict[str, Any] | None = provider.call("edit", self.context(connection), kept, change)
        return None if after is None else {**kept, **after}

    def _linked(self, manifest: Manifest, values: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """The settings of the other connection a field points to (the mailbox Bankin' writes to)."""
        chosen = {values[item.key] for item in manifest.fields if item.type == "connection" and values[item.key]}
        found = [connection for connection in self.all() if connection.id in chosen]
        return {item.id: completed(self.manifest(item), {**item.settings, **self.secrets(item.id)}) for item in found}

    def client(self, connection: Connection) -> Client:
        """The application the person created at the provider's."""
        secret = str(self.secrets(connection.id).get("client_secret") or "").strip()
        return Client(str(connection.settings.get("client_id") or "").strip(), secret)

    def authorised(self, connection: Connection) -> bool:
        """Whether the provider's site granted the access, when it has to."""
        return self.manifest(connection).oauth is None or TOKEN_KEY in self.secrets(connection.id)

    def may(self, connection: Connection, does: Iterable[str]) -> bool:
        """Whether the access the person granted covers what a chore asks of a service."""
        oauth = self.manifest(connection).oauth
        return oauth is None or oauth.extra(does) <= self._granted(connection)

    def _granted(self, connection: Connection) -> set[str]:
        token = self.secrets(connection.id).get(TOKEN_KEY) or {}
        return set(str(token.get("scope") or "").split())

    def scope(self, connection: Connection, does: Iterable[str]) -> str:
        """What to ask the site of a service: what the screens need, some abilities, and what was granted before."""
        oauth = self.manifest(connection).oauth
        if oauth is None:
            raise ProviderError("ce service ne demande pas d'autorisation")
        return " ".join(
            [oauth.scope, *sorted(oauth.extra(does) | (oauth.extra(oauth.grants) & self._granted(connection)))]
        )

    def grant(self, pending: PendingAuthorisation, code: str) -> Connection:
        """Keep the access the person has just granted."""
        connection = self.get(pending.connection)
        oauth = self.manifest(connection).oauth
        if oauth is None:
            raise ProviderError("ce service ne demande pas d'autorisation")
        self._keep_token(connection.id, redeem(oauth, self.client(connection), pending, code))
        return connection

    def _keep_token(self, ident: str, token: dict[str, Any]) -> None:
        with self._lock:
            self._store.write(f"secrets/{ident}.json", {**self.secrets(ident), TOKEN_KEY: token})

    def _drop_token(self, ident: str) -> None:
        with self._lock:
            kept = {key: value for key, value in self.secrets(ident).items() if key != TOKEN_KEY}
            self._store.write(f"secrets/{ident}.json", kept)

    def _access_token(self, ident: str) -> str:
        """A valid access token, renewed when needed; one renewal at a time."""
        connection = self.get(ident)
        oauth = self.manifest(connection).oauth
        with self._token_lock:
            token = self.secrets(ident).get(TOKEN_KEY)
            if oauth is None or not token:
                raise ProviderError("appuie d'abord sur « Autoriser »")
            try:
                new = refreshed(oauth, self.client(connection), token)
            except AccessLost:
                self._drop_token(ident)  # the page then shows « Autoriser » again
                raise
            if new is not token:
                self._keep_token(ident, new)
        return str(new["access_token"])
