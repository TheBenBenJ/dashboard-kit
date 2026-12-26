"""Google Drive and local iCloud files index builders."""

from __future__ import annotations

import datetime
import json
import re
import subprocess
import sys
import time
import unicodedata
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from build.context import CONFIG, INCIDENTS, TITLES
from core.documents_index import INDEX_FILE, document_url, read_documents_index
from core.models import FileCard, FileFolder, FilesBlock, Theme
from core.paths import cache_path, documents_root

BYTES_PER_KIB = 1024
BYTES_PER_MIB = 1024 * 1024
XATTR_TIMEOUT_S = 5
DRIVE_PAGE_SIZE = 1000
SECONDS_PER_MINUTE = 60

# Product-specific icons so Docs, Sheets, and Slides are distinguishable.
DRIVE_LOGO = "https://www.gstatic.com/images/branding/product/2x/{}_48dp.png"

DRIVE_TYPES = {
    ".gdoc": ("Google Docs", "docs_2020q4", "https://docs.google.com/document/d/{}/edit"),
    ".gsheet": ("Google Sheets", "sheets_2020q4", "https://docs.google.com/spreadsheets/d/{}/edit"),
    ".gslides": ("Google Slides", "slides_2020q4", "https://docs.google.com/presentation/d/{}/edit"),
    ".gscript": ("Apps Script", "apps_script", "https://drive.google.com/open?id={}"),
}

DRIVE_MIME = {
    "application/vnd.google-apps.document": ".gdoc",
    "application/vnd.google-apps.spreadsheet": ".gsheet",
    "application/vnd.google-apps.presentation": ".gslides",
    "application/vnd.google-apps.script": ".gscript",
}

FILES_INDEX_PATH = cache_path(INDEX_FILE)


def parse_file_stem(stem: str) -> tuple[str | None, str, str]:
    """Parse 'YYYY-MM-DD Issuer - Subject' convention into (date, issuer, title)."""
    match = re.match(r"(\d{4}-\d{2}(?:-\d{2})?) (?:(.+?) - )?(.+)$", stem)
    return (match.group(1), match.group(2) or "", match.group(3)) if match else (None, "", stem)


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _strip_numeric_prefix(name: str) -> str:
    return re.sub(r"^\d{2} ", "", name)


def format_file_size(size_bytes: int) -> str:
    """« 12 Ko », « 3,4 Mo »."""
    if size_bytes < BYTES_PER_MIB:
        return f"{size_bytes / BYTES_PER_KIB:.0f} Ko"
    return f"{size_bytes / BYTES_PER_MIB:.1f} Mo".replace(".", ",")


def _drive_card_from_api(item: dict[str, Any], path_parts: list[str]) -> FileCard:
    is_google = item["mimeType"].startswith("application/vnd.google-apps.")
    name = item["name"] if is_google else Path(item["name"]).stem
    ext_key = DRIVE_MIME.get(item["mimeType"]) or ("" if is_google else Path(item["name"]).suffix.lower())
    label, logo, link_tpl = DRIVE_TYPES.get(
        ext_key, ("Google Drive", "drive_2020q4", "https://drive.google.com/open?id={}")
    )
    date_name, issuer, title = parse_file_stem(name)
    return FileCard(
        name=name,
        title=title,
        issuer=issuer,
        date_from_name=date_name,
        path_label=" › ".join(path_parts),
        url=link_tpl.format(item["id"]),
        file_type="autre",
        brand_icon=DRIVE_LOGO.format(logo),
        size_label=label,
        modified_iso=datetime.datetime.fromisoformat(item["modifiedTime"]).astimezone().date().isoformat(),
    )


def _drive_card_from_xattr(path: Path, folder: Path) -> FileCard | None:
    ident = subprocess.run(
        ["/usr/bin/xattr", "-p", "com.google.drivefs.item-id#S", str(path)],
        capture_output=True,
        text=True,
        timeout=XATTR_TIMEOUT_S,
    ).stdout.strip()
    if not ident:
        return None
    label, logo, link_tpl = DRIVE_TYPES.get(
        path.suffix.lower(), ("Google Drive", "drive_2020q4", "https://drive.google.com/open?id={}")
    )
    stem = _nfc(path.stem)
    date_name, issuer, title = parse_file_stem(stem)
    return FileCard(
        name=stem,
        title=title,
        issuer=issuer,
        date_from_name=date_name,
        path_label=_nfc(" › ".join(path.relative_to(folder).parts[:-1])),
        url=link_tpl.format(ident),
        file_type="autre",
        brand_icon=DRIVE_LOGO.format(logo),
        size_label=label,
        modified_iso=datetime.date.fromtimestamp(path.stat().st_mtime).isoformat(),
    )


