

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

APP_SUPPORT = Path.home() / "Library" / "Application Support"
APPS_FOLDER = APP_SUPPORT / "Dashboard perso"
LEGACY_APPS_FOLDER = APP_SUPPORT / "brief-perso"
FINDER_FILES = frozenset({".DS_Store"})

LOGGER = logging.getLogger(__name__)


def app_path(name: str, folder: Path = APPS_FOLDER) -> Path:
    """The helper app (or file) `name` in the Dashboard's folder."""
    return folder / name


def adopt_legacy_apps(legacy: Path = LEGACY_APPS_FOLDER, folder: Path = APPS_FOLDER) -> list[str]:
    """Move what the former folder holds into the Dashboard's one and drop the former folder once empty."""
    if not legacy.is_dir():
        return []
    folder.mkdir(parents=True, exist_ok=True)
    moved = []
    for entry in sorted(legacy.iterdir()):
        target = folder / entry.name
        with contextlib.suppress(FileNotFoundError):
            if not target.exists():
                entry.rename(target)
                moved.append(entry.name)
            elif entry.name in FINDER_FILES:
                entry.unlink()
            else:
                LOGGER.warning("%s kept in %s: %s already exists", entry.name, legacy, target)
    with contextlib.suppress(FileNotFoundError):
        if not any(legacy.iterdir()):
            legacy.rmdir()
    return moved
