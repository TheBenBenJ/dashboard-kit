"""The notes of the Notes application of a Nextcloud."""

from typing import Any

from kit.contract import Context, ProviderError
from kit.http import HttpFailure, Request, basic_auth, send_json
from kit.notes import described, from_markdown, moment, notes_data, without_title
from kit.shapes import Note, NotesData

REFUSED, ABSENT = (401, 403), 404
REASONS = {
    **dict.fromkeys(REFUSED, "Nextcloud refuse l'identifiant ou le mot de passe (mot de passe d'application ?)"),
    ABSENT: "l'application « Notes » n'est pas installée dans ce Nextcloud, ou l'adresse n'est pas la bonne",
}


def _site(context: Context) -> str:
    """The address of the Nextcloud, even when it was copied from one of its pages."""
    return context.text("url").partition("/index.php")[0].partition("/apps/")[0].rstrip("/")


def _note(item: dict[str, Any], site: str) -> Note:
    body = from_markdown(item["content"])
    return Note(
        id=str(item["id"]),
        title=item["title"],
        modified=moment(item["modified"]),
        text=without_title(body.text, item["title"]),
        items=body.items,
        links=body.links,
        folder=item["category"],
        link=f"{site}/index.php/apps/notes/note/{item['id']}",
        pinned=item["favorite"],
    )


def collect(context: Context) -> NotesData:
    """Every note, each in its category."""
    site = _site(context)
    headers = {
        "Authorization": basic_auth(context.text("user"), context.text("password")),
        "Accept": "application/json",
    }
    try:
        found = send_json(Request(f"{site}/index.php/apps/notes/api/v1/notes", headers=headers))
    except HttpFailure as error:
        if error.status in REASONS:
            raise ProviderError(REASONS[error.status]) from error
        raise
    return notes_data(context, (_note(item, site) for item in found if not item.get("error")))


def test(context: Context) -> str:
    """Count what is found."""
    return described(collect(context))
