"""Typed shapes of the JSON documents the build pipeline reads and the blocks it edits.

The `TypedDict`s describe JSON read from disk; the dataclasses are wire shapes the pipeline writes, whose `to_dict()`
keeps the keys and their order of the former hand-built dicts so `brief-data.json` stays byte for byte the same.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NotRequired, TypedDict

from build.wire_fields import OMITTED, add_set

Block = dict[str, Any]
ThemeDict = dict[str, Any]


class DirectMail(TypedDict):
    """One mail of `mails-direct.json` (Gmail IMAP dump, French wire keys)."""

    categorie: str
    quand: NotRequired[str]
    de: str
    adresse: str
    objet: str
    lien: NotRequired[str | None]


class DirectMailbox(TypedDict):
    """`mails-direct.json`: the mails read directly from Gmail."""

    mails: NotRequired[list[DirectMail]]
    releve_a: NotRequired[str]
    jours: NotRequired[int]


class BankAlert(TypedDict):
    """One balance alert of the `banque` section of `jour.json`."""

    ton: NotRequired[str]
    titre: NotRequired[str]
    texte: NotRequired[str]


class BankSection(TypedDict):
    """The `banque` section of `jour.json`: last-24h Bankin' mails."""

    titre: NotRequired[str | None]
    source: NotRequired[str]
    note: NotRequired[str]
    texte: NotRequired[str]
    mouvements: NotRequired[list[dict[str, Any]]]
    alertes: NotRequired[list[BankAlert]]


@dataclass(slots=True)
class DirectMailItem:
    """An inbox item of a reminder or parcel mail read directly from Gmail, without the routine.

    Wire keys in order: id, cle, titre, meta, expediteur, dernier_mail, relances, priorite, action, detail, app, lien.
    """

    item_id: str
    key: str
    title: str
    meta: str
    sender: str
    last_mail: str
    is_reminder: bool
    priority: str
    action: str
    detail: str
    app: str
    url: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "id": self.item_id,
            "cle": self.key,
            "titre": self.title,
            "meta": self.meta,
            "expediteur": self.sender,
            "dernier_mail": self.last_mail,
            "relances": self.is_reminder,
            "priorite": self.priority,
            "action": self.action,
            "detail": self.detail,
            "app": self.app,
            "lien": self.url,
        }


@dataclass(slots=True)
class DailyKnowledge:
    """The "savoir" block of the brief: the day's items, with their date and source when `savoir.json` was read.

    Wire keys in order: date, items, source (`date` and `source` are left out when the file could not be read).
    """

    items: list[Any]
    date: Any = OMITTED
    source: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        out: dict[str, Any] = {}
        add_set(out, ("date", self.date))
        out["items"] = self.items
        add_set(out, ("source", self.source))
        return out
