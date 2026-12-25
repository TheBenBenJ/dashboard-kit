"""The files of a Dropbox, by name only: the access asked never opens what they contain. A chore may add some."""

import json
from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime
from typing import Any
from urllib.parse import quote

from kit.contract import Context, ProviderError
from kit.files import described, files_data, stamp
from kit.http import HttpFailure, Request, send_json
from kit.shapes import File, FilesData

API = "https://api.dropboxapi.com/2/files/list_folder"
MOVE = "https://api.dropboxapi.com/2/files/move_v2"
UPLOAD = "https://content.dropboxapi.com/2/files/upload"
SENDING_SECONDS = 120  # a big file on a slow line
PAGE = "https://www.dropbox.com/home"
PAGE_SIZE, PAGES_READ = 2000, 50
NO_RIGHT, NOT_THERE = "missing_scope", "not_found"
READ, WRITE = "files.metadata.read", "files.content.write"


def _ask(context: Context, address: str, question: dict[str, Any], right: str = READ) -> dict[str, Any]:
    kind = {"Content-Type": "application/json"}
    return _send(context, Request(address, "POST", kind, json.dumps(question).encode()), right)


def _send(context: Context, request: Request, right: str) -> dict[str, Any]:
    if context.access_token is None:
        raise ProviderError("appuie d'abord sur « Autoriser »")
    headers = {**request.headers, "Authorization": f"Bearer {context.access_token()}"}
    try:
        answer: dict[str, Any] = send_json(replace(request, headers=headers))
    except HttpFailure as error:
        if NO_RIGHT in error.body:
            text = f"coche « {right} » dans « Permissions », « Submit », puis autorise à nouveau"
            raise ProviderError(text) from error
        raise
    return answer


def _entries(context: Context, path: str = "", *, recursive: bool = True) -> Iterator[dict[str, Any]]:
    """Everything in the Dropbox, or in one of its folders: the service gives no order."""
    answer = _ask(context, API, {"path": path, "recursive": recursive, "limit": PAGE_SIZE})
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


def _path(folder: str, name: str = "") -> str:
    """A place as Dropbox writes it; its top is an empty text."""
    return "".join(f"/{level}" for level in (*folder.split("/"), name) if level)


def folder_files(context: Context, folder: str) -> list[File]:
    """The files right inside a folder, those of its own folders left out; none when it does not exist."""
    try:
        return [_file(entry) for entry in _entries(context, _path(folder), recursive=False) if entry[".tag"] == "file"]
    except HttpFailure as error:
        if NOT_THERE not in error.body:
            raise
        return []


def save_file(context: Context, folder: str, name: str, content: bytes) -> None:
    """Send a new file: its folder is made and a free name found by Dropbox."""
    place = {"path": _path(folder, name), "mode": "add", "autorename": True, "mute": True}
    headers = {"Content-Type": "application/octet-stream", "Dropbox-API-Arg": json.dumps(place)}  # ASCII only
    _send(context, Request(UPLOAD, "POST", headers, content, SENDING_SECONDS), WRITE)


def move_file(context: Context, file: File, folder: str) -> None:
    """Put a file in another folder, under its name or one that is free."""
    _ask(context, MOVE, {"from_path": file.id, "to_path": _path(folder, file.name), "autorename": True}, WRITE)


def test(context: Context) -> str:
    """Count what is found."""
    return described(collect(context))
