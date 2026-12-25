"""Files what piles up in a folder: by kind, by month, or where an AI says from its name. Its folders stay closed."""

import hashlib
from collections import defaultdict
from datetime import datetime, timedelta

from kit.choosing import choose, drawers
from kit.chores import Change, Job
from kit.contract import ProviderError
from kit.naming import clean_folder, extension
from kit.shapes import File
from kit.wording import counted

DAYS = 7
FILES_AT_ONCE = 200  # in one pass: the rest waits for the next one
ASKED_AT_ONCE = 100
MARKS_KEPT = 5000
UNFINISHED = frozenset((".part", ".crdownload", ".download", ".partial", ".tmp", ".opdownload"))
KINDS = {
    "Documents": ".pdf .doc .docx .odt .rtf .txt .md .pages .epub .xls .xlsx .ods .csv .numbers .ppt .pptx .odp .key",
    "Images": ".jpg .jpeg .png .gif .webp .heic .heif .tif .tiff .svg .psd .raw .dng",
    "Vidéos": ".mp4 .mov .mkv .avi .webm .m4v",
    "Musique": ".mp3 .m4a .flac .wav .ogg .aac .aiff",
    "Archives": ".zip .rar .7z .tar .gz .tgz .bz2 .xz",
    "Programmes": ".dmg .pkg .exe .msi .deb .rpm .appimage .apk .iso",
}
BY_EXTENSION = {end: name for name, ends in KINDS.items() for end in ends.split()}
RULE = """Tu ranges les fichiers de quelqu'un. Pour chaque fichier, choisis le dossier où il va, d'après son seul nom.
Un nom qui ne dit pas de quoi il s'agit, comme « Document (1) » ou une suite de chiffres, ne va dans aucun dossier."""


def _mark(file: File) -> str:
    """What tells a file from the others wherever it is, without its name."""
    return hashlib.sha256(f"{file.name}:{file.size}".encode()).hexdigest()[:16]


def _waiting(job: Job) -> list[File]:
    """The files to put away. One already filed that is there again was put back by the person."""
    decided = set(job.memory.get("filed", []))
    if job.succeeded:  # its folders are the same: what the AI left alone is not asked again
        decided |= set(job.memory.get("left", []))
    limit = job.now - timedelta(days=job.number("days", DAYS))
    found = job.services["files"].ask("folder_files", clean_folder(job.text("folder")))
    ready = (file for file in found if extension(file.name) not in UNFINISHED)
    old = (file for file in ready if datetime.fromisoformat(file.modified) <= limit)
    return [file for file in sorted(old, key=lambda one: one.modified) if _mark(file) not in decided]


def _by_subject(job: Job, files: list[File]) -> dict[str, str]:
    """The folder an AI gives to each file, by id. Those it leaves alone are remembered."""
    if "ai" not in job.services:
        raise ProviderError("choisis une IA pour ranger par sujet")
    some, folders = files[:ASKED_AT_ONCE], drawers(job.text("folders"))
    chosen = choose(job.services["ai"].ask, RULE, folders, [file.name for file in some])
    left = [_mark(file) for file, name in zip(some, chosen, strict=True) if not name]
    job.memory["left"] = [*(job.memory.get("left", []) if job.succeeded else []), *left][-MARKS_KEPT:]
    return {file.id: name for file, name in zip(some, chosen, strict=True)}


def _places(job: Job, files: list[File]) -> dict[str, str]:
    """The folder of each file, by id; empty for one that stays."""
    if job.text("by") == "ai":
        return _by_subject(job, files)
    if job.text("by") == "month":
        zone = job.timezone
        return {file.id: f"{datetime.fromisoformat(file.modified).astimezone(zone):%Y-%m}" for file in files}
    return {file.id: BY_EXTENSION.get(extension(file.name), "") for file in files}


def plan(job: Job) -> list[Change]:
    """The files that would go to each folder, the fullest first."""
    files = _waiting(job)
    if not files:
        return []
    places, top = _places(job, files), clean_folder(job.text("folder"))
    folders: defaultdict[str, list[File]] = defaultdict(list)
    for file in [file for file in files if places.get(file.id)][:FILES_AT_ONCE]:
        folders[clean_folder(f"{top}/{places[file.id]}")].append(file)
    return [
        Change(
            folder,
            counted(len(some), "fichier rangé", "fichiers rangés"),
            tuple(file.name for file in some),
            {"files": some},
        )
        for folder, some in sorted(folders.items(), key=lambda item: -len(item[1]))
    ]


def apply(job: Job, change: Change) -> None:
    """Move the files of one folder."""
    for file in change.details["files"]:
        job.services["files"].ask("move_file", file, change.target)
        job.memory["filed"] = [*job.memory.get("filed", []), _mark(file)][-MARKS_KEPT:]
