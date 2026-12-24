"""« Fichiers »: the last files of each drive, in the folders of its first level."""

from __future__ import annotations

import unicodedata
from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import Any

from kit.page.blocks import Point, Reading, Wire
from kit.page.french import SPACE
from kit.wording import counted

NO_FOLDER = "Sans dossier"
HOME_ROWS = 3
PINNED = 8
WEEK = timedelta(days=7)
KIB, MIB, GIB = 1024, 1024**2, 1024**3
IMAGES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".svg", ".tif", ".tiff", ".bmp"}
Data = dict[str, Any]


def weight(size: int | None) -> str:
    """« 12 Ko », « 3,4 Mo »; nothing for a document that has no weight of its own."""
    if size is None:
        return ""
    if size < MIB:
        return f"{max(1, round(size / KIB))}{SPACE}Ko" if size else f"0{SPACE}Ko"
    value, unit = (size / MIB, "Mo") if size < GIB else (size / GIB, "Go")
    return f"{value:.1f}{SPACE}{unit}".replace(".", ",")


def _line(file: Data, now: datetime) -> Wire:
    moment = datetime.fromisoformat(file["modified"]).astimezone(now.tzinfo)
    return {
        "nom": file["name"],
        "chemin": file["folder"].replace("/", " › "),
        "lien": file["link"],
        "type": "image" if PurePosixPath(file["name"]).suffix.lower() in IMAGES else "autre",
        "taille": weight(file["size"]),
        "marque": file["product"],
        "modifie": f"{moment.date()}",
        "moment": file["modified"],
    }


def _named(sources: list[Data]) -> list[tuple[str, Data]]:
    """Each source under a name of its own: the page tells them apart by it."""
    names: list[str] = []
    for source in sources:
        wanted, rank = source["name"], 2
        while wanted in names:
            wanted, rank = f"{source['name']} {rank}", rank + 1
        names.append(wanted)
    return list(zip(names, sources, strict=True))


def _in_order(name: str) -> tuple[bool, str]:
    """By letter whatever its accent; what is out of any folder comes last."""
    return not name, unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()


def _folders(files: list[Data], now: datetime) -> list[Wire]:
    """The folders of the first level, by name."""
    found: dict[str, list[Wire]] = {}
    for file in files:
        found.setdefault(file["folder"].partition("/")[0], []).append(_line(file, now))
    return [
        {"nom": name or NO_FOLDER, "nb": len(found[name]), "fichiers": found[name]}
        for name in sorted(found, key=_in_order)
    ]


def files_blocks(sources: list[Data], now: datetime) -> list[Wire]:
    """One block per source that has files; the screen gathers them."""
    return [
        {
            "type": "papiers",
            "source": name,
            "titre": name,
            "epingles": [{**_line(file, now), "libelle": file["name"]} for file in source["files"] if file["starred"]][
                :PINNED
            ],
            "dossiers": _folders(source["files"], now),
        }
        for name, source in _named(sources)
        if source["files"]
    ]


def files_summary(sources: list[Data], now: datetime) -> Wire:
    """What the home page says about the files."""
    files = sorted((file for source in sources for file in source["files"]), key=lambda file: file["modified"])[::-1]
    recent = sum(1 for file in files if datetime.fromisoformat(file["modified"]) >= now - WEEK)
    changed = f"{counted(recent, 'fichier modifié', 'fichiers modifiés')} cette semaine"
    points = [Point(file["name"], file["folder"].partition("/")[0]) for file in files[:HOME_ROWS]]
    title = changed if recent else "Tes derniers fichiers"
    return Reading(title, points, eyebrow="Tes fichiers", hidden=True).to_dict()
