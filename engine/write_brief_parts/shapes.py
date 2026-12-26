"""Typed shapes of the JSON documents `write_brief.py` reads (French wire keys, as written by the collectors)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, NotRequired, TypedDict

from core.models import AnalysisBlock

JsonDict = dict[str, Any]

READING_EYEBROW = "Lecture du jour"  # eyebrow of every daily reading block


def reading_block(title: str, points: list[JsonDict]) -> JsonDict:
    """The `analyse` block of a daily reading, with the wire keys and their order of `AnalysisBlock`."""
    return AnalysisBlock(eyebrow=READING_EYEBROW, title=title, points=points).to_dict()


@dataclass(slots=True)
class SourceIncident:
    """A source that failed during one pass of write_brief.py."""

    section: str
    source: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        """Serialize with the wire keys, in their order."""
        return {
            "rubrique": self.section,
            "source": self.source,
            "detail": self.detail,
        }


class RawMail(TypedDict):
    """One mail of `mails-direct.json`."""

    de: str
    adresse: str
    objet: str
    quand: str
    extrait: NotRequired[str | None]
    categorie: NotRequired[str]
    lien: NotRequired[str | None]


class MailTriage(TypedDict):
    """Triage of one mail, written by the local model or by the deterministic rules."""

    geste: bool
    famille: str
    priorite: str
    expediteur: str
    titre: str
    action: str
    detail: str
    provisoire: NotRequired[bool]


@dataclass(slots=True)
class RuleTriage:
    """A triage decided by the deterministic rules (reminder, parcel) while the local model is unavailable.

    It always asks for a gesture and is always provisional: the model reclassifies the mail on its next pass.
    """

    family: str
    priority: str
    sender: str
    title: str
    action: str
    detail: str

    def to_dict(self) -> MailTriage:
        """Serialize with the wire keys of a `MailTriage`."""
        return {
            "geste": True,
            "famille": self.family,
            "priorite": self.priority,
            "expediteur": self.sender,
            "titre": self.title,
            "action": self.action,
            "detail": self.detail,
            "provisoire": True,
        }
