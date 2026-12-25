"""The parts of the dashboard made of records (« fiches »): written by hand, or read in the documents of the person.

Such a part has nothing to plug in: its first record puts it in the menu, and it goes when it is taken away.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime
from typing import Any

from kit.capabilities import BY_ID
from kit.collector import Collector
from kit.connections import Connection, Connections, Draft
from kit.contract import ProviderError
from kit.files import Download
from kit.intake import Import, Reader, propose
from kit.papers import kind_of as media_type
from kit.records import ABOUT_CHARS, MAX_PAPERS, cleaned, kind_of
from kit.registry import Provider
from kit.shapes import Paper, Question
from kit.shelf import Shelf, tidy

AI = "ai"
Data = dict[str, Any]


def _paper(given: object) -> Paper | None:
    """The document of a request; None when there is none."""
    if not isinstance(given, dict):
        return None
    try:
        content = base64.b64decode(str(given.get("content") or ""), validate=True)
    except (binascii.Error, ValueError) as error:
        raise ProviderError("ce document n'est pas arrivé en entier : recommence") from error
    name = tidy(str(given.get("name") or ""))
    if not content:
        raise ProviderError(f"« {name} » est vide")
    return Paper(name, media_type(name), content)


class Parts:
    """What the page asks about the records. Every method may raise ProviderError, whose text is shown."""

    def __init__(self, connections: Connections, collector: Collector, shelf: Shelf) -> None:
        self._connections, self._collector, self._shelf = connections, collector, shelf

    def provider(self, capability: str) -> Provider:
        """What declares the kinds of records of a part."""
        providers = self._connections.providers.values()
        found = next(
            (item for item in providers if item.manifest.records and item.manifest.capability == capability), None
        )
        if found is None:
            raise ProviderError("cette rubrique ne se remplit pas avec des fiches")
        return found

    def lists(self, capability: str) -> list[Connection]:
        """The lists of records of a part: usually one, and one more for each person followed."""
        wanted = self.provider(capability).manifest.id
        return [item for item in self._connections.of_capability(capability) if item.provider == wanted]

    def _list(self, capability: str, ident: object) -> Connection:
        """The list to write in, made at the first record."""
        lists = self.lists(capability)
        found = next((item for item in lists if item.id == ident), None) or next(iter(lists), None)
        return found or self._connections.save(Draft(self.provider(capability).manifest.id))

    def _reader(self, ident: object) -> Reader:
        """The AI the person names: nothing they import goes to another."""
        connection = next((item for item in self._connections.usable(AI) if item.id == ident), None)
        if connection is None:
            raise ProviderError("choisis l'IA qui lira le document")
        provider, context = self._connections.provider(connection.provider), self._connections.context(connection)
        return Reader(lambda question: _asked(provider, context, question), provider.sees(connection.settings))

    def read(self, body: Data) -> list[Data]:
        """The records an AI finds in a document, or in what the person says: nothing is written."""
        capability = str(body.get("capability"))
        provider = self.provider(capability)
        wanted = [item for item in self.lists(capability) if item.id == body.get("list")] or self.lists(capability)
        lists = [self.public(item) for item in wanted]
        known = [record for part in lists for record in part["records"]]
        said = [*(part["about"] for part in lists), str(body.get("about") or "")[:ABOUT_CHARS]]
        paper = _paper(body.get("paper"))
        if not paper and not said[-1].strip():
            raise ProviderError("choisis un document, ou écris ce que tu sais")
        brought = Import(
            BY_ID[capability].label,
            provider.manifest.records,
            (paper,) if paper else (),
            "\n".join(filter(None, (text.strip() for text in said))),
            getattr(provider.module, "settle", dict),
        )
        return [item.to_dict() for item in propose(brought, self._reader(body.get("ai")), known)]

    def accept(self, body: Data) -> str:
        """Write the records the person accepted, and keep the document they come from; returns the list."""
        capability = str(body.get("capability"))
        kinds, records = self.provider(capability).manifest.records, body.get("records") or []
        if not records:
            raise ProviderError("garde au moins une fiche")
        for record in records:  # all of them are read before anything is written
            if not record.get("id"):
                cleaned(kind_of(kinds, record.get("kind")), record.get("values") or {})
        paper = _paper(body.get("paper"))
        with self._connections.guard:
            connection = self._list(capability, body.get("list"))
            self._add(connection, body, paper)
        self._collector.refresh_brought(connection)
        return connection.id

    def _add(self, connection: Connection, body: Data, paper: Paper | None) -> None:
        kept = self._connections.received(connection.id)
        name = self._shelf.keep(connection.id, paper) if paper else ""
        try:
            for record in body["records"]:
                saved = {**record, "action": "save", "paper": name}
                after = self._connections.edited(connection, kept, saved)
                # a record of another list, or gone since it was read, is a new one here
                kept = after or self._edited(connection, kept, {**saved, "id": ""})
            if paper:
                kept = {**kept, "papers": [*kept.get("papers", []), self._line(name, paper, body)][-MAX_PAPERS:]}
        except ProviderError:
            self._shelf.remove(connection.id, name)
            raise
        self._connections.keep(connection, kept)

    def _edited(self, connection: Connection, kept: Data, change: Data) -> Data:
        return self._connections.edited(connection, kept, change) or kept

    def _line(self, name: str, paper: Paper, body: Data) -> Data:
        """What is said of a document in the list of those kept."""
        day = datetime.now(self._connections.zone()).date().isoformat()
        said = str(body.get("about") or "").strip()[:ABOUT_CHARS]
        return {"id": name, "name": paper.name, "size": len(paper.content), "day": day, "about": said}

    def change(self, body: Data) -> str:
        """One gesture on a record, on what is said of the part, or on a document kept; returns the list."""
        capability = str(body.get("capability"))
        if body.get("action") == "forget":
            return self._forget_paper(capability, str(body.get("paper")))
        if body.get("id"):
            self._collector.refresh_brought(self._connections.edit(capability, body))
            return ""
        with self._connections.guard:
            connection = self._list(capability, body.get("list"))
            kept = self._connections.received(connection.id)
            if body.get("action") == "about":
                kept = {**kept, "about": str(body.get("about") or "").strip()[:ABOUT_CHARS]}
            else:
                kept = self._edited(connection, kept, body)
            self._connections.keep(connection, kept)
        self._collector.refresh_brought(connection)
        return connection.id

    def _forget_paper(self, capability: str, name: str) -> str:
        """Erase a document; the records it gave stay."""
        for connection in self.lists(capability):
            kept = self._connections.received(connection.id)
            papers = [item for item in kept.get("papers", []) if item["id"] != name]
            if len(papers) != len(kept.get("papers", [])):
                self._connections.keep(connection, {**kept, "papers": papers})
                self._shelf.remove(connection.id, name)
                return connection.id
        raise ProviderError("ce document n'est plus là")

    def open(self, ident: str, name: str) -> tuple[str, Download]:
        """A document kept, with the name the person knows it by."""
        kept = self._connections.received(self._connections.get(ident).id)
        found = next((item for item in kept.get("papers", []) if item["id"] == name), None)
        if found is None:
            raise ProviderError("ce document n'est plus là")
        return found["name"], self._shelf.open(ident, name)

    def public(self, connection: Connection) -> Data:
        """The records of a list with its documents, for the page; nothing for another service."""
        if not self._connections.manifest(connection).records:
            return {}
        provider, kept = self._connections.provider(connection.provider), self._connections.received(connection.id)
        papers = kept.get("papers", [])
        there = {item["id"] for item in papers}
        records = [
            {**item, "paper": item["paper"] if item["paper"] in there else ""}
            for item in provider.call("records", kept)
        ]
        return {"records": records, "papers": papers, "about": kept.get("about", "")}


def _asked(provider: Provider, context: Any, question: Question) -> str:
    return str(provider.call("ask", context, question))
