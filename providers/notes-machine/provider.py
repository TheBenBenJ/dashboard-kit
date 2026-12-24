"""The notes that are on this machine: Apple's Notes on a Mac, Obsidian, an export of Google Keep, a folder of texts.

Neither Apple nor Google opens the notes of a person to another program: the application of the Mac and the export that
Google gives are the only ways that do not ask for the password of the account.
"""

import heapq
import json
import logging
import os
import subprocess
import sys
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote

from kit.contract import Context, Found, ProviderError
from kit.files import closed_folder
from kit.notes import NOTES_KEPT, TEXT_CHARS, described, from_markdown, moment, notes_data, without_title
from kit.shapes import CheckItem, Note, NoteLink, NotesData

APPLE_SECONDS = 100
APPLE = """
const notes = [];
for (const folder of Application('Notes').folders()) {
  const name = folder.name();
  if (/recently deleted|suppr/i.test(name)) continue;
  const all = folder.notes;
  const [ids, titles, texts, changed, created, locked] = [
    all.id(), all.name(), all.plaintext(), all.modificationDate(), all.creationDate(), all.passwordProtected(),
  ];
  ids.forEach((id, rank) => {
    if (locked[rank]) return;
    const [title, text] = [titles[rank], texts[rank]];
    notes.push({ id, folder: name, title, text, changed: changed[rank], created: created[rank] });
  });
}
JSON.stringify(notes);
"""
NOT_ALLOWED = "-1743"  # the code of macOS when a program may not control another one
OBSIDIAN_SETTINGS = (
    "Library/Application Support/obsidian/obsidian.json",
    ".config/obsidian/obsidian.json",
    ".var/app/md.obsidian.Obsidian/config/obsidian/obsidian.json",  # Flatpak
    "snap/obsidian/current/.config/obsidian/obsidian.json",
)
TEXTS = (".md", ".markdown", ".txt")
FILES_SEEN, FILE_BYTES = 50_000, 200_000
MICROSECONDS = 1_000_000
KEEP = "Keep"
MISSING = "ce chemin n'existe pas sur la machine où tourne ton Dashboard"
LOG = logging.getLogger(__name__)
Data = dict[str, Any]


def _apple(_: Context) -> Iterator[Note]:
    """The notes of the application of the Mac, which has those of iCloud."""
    if sys.platform != "darwin":
        raise ProviderError("l'application Notes n'existe que sur un Mac, et ton Dashboard n'y tourne pas")
    command = ["/usr/bin/osascript", "-l", "JavaScript", "-e", APPLE]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=APPLE_SECONDS, check=False)
    except subprocess.TimeoutExpired as error:
        raise ProviderError("Notes ne répond pas : ouvre l'application une fois, puis réessaie") from error
    if NOT_ALLOWED in done.stderr:
        raise ProviderError(
            "ton Mac refuse l'accès à Notes. Ouvre « Réglages Système », « Confidentialité et sécurité », "
            "« Automatisation », et active « Notes » sous le programme qui lance ce Dashboard"
        )
    if done.returncode:
        LOG.warning("Notes: %s", done.stderr.strip()[-200:])
        raise ProviderError("Notes n'a pas pu être lue : ouvre l'application une fois, puis réessaie")
    for item in json.loads(done.stdout):
        title, text = str(item["title"] or ""), str(item["text"] or "").replace("\u2028", "\n")
        yield Note(
            id=item["id"],
            title=title,
            modified=_iso(item["changed"]),
            text=without_title(text, title).strip()[:TEXT_CHARS],
            created=_iso(item["created"]),
            folder=item["folder"],
        )


def _iso(date: str) -> str:
    """« 2026-12-24T08:00:00.000Z », without the fraction."""
    return f"{date[:19]}+00:00"


