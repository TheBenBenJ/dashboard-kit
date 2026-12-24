"""The addresses the exported page asks: its data, what the person ticks and changes, and whether something is new."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from kit.page.brief import Page, brief, settings_only
from kit.page.choices import ChoiceBook
from kit.page.merchants import merchant_key
from kit.page.music import Credit
from kit.page.notes import wall, wire

VERSION_CHARS = 16
NOTES = "notes"
Payload = dict[str, Any]


class PageService:
    """Answers the page from the state of the dashboard. Every method may raise ProviderError, whose text is shown."""

    def __init__(self, dashboard: Any, template: str = "", *, only_settings: bool = False) -> None:
        self._dashboard = dashboard
        self._template = template
        self._only_settings = only_settings  # the program of `engine/` shows the rest
        self._book = ChoiceBook(dashboard.store)

    def data(self) -> Payload:
        """The day, its screens and their blocks."""
        dashboard = self._dashboard
        config = dashboard.connections.config()
        if self._only_settings:
            return settings_only(self._now())
        manifests = [dashboard.connections.manifest(item) for item in dashboard.connections.all()]
        hidden = frozenset(config["home_hidden"])
        page = Page(
            data=dashboard.collector.data(),
            choices=self._book.read(),
            now=self._now(),
            capabilities=frozenset(manifest.capability for manifest in manifests),
            readings=self._readings(hidden, config["home_order"]),
            prepared=dashboard.prepared(),
            credits=self._credits(),
            hidden=hidden,
        )
        return brief(page, config["tabs"])

    def _now(self) -> datetime:
        return datetime.now(self._dashboard.connections.zone())

    def _credits(self) -> list[Credit]:
        """The services that ask to be named next to their data."""
        asked = [item.manifest for item in self._dashboard.connections.providers.values() if item.manifest.credit]
        return [Credit(item.id, item.credit.name, item.credit.link, item.credit.logo) for item in asked]

    def _readings(self, hidden: frozenset[str], order: list[str]) -> list[Payload]:
        """The last answers of the routines kept on the home page, in the order the person chose."""
        routines = [item for item in self._dashboard.routines.all() if item.id not in hidden]
        ranks = {ident: rank for rank, ident in enumerate(order)}
        routines.sort(key=lambda item: ranks.get(item.id, len(ranks)))
        return [{"name": item.name, "text": self._dashboard.runner.entry(item.id).get("text", "")} for item in routines]

    def notes(self) -> Payload:
        """The notes of every service, apart from the rest of the page: they weigh more than all of it."""
        return wall(self._dashboard.collector.data().get(NOTES), self._now())

    def note(self, ident: str) -> Payload:
        """One whole note, whatever it holds."""
        return wire(self._dashboard.note(ident), self._now())

    def status(self) -> Payload:
        """What tells the page that its data, or the page itself, changed."""
        data = self.data()
        for day in data["briefs"]:
            day.pop("genere_a")
        config = self._dashboard.connections.config()  # the page is drawn again for a new name, or without the logos
        text = json.dumps([data, config["name"], config["logos"]], ensure_ascii=False, sort_keys=True)
        return {"version": hashlib.sha256(text.encode()).hexdigest()[:VERSION_CHARS], "gabarit": self._template}

    def reads(self) -> dict[str, Callable[[], Payload]]:
        """What the page asks, by address."""
        return {"/brief-data.json": self.data, "/status": self.status, "/ticks": self._book.marks, "/notes": self.notes}

    def writes(self) -> dict[str, Callable[[Payload], Payload]]:
        """What the page sends, by address."""
        return {
            "/ticks": lambda body: self._book.mark(body, self._now().date()),
            "/tick": self._book.tick,
            "/tasks": self._book.task,
            "/budget-envelope": self._book.set_budget,
            "/expense-visibility": self._book.hide_expense,
            "/expense-deferral": self._book.move_expense,
            "/expense-category": lambda body: self._book.sort_expense(body, self._merchant(str(body.get("id")))),
            "/treatments": lambda body: self._edit("treatment", body),
            "/notes": lambda body: self._edit(NOTES, body),
            "/refresh": lambda _: self._refresh(),
        }

    def _merchant(self, ident: str) -> str:
        """The shop of an operation: the next ones of the same shop take its category."""
        movements = self._dashboard.collector.data().get("bank", {}).get("transactions", [])
        return next((merchant_key(item["label"]) for item in movements if item["id"] == ident), "")

    def _edit(self, capability: str, change: Payload) -> Payload:
        self._dashboard.edit(capability, change)
        return {"ok": True}

    def _refresh(self) -> Payload:
        self._dashboard.collector.refresh_all()
        return {"ok": True}
