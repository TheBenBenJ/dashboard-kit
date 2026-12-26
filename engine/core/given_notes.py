"""The notes of the services plugged in around this program, in the shape of `GET /notes`.

A note may hold a password: the program around keeps them in its memory and nothing is written here. It tells only that
notes exist and in which lists the page may write (`notes.json`); the notes themselves are asked when the screen opens.
"""

from __future__ import annotations

import datetime
import urllib.parse
from typing import Any

from core.around import ask_around, tell_around
from core.given import given

NOTES = "notes"
NOTES_PATH = "/notes"


def written_lists() -> list[dict[str, str]] | None:
    """The lists the page may write in; None when no service around tells notes."""
    told = given(NOTES)
    return None if told is None else [{"id": item["id"], "nom": item["name"]} for item in told.get("lists", [])]


def _day(moment: str) -> str | None:
    """The day of a moment where the person is, None when the service does not say it."""
    return datetime.datetime.fromisoformat(moment).astimezone().date().isoformat() if moment else None


def to_wire(note: dict[str, Any]) -> dict[str, Any]:
    """One note as the page reads it; `saisie` is what was typed, when it can be changed from the page."""
    boxes = [{"t": item["text"], "c": item["done"]} for item in note["items"]]
    wire: dict[str, Any] = {
        "id": note["id"],
        "titre": note["title"],
        "texte": note["text"],
        "liens": [{"titre": link["title"], "url": link["url"]} for link in note["links"]],
        "maj": _day(note["modified"]),
        "cree": _day(note["created"]),
        "dossier": note["folder"].replace("/", " › "),
        "lien": note["link"],
        "source": note["source"],
        "epingle": note["pinned"],
        "archive": note["archived"],
        "sensible": note["secret"],
    }
    if boxes:
        wire["items"] = boxes
    if note["typed"] is not None:
        wire["saisie"] = note["typed"]
    return wire


def ask_notes() -> dict[str, Any]:
    """Every note; one that holds a code comes without what it says."""
    return {"notes": [to_wire(note) for note in ask_around(NOTES_PATH)["notes"]]}


def ask_note(ident: str) -> dict[str, Any]:
    """One whole note, asked for by a touch."""
    return to_wire(ask_around(f"{NOTES_PATH}/{urllib.parse.quote(ident, safe='')}"))


def change_note(change: Any) -> dict[str, Any]:
    """Pass on what the page changed: a note written, a box ticked, a pin; ValueError in the words of the list."""
    if not isinstance(change, dict):
        raise ValueError("demande invalide")
    try:
        tell_around(NOTES_PATH, change)
    except OSError as error:
        raise ValueError("tes notes ne répondent pas, réessaie") from error
    return {"id": change.get("id")}