def _icloud_card(path: Path, root: Path) -> FileCard:
    st = path.stat()
    rel = path.relative_to(root).as_posix()
    ext = path.suffix.lower().lstrip(".")
    name = path.stem if ext == "pdf" else path.name
    date_name, issuer, title = parse_file_stem(path.stem)
    folder = rel.split("/")[0] if "/" in rel else ""
    file_type = "pdf" if ext == "pdf" else "image" if ext in ("jpg", "jpeg", "png", "heic", "webp") else "autre"
    return FileCard(
        name=name,
        title=title,
        issuer=issuer,
        date_from_name=date_name,
        folder=_strip_numeric_prefix(folder),
        path_label=" › ".join(_strip_numeric_prefix(part) for part in rel.split("/")[:-1]),
        url=document_url(rel),
        file_type=file_type,
        size_label=format_file_size(st.st_size),
        modified_iso=datetime.date.fromtimestamp(st.st_mtime).isoformat(),
        mtime=st.st_mtime,
    )


def list_drive_via_api(excluded: set[str]) -> list[tuple[str, list[FileCard]]]:
    """List Google Drive folders and file metadata via Google Drive API (server mode without Drive for desktop)."""
    from core import google_api as google

    root_id = google.call("https://www.googleapis.com/drive/v3/files/root", fields="id")["id"]
    all_items: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        res = google.call(
            "https://www.googleapis.com/drive/v3/files",
            q="trashed = false",
            pageSize=DRIVE_PAGE_SIZE,
            fields="nextPageToken,files(id,name,mimeType,modifiedTime,parents)",
            **({"pageToken": page_token} if page_token else {}),
        )
        all_items += res.get("files", [])
        page_token = res.get("nextPageToken")
        if not page_token:
            break

    children: dict[str, list[dict[str, Any]]] = {}
    folder_mime = "application/vnd.google-apps.folder"
    for item in all_items:
        for parent in item.get("parents") or []:
            children.setdefault(parent, []).append(item)

    def walk(ident: str, path_parts: list[str]) -> Iterator[tuple[dict[str, Any], list[str]]]:
        """Yield every file under a Drive folder with its path, skipping shortcuts and dot files."""
        for item in children.get(ident, []):
            if item["mimeType"] == folder_mime:
                yield from walk(item["id"], path_parts + [item["name"]])
            elif item["mimeType"] != "application/vnd.google-apps.shortcut" and not item["name"].startswith("."):
                yield item, path_parts

    top_folders = sorted(
        (
            item
            for item in children.get(root_id, [])
            if item["mimeType"] == folder_mime and not item["name"].startswith(".") and item["name"] not in excluded
        ),
        key=lambda item: item["name"],
    )
    return [
        (folder["name"], [_drive_card_from_api(item, parts) for item, parts in walk(folder["id"], [])])
        for folder in top_folders
    ]


def build_drive_block(cfg: dict[str, Any]) -> dict[str, Any] | None:
    """Build Google Drive block for the Fichiers tab (local xattr on macOS, API on Linux server)."""
    excluded = set(cfg.get("dossiers_exclus", []))
    folders: list[FileFolder] = []
    try:
        if sys.platform == "darwin":
            root = Path(cfg["racine"]).expanduser()
            scanned: list[tuple[str, list[FileCard | None]]] = [
                (
                    directory.name,
                    [
                        _drive_card_from_xattr(path, directory)
                        for path in directory.rglob("*")
                        if path.is_file() and not path.name.startswith(".")
                    ],
                )
                for directory in sorted(
                    entry
                    for entry in root.iterdir()
                    if entry.is_dir() and not entry.name.startswith(".") and _nfc(entry.name) not in excluded
                )
            ]
        else:
            scanned = list_drive_via_api(excluded)
        for name, cards in scanned:
            files = sorted(
                (card for card in cards if card is not None),
                key=lambda card: (card.date_from_name or card.modified_iso, card.name),
                reverse=True,
            )
            if files:
                folders.append(
                    FileFolder(
                        name=_strip_numeric_prefix(_nfc(name)),
                        recent_iso=max(card.modified_iso for card in files),
                        files=files,
                    )
                )
    except (OSError, subprocess.SubprocessError, RuntimeError, KeyError, ValueError) as exc:
        INCIDENTS.append(("papiers", f"Google Drive non lu : {exc}"))
        return None
    if not folders:
        return None

    all_files = [card for folder in folders for card in folder.files]
    pinned: list[FileCard] = []
    for pin in cfg.get("epingles", []):
        found = next((card for card in all_files if pin["motif"].lower() in card.name.lower()), None)
        if found:
            pinned.append(found.as_pinned(pin["libelle"]))
    return FilesBlock(title="Google Drive", source="drive", pinned=pinned, folders=folders).to_dict()


