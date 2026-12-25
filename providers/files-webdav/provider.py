"""The files of a WebDAV server: Nextcloud, which knows how to give the last ones, kDrive, a NAS…"""

import logging
import re
import urllib.parse
import xml.etree.ElementTree as ET
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from xml.sax.saxutils import escape

from kit.contract import Context, ProviderError
from kit.files import FILES_KEPT, Download, files_data, is_hidden, own_link, stamp
from kit.http import HttpFailure, Request, basic_auth, host_of, opened, send
from kit.naming import free
from kit.shapes import File, FilesData
from kit.wording import counted

SENDING_SECONDS = 120  # a big file on a slow line
FOLDERS_READ = 300  # one request each, for a server that cannot give the last files by itself
REFUSED = (401, 403)
MISSING, ALREADY_THERE = 404, 405  # the latter answers a folder made twice
NEXTCLOUD = re.compile(r"^(?P<site>.*)/remote\.php/dav(?P<scope>/files/[^/]+.*)/$")
DAV, OWNCLOUD = "{DAV:}", "{http://owncloud.org/ns}"
PROPERTIES = "<d:getlastmodified/><d:getcontentlength/><d:resourcetype/><oc:fileid/><oc:favorite/>"
LOG = logging.getLogger(__name__)
NAMESPACES = 'xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"'
LISTING = f"<d:propfind {NAMESPACES}><d:prop>{PROPERTIES}</d:prop></d:propfind>"
LAST_FILES = (
    f"<d:searchrequest {NAMESPACES}><d:basicsearch><d:select><d:prop>{PROPERTIES}</d:prop></d:select>"
    "<d:from><d:scope><d:href>{scope}</d:href><d:depth>infinity</d:depth></d:scope></d:from>"
    "<d:where><d:not><d:is-collection/></d:not></d:where>"
    "<d:orderby><d:order><d:prop><d:getlastmodified/></d:prop><d:descending/></d:order></d:orderby>"
    "<d:limit><d:nresults>{count}</d:nresults></d:limit></d:basicsearch></d:searchrequest>"
)


class _Refused(ProviderError):
    """The account may not read this folder."""


@dataclass(frozen=True, slots=True)
class _Item:
    """One line of a listing; `path` starts at the folder chosen by the person."""

    path: str
    is_folder: bool
    modified: str
    size: int | None
    number: str
    starred: bool