@dataclass(frozen=True, slots=True)
class _Vault:
    """A folder of texts; with a name when it is one that Obsidian opens."""

    root: Path
    name: str = ""

    def link(self, place: PurePosixPath) -> str:
        """The address that opens a note in Obsidian, on any device that has the same vault."""
        file = place.with_suffix("") if place.suffix == ".md" else place
        return (
            f"obsidian://open?vault={quote(self.name, safe='')}&file={quote(str(file), safe='')}" if self.name else ""
        )

    def _left_out(self, error: OSError) -> None:
        """A folder that cannot be read is left out, unless it is the vault itself."""
        if error.filename == str(self.root):
            raise closed_folder() from error
        LOG.warning("folder left out: %s", error.strerror)

    def texts(self) -> list[tuple[float, Path]]:
        """The last texts changed: only those are opened."""
        found, seen = [], 0
        for folder, folders, names in os.walk(self.root, onerror=self._left_out):
            folders[:] = [name for name in folders if not name.startswith(".") and name != "node_modules"]
            seen += len(names)
            wanted = [Path(folder, name) for name in names if name.lower().endswith(TEXTS) and name[0] != "."]
            found += [(path.stat().st_mtime, path) for path in wanted if path.is_file() and not path.is_symlink()]
            if seen > FILES_SEEN:
                break
        return heapq.nlargest(NOTES_KEPT + 1, found)

    def bookmarks(self) -> set[str]:
        """The notes the person put in the bookmarks of Obsidian."""
        try:
            kept = json.loads((self.root / ".obsidian" / "bookmarks.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return set()
        waiting, found = [kept], set()
        while waiting:
            item = waiting.pop()
            waiting += [child for child in item.get("items") or [] if isinstance(child, dict)]
            found.add(str(item.get("path", "")))
        return found

    def notes(self) -> Iterator[Note]:
        """Each text, read as Markdown."""
        pinned = self.bookmarks()
        for changed, path in self.texts():
            try:
                with path.open("rb") as file:
                    body = from_markdown(file.read(FILE_BYTES).decode("utf-8", "replace"))
            except OSError as error:  # it was moved meanwhile, or is in the cloud only
                LOG.debug("note left out: %s", error)
                continue
            place = PurePosixPath(path.relative_to(self.root).as_posix())
            yield Note(
                id=str(place),
                title=path.stem,
                modified=moment(changed),
                text=without_title(body.text, path.stem),
                items=body.items,
                links=body.links,
                folder="" if len(place.parts) == 1 else str(place.parent),
                link=self.link(place),
                pinned=body.pinned or str(place) in pinned,
            )


def _obsidian_vault() -> _Vault | None:
    """The vault opened last, among those Obsidian knows."""
    for settings in OBSIDIAN_SETTINGS:
        try:
            vaults = json.loads((Path.home() / settings).read_text(encoding="utf-8")).get("vaults", {}).values()
        except (OSError, ValueError, AttributeError):
            continue
        for vault in sorted(vaults, key=lambda item: (item.get("open") is True, item.get("ts", 0)), reverse=True):
            root = Path(str(vault.get("path", "")))
            if root.is_dir():
                return _Vault(root, root.name)
    return None


def _obsidian(_: Context) -> Iterator[Note]:
    vault = _obsidian_vault()
    if vault is None:
        raise ProviderError("aucun coffre d'Obsidian sur la machine où tourne ton Dashboard")
    return vault.notes()


def _chosen(context: Context) -> Path:
    path = Path(context.text("path")).expanduser()
    if not path.exists():
        raise ProviderError(MISSING)
    return path


def _folder(context: Context) -> Iterator[Note]:
    root = _chosen(context)
    if not root.is_dir():
        raise ProviderError("écris le chemin d'un dossier")
    return _Vault(root, root.name if (root / ".obsidian").is_dir() else "").notes()


def _exported(path: Path) -> Iterator[Data]:
    """The notes of an export of Google, in its archive or once it is unpacked."""
    if path.is_dir():
        for file in sorted(path.rglob("*.json")):
            if file.parent.name == KEEP:
                yield json.loads(file.read_bytes())
        return
    with zipfile.ZipFile(path) as archive:
        for entry in archive.infolist():
            place = PurePosixPath(entry.filename)
            if place.suffix == ".json" and place.parent.name == KEEP and entry.file_size <= FILE_BYTES:
                yield json.loads(archive.read(entry))


def _keep_note(item: Data) -> Note:
    edited, created = (item.get(f"{key}TimestampUsec") or 0 for key in ("userEdited", "created"))
    links = [
        NoteLink(link.get("title") or link["url"], link["url"]) for link in item.get("annotations", []) if "url" in link
    ]
    labels = [label["name"] for label in item.get("labels", []) if label.get("name")]
    return Note(
        id=f"{created or edited}",
        title=item.get("title", ""),
        modified=moment(edited / MICROSECONDS),
        text=item.get("textContent", "")[:TEXT_CHARS],
        items=[CheckItem(line["text"], line.get("isChecked") is True) for line in item.get("listContent", [])],
        links=links,
        created=moment(created / MICROSECONDS) if created else "",
        folder=labels[0] if labels else "",
        pinned=item.get("isPinned") is True,
        archived=item.get("isArchived") is True,
    )


def _keep(context: Context) -> Iterator[Note]:
    try:
        exported = [item for item in _exported(_chosen(context)) if "isTrashed" in item]
    except PermissionError as error:
        raise closed_folder() from error
    except (zipfile.BadZipFile, ValueError, OSError) as error:
        raise ProviderError("ce fichier n'est pas une archive de Google Takeout") from error
    if not exported:
        raise ProviderError("aucune note de Google Keep à cet endroit : as-tu coché « Keep » dans Takeout ?")
    return (_keep_note(item) for item in exported if not item["isTrashed"])


SERVICES = {"apple": _apple, "obsidian": _obsidian, "keep": _keep, "folder": _folder}


def collect(context: Context) -> NotesData:
    """The notes changed last."""
    return notes_data(context, SERVICES[context.text("service")](context))


def available(context: Context) -> Found | None:
    """The application this machine has; a folder or an export is for the person to show."""
    service = context.text("service")
    if service == "apple" and sys.platform == "darwin":
        return Found("notes-apple", "Application de ce Mac")
    vault = _obsidian_vault() if service == "obsidian" else None
    return Found(str(vault.root), f"Coffre « {vault.name} »") if vault else None


def test(context: Context) -> str:
    """Count what is found."""
    return described(collect(context))
