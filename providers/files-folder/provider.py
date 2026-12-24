"""A folder of this machine: iCloud Drive on a Mac, a drive its program keeps here, or any other.

iCloud Drive opens to no other program than those of Apple: its folder on a Mac is the only way that does not ask for
the password of the Apple account.
"""

import logging
import os
import sys
from collections import deque
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from kit.contract import Context, Found, ProviderError
from kit.files import Download, described, files_data, is_hidden, own_link, stamp
from kit.shapes import File, FilesData

ENTRIES_READ = 200_000
# Where each program keeps its folder, from the home folder of the person.
PLACES = {
    "icloud": ("Library/Mobile Documents/com~apple~CloudDocs",),
    "onedrive": ("Library/CloudStorage/OneDrive*", "OneDrive"),
    "dropbox": ("Library/CloudStorage/Dropbox*", "Dropbox"),
    "nextcloud": ("Library/CloudStorage/Nextcloud*", "Nextcloud"),
}
# Folders that are one thing for the person, or that a tool fills.
SEALED = (".app", ".photoslibrary", ".bundle", ".framework", ".musiclibrary", ".tvlibrary")
FILLED_BY_TOOLS = {"node_modules", "__pycache__", "$RECYCLE.BIN", "System Volume Information"}
AWAY = ".icloud"  # « .Facture.pdf.icloud »: before macOS 14, a file of iCloud that is not on this Mac
NOT_HERE = "ce fichier est dans le nuage, pas sur cette machine : ouvre-le une fois depuis son dossier"
GONE = "ce fichier n'est plus à cet endroit : il a été déplacé ou supprimé"
LOG = logging.getLogger(__name__)


def _known(service: str) -> Path | None:
    """The folder of a program, when this machine has it."""
    found = (path for pattern in PLACES.get(service, ()) for path in sorted(Path.home().glob(pattern)))
    return next((path for path in found if path.is_dir()), None)


def _root(context: Context) -> Path:
    service = context.text("service")
    if service in PLACES:
        root = _known(service)
        if root is None:
            raise ProviderError("ce dossier n'est pas sur la machine où tourne ton Dashboard")
        return root
    root = Path(context.text("path")).expanduser()
    if not root.is_dir():
        raise ProviderError("ce dossier n'existe pas sur la machine où tourne ton Dashboard")
    return root


def _refused() -> ProviderError:
    if sys.platform != "darwin":
        return ProviderError("ton Dashboard n'a pas le droit de lire ce dossier")
    program = Path(sys.executable).resolve()
    return ProviderError(
        "macOS protège ce dossier. Ouvre « Réglages Système », « Confidentialité et sécurité », "
        f"« Accès complet au disque », ajoute {program}, puis réessaie"
    )


def _scan(folder: Path, is_root: bool) -> list[os.DirEntry[str]]:
    """What a folder holds; one that cannot be read is left out, unless it is the one chosen."""
    try:
        with os.scandir(folder) as found:
            return list(found)
    except OSError as error:
        if is_root:
            raise _refused() from error
        LOG.warning("folder left out: %s", error.strerror)
        return []


def _shown_name(name: str) -> str:
    """The name of a file for the person; empty when it is not one of theirs."""
    if name.startswith(".") and name.endswith(AWAY):
        return name[1 : -len(AWAY)]
    return "" if is_hidden(name) else name


def _is_open(entry: os.DirEntry[str], is_top: bool) -> bool:
    """Whether to look into a folder. At the top, a link counts: iCloud Drive has some to the desktop."""
    is_theirs = not entry.name.startswith(".") and entry.name not in FILLED_BY_TOOLS
    return is_theirs and not entry.name.lower().endswith(SEALED) and entry.is_dir(follow_symlinks=is_top)


def _file(context: Context, entry: os.DirEntry[str], place: str, name: str) -> File:
    facts, ident = entry.stat(follow_symlinks=False), f"{place}/{entry.name}".lstrip("/")
    is_here = name == entry.name
    return File(
        id=ident,
        name=name,
        modified=stamp(datetime.fromtimestamp(facts.st_mtime, UTC)),
        folder=place,
        size=facts.st_size if is_here else None,
        link=own_link(context, ident),
    )


def _walk(context: Context, root: Path) -> Iterator[File]:
    """Every file, the first levels first: a huge folder is cut at its deepest."""
    folders, read = deque([(root, "")]), 0
    while folders and read < ENTRIES_READ:
        folder, place = folders.popleft()
        for entry in _scan(folder, folder == root):
            read += 1
            name = _shown_name(entry.name)
            try:
                if _is_open(entry, is_top=not place):
                    folders.append((folder / entry.name, f"{place}/{entry.name}".lstrip("/")))
                elif name and entry.is_file(follow_symlinks=False):
                    yield _file(context, entry, place, name)
            except OSError as error:  # it was moved meanwhile
                LOG.debug("file left out: %s", error)


def collect(context: Context) -> FilesData:
    """The files changed last, each in its folder."""
    return files_data(context, _walk(context, _root(context)))


def download(context: Context, ident: str) -> Download:
    """A file of the folder, never one that a link takes from elsewhere."""
    path = _root(context) / ident
    if path.name.startswith(".") and path.name.endswith(AWAY):
        raise ProviderError(NOT_HERE)
    try:
        if ".." in Path(ident).parts or path.is_symlink():
            raise ProviderError("ce fichier n'est pas dans le dossier choisi")
        content = path.open("rb")
        content.peek(1)  # a file kept in the cloud only is refused at its first byte, not when it is opened
    except FileNotFoundError as error:
        raise ProviderError(GONE) from error
    except PermissionError as error:
        raise _refused() from error
    except OSError as error:
        raise ProviderError(NOT_HERE) from error
    return Download(content, path.stat().st_size)


def available(context: Context) -> Found | None:
    """The folder of a program this machine has; any other one is for the person to write."""
    root = _known(context.text("service"))
    return Found(str(root), "Dossier de cette machine") if root else None


def test(context: Context) -> str:
    """Count what is found."""
    return described(collect(context))
