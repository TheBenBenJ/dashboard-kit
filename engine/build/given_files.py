"""The files of the drives plugged in around this program, as the blocks of the Fichiers tab.

Run inside dashboard-kit, the person chooses their drives there. What it read of them (names, places, days, never a
content) takes the place of the folder of the server and of Google Drive; a file opens at the address given with it.
"""

from __future__ import annotations

import datetime
from collections import defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from build.context import TITLES
from build.files import DRIVE_LOGO, format_file_size, parse_file_stem
from core.models import FileCard, FileFolder, FilesBlock, Theme

FILES = "files"  # the kind of data, for `core/given.py`
PINNED_MAX = 8  # the files with a star, as sheets of paper at the top
NO_FOLDER = "Sans dossier"
IMAGES = frozenset({".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".svg", ".tif", ".tiff", ".bmp"})
# The site that edits a document, and the picture of its product.
PRODUCTS = {
    "docs.google.com": "docs_2020q4",
    "sheets.google.com": "sheets_2020q4",
    "slides.google.com": "slides_2020q4",
    "forms.google.com": "forms_2020q4",
}


@dataclass(frozen=True, slots=True)
class GivenFile:
    """One file: `folder` is its place from the top of the drive, « / » between the folders."""

    name: str
    folder: str
    modified: datetime.datetime
    size: int | None
    link: str
    product: str
    is_starred: bool

    @classmethod
    def from_given(cls, told: dict[str, Any]) -> GivenFile:
        """Read one line of `files.json`."""
        return cls(
            name=told["name"],
            folder=told["folder"],
            modified=datetime.datetime.fromisoformat(told["modified"]).astimezone(),
            size=told["size"],
            link=told["link"],
            product=told["product"],
            is_starred=told["starred"],
        )

    @property
    def top(self) -> str:
        """The folder of the first level, "" out of any."""
        return self.folder.partition("/")[0]

    def to_card(self) -> FileCard:
        """The line of the page."""
        date_name, issuer, title = parse_file_stem(self.name if self.product else PurePosixPath(self.name).stem)
        product = PRODUCTS.get(self.product)
        return FileCard(
            name=self.name,
            title=title,
            issuer=issuer,
            date_from_name=date_name,
            path_label=self.folder.replace("/", " › "),
            url=self.link,
            file_type="image" if PurePosixPath(self.name).suffix.lower() in IMAGES else "autre",
            size_label="" if self.size is None else format_file_size(self.size),
            modified_iso=self.modified.date().isoformat(),
            moment=self.modified.isoformat(),
            folder=self.top,
            brand_icon=DRIVE_LOGO.format(product) if product else None,
        )


def _folders(files: list[GivenFile]) -> list[FileFolder]:
    """The folders of the first level by name, the newest file first; what is out of any folder comes last."""
    found: defaultdict[str, list[FileCard]] = defaultdict(list)
    for file in sorted(files, key=lambda item: item.modified, reverse=True):
        found[file.top].append(file.to_card())
    return [
        FileFolder(name=name or NO_FOLDER, recent_iso=found[name][0].modified_iso, files=found[name])
        for name in sorted(found, key=lambda name: (not name, name.casefold()))
    ]


def _named(sources: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """Each drive under a name of its own, by which the page tells them apart."""
    named: dict[str, dict[str, Any]] = {}
    for source in sources:
        name, rank = source["name"], 1
        while name in named:
            rank += 1
            name = f"{source['name']} {rank}"
        named[name] = source
    return list(named.items())


def _blocks(told: dict[str, Any]) -> list[FilesBlock]:
    """One block per drive that has files: the screen gathers them."""
    blocks = []
    for name, source in _named(told.get("sources", [])):
        files = [GivenFile.from_given(item) for item in source["files"]]
        pinned = [file.to_card().as_pinned(file.name) for file in files if file.is_starred][:PINNED_MAX]
        if files:
            blocks.append(FilesBlock(title=name, source=name, pinned=pinned, folders=_folders(files)))
    return blocks


def theme_given_files(told: dict[str, Any]) -> dict[str, Any] | None:
    """The Fichiers tab, None while no drive has a file."""
    blocks = _blocks(told)
    return Theme("papiers", TITLES.get("papiers", "Fichiers"), list(blocks)).to_dict() if blocks else None
