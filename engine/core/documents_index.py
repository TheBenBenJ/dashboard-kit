"""The last reading of the owner's documents, for when their folder cannot be read.

The folder can be away for a while: a disk that is not mounted, an account that has no access to it yet. The page then
keeps the list it had (the Fichiers screen, the papers of the car) instead of losing a whole screen. The list is what
`build/files.py` saved with the settings it was made with: other settings, other list.
"""

from __future__ import annotations

import json
import unicodedata
import urllib.parse
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from core.paths import cache_path

INDEX_FILE = "papiers-index.json"
DOCUMENTS_ROUTE = "/documents/"


def document_url(relative: str) -> str:
    """The address that serves a document, from its place in the folder."""
    return DOCUMENTS_ROUTE + urllib.parse.quote(relative)


def _one_spelling(text: str) -> str:
    """The same name written one way: a disk may keep « é » as two characters where the settings have one."""
    return unicodedata.normalize("NFC", text)


@dataclass(frozen=True, slots=True)
class DocumentsIndex:
    """What the Fichiers screen showed at the last reading (`theme`), and when (seconds since the epoch)."""

    read_at: float
    theme: dict[str, Any]

    def documents(self) -> list[PurePosixPath]:
        """The documents this program serves, by their place in the folder; those opened at Google are not."""
        return [
            PurePosixPath(urllib.parse.unquote(card["lien"].removeprefix(DOCUMENTS_ROUTE)))
            for block in self.theme.get("blocs") or []
            for folder in block.get("dossiers") or []
            for card in folder.get("fichiers") or []
            if card["lien"].startswith(DOCUMENTS_ROUTE)
        ]

    def documents_in(self, folder: str) -> list[PurePosixPath]:
        """The documents of a folder, spelled as on the disk: their address has to find the file."""
        wanted = _one_spelling(folder)
        return [
            document
            for document in self.documents()
            if PurePosixPath(_one_spelling(str(document))).is_relative_to(wanted)
        ]


def read_documents_index(settings: dict[str, Any], path: Path | None = None) -> DocumentsIndex | None:
    """The index made with these settings (`papiers`), None when there is none or when it is damaged."""
    try:
        saved = json.loads((path or cache_path(INDEX_FILE)).read_text(encoding="utf-8"))
        if saved["reglages"] != settings:
            return None
        return DocumentsIndex(read_at=float(saved["t"]), theme=dict(saved["theme"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None  # never read yet: the caller reads the folder
