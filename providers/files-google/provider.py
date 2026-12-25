"""The files of a Google Drive, by name only: the access asked never opens what they contain.

To save a file, one more access is asked. It only reaches the folders and the files this dashboard made itself.
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any

from kit.contract import Context, ProviderError
from kit.files import described, files_data, stamp
from kit.google import Content, ask, tell
from kit.http import web_link
from kit.shapes import File, FilesData

API = "https://www.googleapis.com/drive/v3/files"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart"
API_NAME = "Google Drive API"
PAGE_SIZE = 1000
FOLDER_PAGES = 20
KIND = "application/vnd.google-apps."
FOLDERS = f"trashed = false and mimeType = '{KIND}folder'"
FILES = f"trashed = false and mimeType != '{KIND}folder' and mimeType != '{KIND}shortcut'"
SHARED = "Partagés avec moi"
EDITORS = {
    "document": "docs.google.com",
    "spreadsheet": "sheets.google.com",
    "presentation": "slides.google.com",
    "form": "forms.google.com",
}
Item = dict[str, Any]


def _pages(context: Context, fields: str, **query: object) -> Iterator[list[Item]]:
    """The items of a list, page after page."""
    token = ""
    while True:
        more = {"pageToken": token} if token else {}
        wanted = f"nextPageToken,files({fields})"
        page = ask(context, API, API_NAME, pageSize=PAGE_SIZE, fields=wanted, **query, **more)
        yield page.get("files", [])
        token = page.get("nextPageToken", "")
        if not token:
            return


class _Tree:
    """Where each folder is. One whose top is not this Drive was shared by someone."""

    def __init__(self, context: Context) -> None:
        self._root = str(ask(context, f"{API}/root", API_NAME, fields="id")["id"])
        self._folders: dict[str, Item] = {}
        for _, page in zip(range(FOLDER_PAGES), _pages(context, "id,name,parents", q=FOLDERS), strict=False):
            self._folders.update({item["id"]: item for item in page})

    def place(self, item: Item) -> str:
        """The folders of a file, from the top."""
        names: list[str] = []
        parent, met = self._parent(item), set[str]()
        while parent in self._folders and parent not in met:
            met.add(parent)
            names.insert(0, self._folders[parent]["name"].replace("/", "-"))
            parent = self._parent(self._folders[parent])
        return "/".join(names if parent == self._root else [SHARED, *names])

    @staticmethod
    def _parent(item: Item) -> str:
        return str(next(iter(item.get("parents") or []), ""))


def _file(item: Item, place: str) -> File:
    return File(
        id=item["id"],
        name=item["name"],
        modified=stamp(datetime.fromisoformat(item["modifiedTime"])),
        folder=place,
        size=int(item["size"]) if item.get("size") else None,
        link=web_link(item.get("webViewLink")),
        product=EDITORS.get(item["mimeType"].removeprefix(KIND), ""),
        starred=item.get("starred") is True,
    )


def collect(context: Context) -> FilesData:
    """The files changed last, each in its folder."""
    tree = _Tree(context)
    fields = "id,name,mimeType,modifiedTime,size,parents,webViewLink,starred"
    pages = _pages(context, fields, q=FILES, orderBy="modifiedTime desc")
    return files_data(context, (_file(item, tree.place(item)) for page in pages for item in page), newest_first=True)


def _own_folder(context: Context, path: str) -> str:
    """The id of a folder this dashboard made, made now when it is missing; « root » for the top of the Drive."""
    parent = "root"
    for name in filter(None, path.split("/")):
        escaped = name.replace("\\", "\\\\").replace("'", "\\'")
        query = f"{FOLDERS} and name = '{escaped}' and '{parent}' in parents"
        found = ask(context, API, API_NAME, q=query, fields="files(id,isAppAuthorized)").get("files", [])
        mine = next((item["id"] for item in found if item.get("isAppAuthorized")), "")
        if found and not mine:
            raise ProviderError(
                f"« {name} » existe déjà dans ton Drive, et Google n'ouvre à ton Dashboard que les dossiers qu'il a "
                "faits : choisis un autre nom"
            )
        facts = {"name": name, "mimeType": f"{KIND}folder", "parents": [parent]}
        parent = str(mine or tell(context, API, API_NAME, Content.facts(facts))["id"])
    return parent


def save_file(context: Context, folder: str, name: str, content: bytes) -> None:
    """Send a new file. Google keeps two files of the same name side by side: nothing is written over."""
    facts = {"name": name, "parents": [_own_folder(context, folder)]}
    tell(context, UPLOAD, API_NAME, Content.file(facts, content))


def test(context: Context) -> str:
    """Count what is found."""
    return described(collect(context))
