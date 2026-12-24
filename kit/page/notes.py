"""« Notes »: the wall of the notes of every service, and what the home page says of them."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from typing import Any

from kit.page.blocks import Point, Reading, Wire
from kit.wording import counted

WEEK = timedelta(days=7)
HOME_ROWS = 3
VERSION_CHARS = 12
UNTITLED = "Note sans titre"
Data = dict[str, Any]


def _day(moment: str, now: datetime) -> str:
    """The day of a moment where the person is, empty when the service does not say it."""
    return f"{datetime.fromisoformat(moment).astimezone(now.tzinfo).date()}" if moment else ""


def wire(note: Data, now: datetime) -> Wire:
    """One note as the page reads it. `saisie` is what was typed, when it was written here and can be changed here."""
    ticks = [{"t": item["text"], "c": item["done"]} for item in note["items"]]
    return {
        "id": note["id"],
        "titre": note["title"],
        "texte": note["text"],
        **({"items": ticks} if ticks else {}),
        "liens": [{"titre": link["title"], "url": link["url"]} for link in note["links"]],
        "maj": _day(note["modified"], now),
        "cree": _day(note["created"], now),
        "dossier": note["folder"].replace("/", " › "),
        "lien": note["link"],
        "source": note["source"],
        "epingle": note["pinned"],
        "archive": note["archived"],
        "sensible": note["secret"],
        **({} if note["typed"] is None else {"saisie": note["typed"]}),
    }


def wall(data: Data | None, now: datetime) -> Wire:
    """What `/notes` answers."""
    return {"notes": [wire(note, now) for note in data["notes"]] if data else []}


def notes_block(data: Data) -> Wire:
    """The wall itself asks for the notes: the block only says that they changed, and whether one can be written."""
    text = json.dumps(data["notes"], ensure_ascii=False, sort_keys=True)
    version = hashlib.sha256(text.encode()).hexdigest()[:VERSION_CHARS]
    return {"type": "notes", "version": version, "vide": not data["notes"], "ecriture": data["writable"]}


def notes_summary(data: Data, now: datetime) -> Wire:
    """What the home page says about the notes: those pinned first, then the last ones."""
    shown = [note for note in data["notes"] if not note["archived"]]
    recent = sum(1 for note in shown if datetime.fromisoformat(note["modified"]) >= now - WEEK)
    first = sorted(shown, key=lambda note: not note["pinned"])[:HOME_ROWS]
    points = [Point(note["title"] or UNTITLED, note["folder"].partition("/")[0] or note["source"]) for note in first]
    changed = f"{counted(recent, 'note modifiée', 'notes modifiées')} cette semaine"
    return Reading(changed if recent else "Tes dernières notes", points, eyebrow="Tes notes", hidden=True).to_dict()
