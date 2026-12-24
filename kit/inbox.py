"""The address a phone sends its data to: it holds a key of its own, because no session is open there."""

from __future__ import annotations

import hmac
import secrets

from kit.store import Store

KEY_FILE = "secrets/inbox.json"
PREFIX = "/in/"
KEY_BYTES = 24


class Inbox:
    """The door of what is sent to the dashboard: `/in/<key>/<provider>`."""

    def __init__(self, store: Store) -> None:
        self._store = store

    @property
    def key(self) -> str:
        """The key of this dashboard, drawn the first time it is needed."""
        with self._store.guard:
            known = self._store.read(KEY_FILE, {}).get("key")
            if not known:
                known = secrets.token_urlsafe(KEY_BYTES)
                self._store.write(KEY_FILE, {"key": known})
        return str(known)

    @property
    def path(self) -> str:
        """What an address starts with, before the provider's id."""
        return f"{PREFIX.lstrip('/')}{self.key}/"

    def provider_of(self, path: str) -> str:
        """The provider an address leads to; empty when its key is not the right one."""
        key, _, provider = path.removeprefix(PREFIX).partition("/")
        return provider if hmac.compare_digest(key.encode(), self.key.encode()) else ""
