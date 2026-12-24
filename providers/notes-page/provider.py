"""The notes the person writes in the page: nothing is read outside, everything stays in the data folder."""

import re
import secrets
from collections.abc import Callable
from typing import Any

from kit.contract import Context, ProviderError
from kit.notes import TEXT_CHARS, moment, notes_data
from kit.shapes import CheckItem, Note, NotesData
from kit.wording import counted

MAX_NOTES, TITLE_CHARS = 300, 120
TO_DO, DONE = "☐", "☑"  # as the person sees them in the form
DASH = re.compile(r"^\s*[-*]\s*(?=\S)")
Data = dict[str, Any]


def _lines(text: str) -> str:
    """What was typed, a line that starts with a dash being a box to tick."""
    typed = text.replace("\r\n", "\n").strip()[:TEXT_CHARS]
    return "\n".join(DASH.sub(f"{TO_DO} ", line.rstrip()) for line in typed.split("\n"))


def _saved(change: Data, known: Data, now: str) -> Data:
    given = change.get("note") or {}
    title, text = " ".join(str(given.get("title") or "").split())[:TITLE_CHARS], _lines(str(given.get("text") or ""))
    if not title and not text:
        raise ProviderError("écris d'abord quelque chose")
    return {**known, "title": title, "text": text, "modified": now}


def _ticked(change: Data, known: Data, now: str) -> Data:
    """The note with one box changed: `item` is its rank among the boxes."""
    lines = known["text"].split("\n")
    boxes = [rank for rank, line in enumerate(lines) if line.startswith((TO_DO, DONE))]
    item = change.get("item")
    if not isinstance(item, int) or not 0 <= item < len(boxes):
        raise ProviderError("cette case n'existe plus")
    line = lines[boxes[item]]
    lines[boxes[item]] = (DONE if change.get("done") is True else TO_DO) + line[1:]
    return {**known, "text": "\n".join(lines), "modified": now}


CHANGES: dict[str, Callable[[Data, Data, str], Data | None]] = {
    "save": _saved,
    "tick": _ticked,
    "pin": lambda change, known, _: {**known, "pinned": change.get("on") is True},
    "archive": lambda change, known, _: {**known, "archived": change.get("on") is True, "pinned": False},
    "remove": lambda *_: None,
}


def edit(context: Context, kept: Data, change: Data) -> Data | None:
    """The notes after one gesture in the page; None when the note belongs to another service."""
    notes, now = kept.get("notes", []), moment(context.now.timestamp())
    action, ident = CHANGES.get(str(change.get("action"))), str(change.get("id") or "")
    if action is None:
        raise ProviderError("action inconnue")
    if not ident:
        if change["action"] != "save":
            return None
        if len(notes) >= MAX_NOTES:
            raise ProviderError(f"la liste est pleine : {MAX_NOTES} notes au plus")
        return {"notes": [*notes, _saved(change, {"id": secrets.token_hex(4), "created": now}, now)]}
    owner, _, ident = ident.partition(".")
    if owner != context.connection or all(note["id"] != ident for note in notes):
        return None
    changed = [action(change, note, now) if note["id"] == ident else note for note in notes]
    return {"notes": [note for note in changed if note]}


def _note(kept: Data) -> Note:
    lines = kept["text"].split("\n")
    return Note(
        id=kept["id"],
        title=kept["title"],
        modified=kept["modified"],
        text="\n".join(line for line in lines if not line.startswith((TO_DO, DONE))).strip(),
        items=[CheckItem(line[1:].strip(), line[0] == DONE) for line in lines if line.startswith((TO_DO, DONE))],
        created=kept["created"],
        pinned=kept.get("pinned", False),
        archived=kept.get("archived", False),
        typed=kept["text"],
    )


def collect(context: Context) -> NotesData:
    """The notes written here."""
    return notes_data(context, map(_note, context.received.get("notes", [])), writable=True)


def test(context: Context) -> str:
    """Whether notes can be written, and how many there are."""
    count = len(context.received.get("notes", []))
    if count:
        return f"{counted(count, 'note écrite', 'notes écrites')} ici."
    return "Tout est prêt. Enregistre, puis écris ta première note dans l'écran « Notes »."
