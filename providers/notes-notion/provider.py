"""The last pages of a Notion workspace, read as Markdown with the personal token of the person."""

import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, web_link
from kit.notes import described, from_markdown, notes_data
from kit.shapes import Note, NotesData

API = "https://api.notion.com/v1"
VERSION = "2026-12-01"
PAGES_READ = 50  # one request each, and Notion takes 180 a minute
AT_ONCE = 3
REFUSED, ABSENT = 401, 404
LAST_PAGES = {
    "filter": {"property": "object", "value": "page"},
    "sort": {"timestamp": "last_edited_time", "direction": "descending"},
    "page_size": PAGES_READ,
}
Item = dict[str, Any]


def _ask(context: Context, path: str, question: Item | None = None) -> Item:
    headers = {
        "Authorization": f"Bearer {context.text('token')}",
        "Notion-Version": VERSION,
        "Content-Type": "application/json",
    }
    body = json.dumps(question).encode() if question else None
    try:
        answer: Item = send_json(Request(f"{API}/{path}", "POST" if body else "GET", headers, body))
    except HttpFailure as error:
        if error.status == REFUSED:
            raise ProviderError("Notion refuse ce jeton : il est mal copié ou il a expiré, crée-en un autre") from error
        raise
    return answer


def _title(page: Item) -> str:
    named = (value["title"] for value in page["properties"].values() if value.get("type") == "title")
    return "".join(part["plain_text"] for part in next(named, []))


def _iso(date: str) -> str:
    """« 2026-12-24T08:00:00.000Z », without the fraction."""
    return f"{date[:19]}+00:00"


def _note(context: Context, page: Item) -> Note | None:
    """A page with its text, None when it left meanwhile."""
    try:
        body = from_markdown(_ask(context, f"pages/{page['id']}/markdown")["markdown"])
    except HttpFailure as error:
        if error.status != ABSENT:
            raise
        return None
    return Note(
        id=page["id"],
        title=_title(page),
        modified=_iso(page["last_edited_time"]),
        text=body.text,
        items=body.items,
        links=body.links,
        created=_iso(page["created_time"]),
        link=web_link(page.get("url")),
    )


def collect(context: Context) -> NotesData:
    """The pages changed last."""
    pages = [page for page in _ask(context, "search", LAST_PAGES)["results"] if not page.get("in_trash")]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        notes = list(pool.map(lambda page: _note(context, page), pages))
    return notes_data(context, (note for note in notes if note))


def test(context: Context) -> str:
    """Count what is found."""
    return described(collect(context))
