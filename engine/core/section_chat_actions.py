"""What the model may propose in the « Discuter » panel, and what the owner may validate: shapes and checks, pure.

The model has no tool: it writes a `:::proposition` block in its answer (prompts/section-chat.md), the page shows it as
a small form, and only the button runs it (api/section_chat/actions.py). What runs is what the form holds, checked again
here: never the model's text directly.
"""

from __future__ import annotations

import datetime
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

TASK, EVENT, CARD, TICKET = "tache", "rendezvous", "fiche", "ticket"
KIND_FIELDS = {
    TASK: ("titre", "jour"),
    EVENT: ("titre", "jour", "debut", "fin", "lieu"),
    CARD: ("texte",),
    TICKET: ("titre", "texte"),
}
FIELD_MAX_CHARS = {"titre": 80, "jour": 10, "debut": 5, "fin": 5, "lieu": 200, "texte": 4000}
PROPOSALS_MAX = 3  # per answer: more would be a form to fill in, not a conversation
_BLOCK_RE = re.compile(r"^[ \t]*:::[ \t]*proposition[ \t]+(\w+)[^\n]*\n(.*?)^[ \t]*:::[ \t]*$", re.M | re.S)
_FIELD_RE = re.compile(r"^\s*(titre|jour|debut|fin|lieu)\s*\|\s*(.*?)\s*$")
_CLOCK_RE = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")


class FieldError(ValueError):
    """A field the owner has to correct; the message is shown on the page."""


@dataclass(slots=True)
class Proposal:
    """One action offered in an answer: its kind and the fields of its form."""

    kind: str
    fields: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """The wire form (French keys)."""
        return {"genre": self.kind, "champs": self.fields}

    def value(self, name: str) -> str:
        """A field, '' when it is not given."""
        return self.fields.get(name, "")

    @property
    def day(self) -> datetime.date | None:
        """The checked day, None without one."""
        return datetime.date.fromisoformat(self.value("jour")) if self.value("jour") else None


def _read_block(kind: str, body: str) -> Proposal:
    """`name | value` lines are the short fields; every other line belongs to the text."""
    allowed = KIND_FIELDS[kind]
    fields = dict.fromkeys(allowed, "")
    text: list[str] = []
    for line in body.splitlines():
        match = _FIELD_RE.match(line)
        if match and match.group(1) in allowed:
            fields[match.group(1)] = match.group(2)[: FIELD_MAX_CHARS[match.group(1)]]
        else:
            text.append(line)
    if "texte" in allowed:
        fields["texte"] = "\n".join(text).strip()[: FIELD_MAX_CHARS["texte"]]
    return Proposal(kind, fields)


def parse_proposals(text: str) -> list[Proposal]:
    """The complete proposals of an answer, in order; an unknown kind is ignored."""
    found = [_read_block(kind, body) for kind, body in _BLOCK_RE.findall(text) if kind in KIND_FIELDS]
    return found[:PROPOSALS_MAX]


def _check_day(value: str, today: datetime.date) -> None:
    try:
        day = datetime.date.fromisoformat(value)
    except ValueError as error:
        raise FieldError("jour illisible") from error
    if day < today:
        raise FieldError("ce jour est déjà passé")


def _check_hours(start: str, end: str) -> None:
    if any(value and not _CLOCK_RE.fullmatch(value) for value in (start, end)):
        raise FieldError("heure illisible")
    if end and not start:
        raise FieldError("il manque l'heure de début")
    if end and end <= start:
        raise FieldError("la fin doit venir après le début")


def checked_proposal(kind: str, raw: Any, today: datetime.date) -> Proposal:
    """What the form sent, ready to run; FieldError says what to correct."""
    if not isinstance(raw, Mapping):
        raise FieldError("proposition illisible")
    fields: dict[str, str] = {}
    for name in KIND_FIELDS[kind]:
        value = raw.get(name, "")
        if not isinstance(value, str):
            raise FieldError("proposition illisible")
        value = value.strip() if name == "texte" else " ".join(value.split())
        if len(value) > FIELD_MAX_CHARS[name]:
            raise FieldError(f"{name} trop long : {FIELD_MAX_CHARS[name]} caractères au plus")
        fields[name] = value
    if "titre" in fields and not fields["titre"]:
        raise FieldError("il manque un titre")
    if "texte" in fields and not fields["texte"]:
        raise FieldError("il manque un texte")
    if fields.get("jour") or kind == EVENT:
        _check_day(fields["jour"], today)
    if kind == EVENT:
        _check_hours(fields["debut"], fields["fin"])
    return Proposal(kind, fields)
