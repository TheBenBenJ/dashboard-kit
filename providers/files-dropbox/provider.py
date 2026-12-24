"""The files of a Dropbox, by name only: the access asked never opens what they contain."""

import json
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from urllib.parse import quote

from kit.contract import Context, ProviderError
from kit.files import described, files_data, stamp
from kit.http import HttpFailure, Request, send_json
from kit.shapes import File, FilesData

API = "https://api.dropboxapi.com/2/files/list_folder"
PAGE = "https://www.dropbox.com/home"
PAGE_SIZE, PAGES_READ = 2000, 50
NO_RIGHT = "missing_scope"


def _ask(context: Context, address: str, question: dict[str, Any]) -> dict[str, Any]:
    if context.access_token is None:
        raise ProviderError("appuie d'abord sur « Autoriser »")
    headers = {"Authorization": f"Bearer {context.access_token()}", "Content-Type": "application/json"}
    try:
        answer: dict[str, Any] = send_json(Request(address, "POST", headers, json.dumps(question).encode()))
    except HttpFailure as error:
        if NO_RIGHT in error.body:
            text = "coche « files.metadata.read » dans « Permissions », « Submit », puis autorise à nouveau"
            raise ProviderError(text) from error
        raise
    return answer


def _entries(context: Context) -> Iterator[dict[str, Any]]:
    """Everything in the Dropbox: the service gives no order."""
    answer = _ask(context, API, {"path": "", "recursive": True, "limit": PAGE_SIZE})
    for _ in range(PAGES_READ):
        yield from answer["entries"]
        if not answer.get("has_more"):
            return
        answer = _ask(context, f"{API}/continue", {"cursor": answer["cursor"]})


def _file(entry: dict[str, Any]) -> File:
    folder = entry["path_display"].rpartition("/")[0].strip("/")
    return File(
        id=entry["id"],
        name=entry["name"],
        modified=stamp(datetime.fromisoformat(entry["client_modified"])),
        folder=folder,
        size=entry.get("size"),
        link=f"{PAGE}/{quote(folder)}?preview={quote(entry['name'], safe='')}",
    )


def collect(context: Context) -> FilesData:
    """The files changed last, each in its folder."""
    return files_data(context, (_file(entry) for entry in _entries(context) if entry[".tag"] == "file"))


def test(context: Context) -> str:
    """Count what is found."""
    return described(collect(context))
