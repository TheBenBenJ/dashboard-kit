"""The folder of the Dashboard's helper apps on the Mac: `~/Library/Application Support/Dashboard perso`.

The apps compiled from `collectors/mac/*.swift` (« Dashboard perso » for the agenda, « Dashboard batteries », «
Dashboard messages ») and `battremote.dex` live there. The folder was called `brief-perso`, the project's former name;
what it holds is moved, never rebuilt: a rebuild changes an app's ad hoc signature and macOS would ask again for the
accesses already granted (Calendars, Bluetooth, Contacts, Full Disk Access), while a move keeps the signature.
"""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

APP_SUPPORT = Path.home() / "Library" / "Application Support"
APPS_FOLDER = APP_SUPPORT / "Dashboard perso"  # the name the owner sees in the Finder and in the accesses' dialog
LEGACY_APPS_FOLDER = APP_SUPPORT / "brief-perso"  # emptied into APPS_FOLDER by adopt_legacy_apps
FINDER_FILES = frozenset({".DS_Store"})  # the Finder's view settings: a former copy is dropped, never kept for them

LOGGER = logging.getLogger(__name__)


def app_path(name: str, folder: Path = APPS_FOLDER) -> Path:
    """The helper app (or file) `name` in the Dashboard's folder."""
    return folder / name


def adopt_legacy_apps(legacy: Path = LEGACY_APPS_FOLDER, folder: Path = APPS_FOLDER) -> list[str]:
    """Move what the former folder holds into the Dashboard's one and drop the former folder once empty.

    Called before an app is looked for, so that a moved app is found and never compiled again. An entry already in
    the new folder is kept and its former copy left in place (the Finder's own files excepted). Two collectors may
    run at once on the Mac (the relay and the refresh): an entry the other one moved first is simply gone. Returns the
    names moved.
    """
    if not legacy.is_dir():
        return []
    folder.mkdir(parents=True, exist_ok=True)
    moved = []
    for entry in sorted(legacy.iterdir()):
        target = folder / entry.name
        with contextlib.suppress(FileNotFoundError):  # moved or removed meanwhile by the other collector
            if not target.exists():
                entry.rename(target)
                moved.append(entry.name)
            elif entry.name in FINDER_FILES:
                entry.unlink()
            else:
                LOGGER.warning("%s kept in %s: %s already exists", entry.name, legacy, target)
    with contextlib.suppress(FileNotFoundError):  # removed meanwhile by the other collector
        if not any(legacy.iterdir()):
            legacy.rmdir()
    return moved
