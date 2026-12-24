"""The notes of Joplin, asked to the application that is open on this machine."""

from collections.abc import Iterator
from itertools import chain, islice
from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, send_json, with_query
from kit.notes import NOTES_KEPT, described, from_markdown, moment, notes_data
from kit.shapes import CheckItem, Note, NotesData

PAGE_SIZE = 100
MILLISECONDS = 1000
REFUSED = 403
FIELDS = "id,parent_id,title,body,updated_time,created_time,is_todo,todo_completed,encryption_applied"
Item = dict[str, Any]


def _ask(context: Context, path: str, **query: object) -> dict[str, Any]:
    address = with_query(f"{context.text('url').rstrip('/')}/{path}", token=context.text("token"), **query)
    try:
        answer: dict[str, Any] = send_json(Request(address))
    except HttpFailure as error:
        if error.status == REFUSED:
            raise ProviderError("Joplin refuse ce jeton : copie-le de nouveau") from error
        if error.status:
            raise
        text = "Joplin ne répond pas : ouvre-le et active son service « Web Clipper »"
        raise ProviderError(text) from error
    return answer


def _pages(context: Context, path: str, **query: object) -> Iterator[list[Item]]:
    page, has_more = 1, True
    while has_more:
        answer = _ask(context, path, limit=PAGE_SIZE, page=page, **query)
        yield answer["items"]
        page, has_more = page + 1, answer.get("has_more") is True


def _note(item: Item, notebook: str) -> Note:
    """A note; a task of Joplin is one box, with what it says under it."""
    body = from_markdown(item["body"])
    task = [CheckItem(item["title"], bool(item["todo_completed"]))] if item["is_todo"] else []
    return Note(
        id=item["id"],
        title="" if task else item["title"],
        modified=moment(item["updated_time"] / MILLISECONDS),
        text=body.text,
        items=[*task, *body.items],
        links=body.links,
        created=moment(item["created_time"] / MILLISECONDS),
        folder=notebook,
        link=f"joplin://x-callback-url/openNote?id={item['id']}",
    )


def collect(context: Context) -> NotesData:
    """The notes changed last, each in its notebook."""
    notebooks = {item["id"]: item["title"] for page in _pages(context, "folders", fields="id,title") for item in page}
    pages = _pages(context, "notes", fields=FIELDS, order_by="updated_time", order_dir="DESC")
    readable = (item for item in chain.from_iterable(pages) if not item["encryption_applied"])
    notes = (_note(item, notebooks.get(item["parent_id"], "")) for item in islice(readable, NOTES_KEPT + 1))
    return notes_data(context, notes)


def test(context: Context) -> str:
    """Count what is found."""
    return described(collect(context))
