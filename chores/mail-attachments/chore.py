"""Saves the documents attached to the mails in a folder. What is kept is the mark of each, so that none comes back."""

import hashlib
from collections import defaultdict
from datetime import datetime

from kit.chores import Change, Job
from kit.naming import clean, clean_file, clean_folder, extension
from kit.shapes import Attachment
from kit.wording import counted

DAYS = 30
FILES_AT_ONCE = 40  # in one pass: the rest waits for the next one
SENDER_CHARS = 40
MARKS_KEPT = 5000
MAX_SIZE = 25_000_000
MIN_PICTURE, MIN_SHOWN = 100_000, 1_000_000  # below, a picture is a logo or the end of a signature
DOCUMENTS = frozenset(
    ".pdf .doc .docx .odt .rtf .xls .xlsx .ods .csv .ppt .pptx .odp .pages .numbers .txt .md .epub".split()
)
PICTURES = frozenset(".jpg .jpeg .png .heic .heif .tif .tiff .webp".split())


def _is_wanted(item: Attachment, kinds: list[str]) -> bool:
    """Whether the person would call it a document or a photo they received."""
    kind = extension(item.name)
    if kind in DOCUMENTS:
        return "documents" in kinds and item.size <= MAX_SIZE
    least = MIN_SHOWN if item.is_shown else MIN_PICTURE
    return kind in PICTURES and "pictures" in kinds and least <= item.size <= MAX_SIZE


def _folder(job: Job, item: Attachment, moment: datetime) -> str:
    """Where a file goes."""
    by = job.text("by")
    level = {"year": f"{moment:%Y}", "month": f"{moment:%Y/%m}", "sender": clean(item.sender, SENDER_CHARS)}.get(by, "")
    return "/".join(filter(None, (clean_folder(job.text("folder")), level)))


def plan(job: Job) -> list[Change]:
    """The files that would be saved in each folder."""
    kinds = job.settings["kinds"]
    saved = set(job.memory.get("saved", []))
    found = job.services["mail"].ask("attached", job.number("days", DAYS))
    wanted = [item for item in found if item.mark not in saved and _is_wanted(item, kinds)][:FILES_AT_ONCE]
    folders: defaultdict[str, list[tuple[Attachment, str]]] = defaultdict(list)
    for item in wanted:
        moment = datetime.fromisoformat(item.received) if item.received else job.now
        name = clean_file(f"{moment:%Y-%m-%d} {clean(item.sender, SENDER_CHARS)} - {item.name}")
        folders[_folder(job, item, moment)].append((item, name))
    return [
        Change(
            folder or job.services["files"].name,
            counted(len(some), "document enregistré", "documents enregistrés"),
            tuple(name for _, name in some),
            {"folder": folder, "files": [(item.id, item.mark, name) for item, name in some]},
        )
        for folder, some in sorted(folders.items())
    ]


def apply(job: Job, change: Change) -> None:
    """Save the files of one folder. The same document, sent twice or forwarded, is saved once."""
    for ident, mark, name in change.details["files"]:
        content = job.services["mail"].ask("attachment", ident)
        seal = hashlib.sha256(content).hexdigest()[:16]
        if content and seal not in job.memory.get("contents", []):
            job.services["files"].ask("save_file", change.details["folder"], name, content)
            job.memory["contents"] = [*job.memory.get("contents", []), seal][-MARKS_KEPT:]
        job.memory["saved"] = [*job.memory.get("saved", []), mark][-MARKS_KEPT:]
