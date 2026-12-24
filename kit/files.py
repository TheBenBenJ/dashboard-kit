"""What the services of files share: the newest ones kept, the address that opens one here, and what is sent then."""

from __future__ import annotations

import heapq
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path, PurePosixPath
from typing import BinaryIO
from urllib.parse import quote

from kit.contract import Context, ProviderError
from kit.shapes import File, FilesData
from kit.wording import counted

FILES_KEPT = 2000  # the page holds them all, to search without waiting
FILES_PATH = "/files/"
# What a browser shows by itself. Anything else is saved: a web page of a folder would run with the rights of this one.
SHOWN = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    **dict.fromkeys((".txt", ".md", ".csv", ".log"), "text/plain; charset=utf-8"),
}


@dataclass(frozen=True, slots=True)
class Download:
    """The content of a file, read as it is sent; `size` is None when the service does not say it."""

    content: BinaryIO
    size: int | None = None


def shown_as(name: str) -> str:
    """The type under which a browser may show a file, empty when it must be saved."""
    return SHOWN.get(PurePosixPath(name).suffix.lower(), "")


def own_link(context: Context, ident: str) -> str:
    """The address of this dashboard that opens a file whose service has no page for it."""
    return f"{FILES_PATH}{context.connection}/{quote(ident)}"


def stamp(moment: datetime) -> str:
    """A moment in the one form all the services share, so that their files sort together."""
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def is_hidden(path: str) -> bool:
    """Whether a file is one that programs keep for themselves, or is in such a folder."""
    return any(part.startswith(".") for part in path.split("/"))


def files_data(context: Context, found: Iterable[File], *, newest_first: bool = False) -> FilesData:
    """The files changed last, without the folders to ignore. `newest_first`: no need to read them all to know."""
    ignored = {line.strip().strip("/").lower() for line in context.text("excluded").splitlines()} - {""}
    wanted = (file for file in found if file.folder.partition("/")[0].lower() not in ignored)
    if newest_first:
        kept = list(islice(wanted, FILES_KEPT + 1))
    else:
        kept = heapq.nlargest(FILES_KEPT + 1, wanted, key=lambda file: file.modified)
    return FilesData(context.name, kept[:FILES_KEPT], len(kept) <= FILES_KEPT)


def closed_folder() -> ProviderError:
    """Why a folder or a file of this machine cannot be read, and what to do."""
    if sys.platform != "darwin":
        return ProviderError("ton Dashboard n'a pas le droit de lire ce dossier")
    program = Path(sys.executable).resolve()
    return ProviderError(
        "macOS protège ce dossier. Ouvre « Réglages Système », « Confidentialité et sécurité », "
        f"« Accès complet au disque », ajoute {program}, puis réessaie"
    )


def described(data: FilesData) -> str:
    """What a trial answers."""
    if not data.files:
        return "L'accès fonctionne, mais aucun fichier n'a été trouvé."
    folders = {file.folder.partition("/")[0] for file in data.files} - {""}
    where = f" dans {counted(len(folders), 'dossier', 'dossiers')}" if folders else ""
    found = counted(len(data.files), "fichier", "fichiers")
    return f"{found}{where}." if data.is_complete else f"Les {found} les plus récents{where}."