class _Drive:
    """The requests of a WebDAV server, with the credentials of the account."""

    def __init__(self, context: Context) -> None:
        self.base = context.text("url").rstrip("/") + "/"
        nextcloud = NEXTCLOUD.match(self.base)
        self.site, self._scope = nextcloud.group("site", "scope") if nextcloud else ("", "")
        self._top = urllib.parse.unquote(urllib.parse.urlsplit(self.base).path)
        self._headers = {
            "Authorization": basic_auth(context.text("user"), context.text("password").strip()),
            "Content-Type": "application/xml; charset=utf-8",
        }

    def address(self, path: str) -> str:
        """The address of something in the chosen folder."""
        return self.base + urllib.parse.quote(path)

    def open(self, path: str) -> Download:
        """The content of a file."""
        headers = {"Authorization": self._headers["Authorization"]}
        return Download(opened(Request(self.address(path), headers=headers)))

    def ask(self, method: str, url: str, body: str, depth: str) -> list[_Item]:
        """Send one request and read the lines of its answer."""
        request = Request(url, method, {**self._headers, "Depth": depth}, body.encode())
        try:
            root = ET.fromstring(send(request))
        except HttpFailure as error:
            if error.status not in REFUSED:
                raise
            text = f"{host_of(url)} refuse l'identifiant ou le mot de passe (mot de passe d'application ?)"
            raise _Refused(text) from error
        except ET.ParseError as error:
            raise ProviderError("cette adresse ne répond pas comme un serveur WebDAV") from error
        found = [self._item(line) for line in root.iter(f"{DAV}response")]
        return [item for item in found if item and not is_hidden(item.path)]

    def _item(self, line: ET.Element) -> _Item | None:
        """One line, None for the chosen folder itself and for what is out of it."""
        path = urllib.parse.unquote(urllib.parse.urlsplit(line.findtext(f"{DAV}href", "").strip()).path)
        inside = path.removeprefix(self._top).strip("/")
        date = line.findtext(f".//{DAV}getlastmodified")
        if not path.startswith(self._top) or not inside:
            return None
        size = line.findtext(f".//{DAV}getcontentlength") or ""
        return _Item(
            path=inside,
            is_folder=line.find(f".//{DAV}resourcetype/{DAV}collection") is not None,
            modified=stamp(parsedate_to_datetime(date)) if date else "",
            size=int(size) if size.isdecimal() else None,
            number=line.findtext(f".//{OWNCLOUD}fileid") or "",
            starred=line.findtext(f".//{OWNCLOUD}favorite") == "1",
        )

    def listing(self, path: str = "") -> list[_Item]:
        """What one folder holds."""
        address = self.address(f"{path}/") if path else self.base
        return [item for item in self.ask("PROPFIND", address, LISTING, "1") if item.path != path]

    def _readable(self, path: str) -> list[_Item]:
        """What a folder holds, nothing when it is closed to this account; the chosen one has to open."""
        try:
            return self.listing(path)
        except _Refused:
            if not path:
                raise
            LOG.info("a folder of the server is closed to this account")
            return []

    def last_files(self) -> list[_Item] | None:
        """The files changed last, None when the server cannot say it."""
        if not self._scope:
            return None
        question = LAST_FILES.format(scope=escape(urllib.parse.unquote(self._scope)), count=FILES_KEPT + 1)
        try:
            return self.ask("SEARCH", f"{self.site}/remote.php/dav/", question, "0")
        except HttpFailure:  # an older server, or one that only looks like it
            return None

    def inside(self, path: str) -> list[_Item]:
        """What a folder holds, nothing when it does not exist."""
        try:
            return self.listing(path)
        except HttpFailure as error:
            if error.status != MISSING:
                raise
            return []

    def make(self, path: str) -> None:
        """Make a folder and those above it."""
        levels = path.split("/") if path else []
        for depth in range(1, len(levels) + 1):
            try:
                self.do("MKCOL", "/".join(levels[:depth]) + "/")
            except HttpFailure as error:
                if error.status != ALREADY_THERE:
                    raise

    def do(self, method: str, path: str, body: bytes | None = None, **headers: str) -> None:
        """Change something. The server itself refuses to write over what is there."""
        named = {name.replace("_", "-"): value for name, value in headers.items()}
        credentials = {"Authorization": self._headers["Authorization"]}
        send(Request(self.address(path), method, {**credentials, **named}, body, SENDING_SECONDS))

    def free_place(self, folder: str, name: str) -> str:
        """Where to put a file in a folder, made when it is missing, without taking the place of another."""
        self.make(folder)
        taken = (item.path.rpartition("/")[2] for item in self.inside(folder))
        return f"{folder}/{free(name, taken)}".lstrip("/")

    def walk(self) -> Iterator[_Item]:
        """Every file, the first levels first: a huge drive is cut at its deepest."""
        folders, read = deque([""]), 0
        while folders and read < FOLDERS_READ:
            read += 1
            for item in self._readable(folders.popleft()):
                if item.is_folder:
                    folders.append(item.path)
                yield item


def _file(context: Context, item: _Item, site: str) -> File:
    folder, _, name = item.path.rpartition("/")
    page = f"{site}/index.php/f/{item.number}" if site and item.number else own_link(context, item.path)
    return File(item.path, name, item.modified, folder, item.size, page, starred=item.starred)


def collect(context: Context) -> FilesData:
    """The files changed last, each in its folder."""
    drive = _Drive(context)
    last = drive.last_files()
    items = drive.walk() if last is None else last
    files = (_file(context, item, drive.site) for item in items if not item.is_folder and item.modified)
    return files_data(context, files)


def download(context: Context, ident: str) -> Download:
    """A file of a server that has no page to show it."""
    return _Drive(context).open(ident)


def folder_files(context: Context, folder: str) -> list[File]:
    """The files right inside a folder, those of its own folders left out; none when it does not exist."""
    drive = _Drive(context)
    return [_file(context, item, drive.site) for item in drive.inside(folder.strip("/")) if not item.is_folder]


def save_file(context: Context, folder: str, name: str, content: bytes) -> None:
    """Send a new file, under a name that is free."""
    drive = _Drive(context)
    drive.do("PUT", drive.free_place(folder.strip("/"), name), content, If_None_Match="*")


def move_file(context: Context, file: File, folder: str) -> None:
    """Put a file in another folder, under its name or one that is free."""
    drive = _Drive(context)
    target = drive.address(drive.free_place(folder.strip("/"), file.name))
    drive.do("MOVE", file.id, Destination=target, Overwrite="F")


def test(context: Context) -> str:
    """Open the folder chosen and count what it holds at once."""
    items = _Drive(context).listing()
    folders = sum(1 for item in items if item.is_folder)
    files = counted(len(items) - folders, "fichier", "fichiers")
    return f"L'accès fonctionne : {counted(folders, 'dossier', 'dossiers')} et {files} au premier niveau."