def theme_files(index_path: Path | None = None) -> dict[str, Any] | None:
    """Return the Fichiers tab, using papiers-index.json when configured and fresh, or when the folder is away."""
    target_index = index_path if index_path is not None else FILES_INDEX_PATH
    cfg = CONFIG.get("papiers") or {}
    minutes = cfg.get("index_minutes") or 0
    index = read_documents_index(cfg, target_index) if minutes else None
    is_fresh = index is not None and time.time() - index.read_at < minutes * SECONDS_PER_MINUTE
    if index and is_fresh and "--forcer" not in sys.argv:
        return index.theme
    theme = scan_files_theme()
    if theme is None and index:
        INCIDENTS.append(("papiers", "Dossier des documents illisible : la dernière liste reste affichée"))
        return index.theme
    if minutes and theme:
        target_index.parent.mkdir(parents=True, exist_ok=True)
        tmp = target_index.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"t": time.time(), "reglages": cfg, "theme": theme}, ensure_ascii=False), encoding="utf-8"
        )
        tmp.replace(target_index)
    return theme


def _match_icloud_pin(pin: dict[str, Any], all_files: list[FileCard]) -> FileCard | None:
    if pin.get("fichier"):
        target_url = document_url(pin["fichier"])
        return next((card for card in all_files if card.url == target_url), None)
    if pin.get("motif"):
        needle = pin["motif"].lower()
        candidates = [card for card in all_files if needle in card.name.lower()]
        if not candidates:
            return None

        def sort_key(card: FileCard) -> tuple[str, float]:
            """Prefer the newest dated file name, then the most recently modified."""
            match = re.match(r"\d{4}-\d{2}(-\d{2})?", card.name)
            return (match.group(0) if match else "", card.mtime)

        return max(candidates, key=sort_key)
    return None


def _scan_icloud_folders(
    root: Path, allowed_exts: set[str], excluded: set[str]
) -> tuple[list[FileCard], list[FileFolder]]:
    """List the files of every top-level folder (most recent first), skipping hidden and excluded folders."""
    all_files: list[FileCard] = []
    folders: list[FileFolder] = []
    for directory in sorted(
        entry
        for entry in root.iterdir()
        if entry.is_dir() and not entry.name.startswith(".") and entry.name not in excluded
    ):
        files = sorted(
            (
                _icloud_card(path, root)
                for path in directory.rglob("*")
                if path.is_file() and not path.name.startswith(".") and path.suffix.lower().lstrip(".") in allowed_exts
            ),
            key=lambda card: (card.date_from_name or card.modified_iso, card.mtime),
            reverse=True,
        )
        if not files:
            continue
        all_files.extend(files)
        folders.append(
            FileFolder(
                name=_strip_numeric_prefix(directory.name),
                recent_iso=files[0].modified_iso,
                files=files,
            )
        )
    return all_files, folders


def scan_files_theme() -> dict[str, Any] | None:
    """Scan iCloud Drive and Google Drive documents to build the Fichiers tab."""
    cfg = CONFIG.get("papiers")
    if not cfg:
        return None
    root = documents_root(cfg)
    if root is None or not root.is_dir():
        return None
    allowed_exts = {ext.lower() for ext in cfg.get("extensions", ["pdf"])}
    all_files, folders = _scan_icloud_folders(root, allowed_exts, set(cfg.get("dossiers_exclus", [])))

    pinned: list[FileCard] = []
    for pin in cfg.get("epingles", []):
        found = _match_icloud_pin(pin, all_files)
        if found:
            pinned.append(found.as_pinned(pin["libelle"]))

    count = len(all_files)
    blocks: list[Any] = [
        FilesBlock(
            title="iCloud Drive",
            pinned=pinned,
            folders=folders,
            note=(
                f"{count} fichiers dans iCloud Drive, lus sur place par le serveur local. "
                "Rien n'est copié ni envoyé ailleurs ; l'accès passe par le Mac ou Tailscale."
            ),
        )
    ]
    summary = f"{count} fichiers dans iCloud"
    drive_block = build_drive_block(cfg["drive"]) if cfg.get("drive") else None
    if drive_block:
        blocks.append(drive_block)
        summary += f", {sum(folder['nb'] for folder in drive_block['dossiers'])} documents dans Google Drive"
    return Theme(
        id="papiers",
        title=TITLES.get("papiers", "Fichiers"),
        summary=summary + ".",
        blocks=blocks,
    ).to_dict()
