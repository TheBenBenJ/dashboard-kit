"""Keeps the documents a person imported, as they were: a record can always be checked against its paper."""

from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

from kit.contract import ProviderError
from kit.files import Download
from kit.papers import suffix
from kit.shapes import Paper
from kit.store import PRIVATE_DIR, Store

FOLDER = "papers"
PAPERS_PATH = "/papers/"
NAME_CHARS = 120
PRIVATE_FILE = 0o600
ID_BYTES = 6
PLAIN_SUFFIX = re.compile(r"\.[a-z0-9]{1,5}")


def tidy(name: str) -> str:
    """The name of a document, without the folder some browsers put before it."""
    return " ".join(re.split(r"[/\\]", name)[-1].split())[-NAME_CHARS:] or "document"


class Shelf:
    """The documents of each list, in a folder of their own that only the owner of the program reads.

    `kit/connections.py` erases that folder with the list.
    """

    def __init__(self, store: Store) -> None:
        self._folder = store.folder / FOLDER

    def keep(self, ident: str, paper: Paper) -> str:
        """Keep a document of a list; returns the name it is asked by."""
        place = self._folder / ident
        for folder in (self._folder, place):
            folder.mkdir(mode=PRIVATE_DIR, exist_ok=True)
        ending = suffix(paper.name)
        name = f"{secrets.token_hex(ID_BYTES)}{ending if PLAIN_SUFFIX.fullmatch(ending) else ''}"
        with open(os.open(place / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE), "wb") as file:
            file.write(paper.content)
        return name

    def path(self, ident: str, name: str) -> Path:
        """Where a document is; `name` is one that `keep` gave."""
        return self._folder / ident / name

    def open(self, ident: str, name: str) -> Download:
        """The content of a document."""
        try:
            content = self.path(ident, name).open("rb")
        except OSError as error:
            raise ProviderError("ce document n'est plus là") from error
        return Download(content, os.fstat(content.fileno()).st_size)

    def remove(self, ident: str, name: str) -> None:
        """Erase a document."""
        self.path(ident, name).unlink(missing_ok=True)
