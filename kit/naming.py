"""The names of files: what every disk accepts, and one that is still free. Nothing is ever written over another."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from pathlib import PurePosixPath

STEM_CHARS = 120
FORBIDDEN = set('/\\:*?"<>|')
UNNAMED = "Sans nom"


def extension(name: str) -> str:
    """The end of a name that says its kind, in small letters: « .pdf »."""
    return PurePosixPath(name).suffix.lower()


def clean(text: str, limit: int = STEM_CHARS) -> str:
    """A text that can be a name on any disk, cut at a word when it is too long."""
    letters = (
        " " if letter in FORBIDDEN or unicodedata.category(letter)[0] == "C" else letter
        for letter in unicodedata.normalize("NFC", text)
    )
    name = re.sub(r"\s+", " ", "".join(letters)).strip(" .")
    if len(name) > limit:
        name = name[:limit].rpartition(" ")[0] or name[:limit]
    return name.rstrip(" .,;-")


def clean_file(name: str) -> str:
    """The name of a file that any disk accepts, with its extension."""
    end = extension(name)
    return f"{clean(name[: len(name) - len(end)]) or UNNAMED}{end}"


def clean_folder(path: str) -> str:
    """The place of a folder, each level cleaned; « .. » leads nowhere."""
    return "/".join(filter(None, (clean(level) for level in path.split("/"))))


def free(name: str, taken: Iterable[str]) -> str:
    """The name, else « name (2) », « name (3) »… Many disks take « A.pdf » and « a.pdf » for the same file."""
    known = {unicodedata.normalize("NFC", item).casefold() for item in taken}
    end = extension(name)
    stem, found, rank = name[: len(name) - len(end)], name, 1
    while unicodedata.normalize("NFC", found).casefold() in known:
        rank += 1
        found = f"{stem} ({rank}){end}"
    return found
