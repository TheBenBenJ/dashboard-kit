"""Everything the dashboard keeps, in one private folder: settings, secrets, last data of each connection.

The settings (`config.json`) and the secrets (`secrets/`) are apart, so the first can be shown or shared and the
second never leaves the machine. Files are replaced in one go: a power cut leaves the old version, never half of one.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import threading
from pathlib import Path
from typing import IO, Any

try:
    import fcntl
except ImportError:  # Windows, where the dashboard runs in Docker
    fcntl = None  # type: ignore[assignment]

PRIVATE_DIR = 0o700
LOCK_FILE = ".lock"
LOG = logging.getLogger(__name__)


class StoreError(Exception):
    """A file of the data folder exists but cannot be read: it is never replaced by an empty one."""


class Guard:
    """Held while the settings are read, changed and written: by one thread, of one program.

    The page's server and `configure.py` change the same files. The same thread may take it again.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._thread = threading.RLock()
        self._depth = 0
        self._file: IO[str] | None = None

    def __enter__(self) -> None:
        self._thread.acquire()
        self._depth += 1
        if self._depth == 1 and fcntl:
            self._file = self._path.open("a", encoding="utf-8")
            fcntl.flock(self._file, fcntl.LOCK_EX)

    def __exit__(self, *_: object) -> None:
        self._depth -= 1
        if self._depth == 0 and self._file:
            self._file.close()  # which releases it
            self._file = None
        self._thread.release()


def default_folder() -> Path:
    """The data folder: `KIT_DATA`, else `data/` next to the program."""
    chosen = os.environ.get("KIT_DATA", "").strip()
    return Path(chosen).expanduser() if chosen else Path(__file__).resolve().parent.parent / "data"


class Store:
    """Reads and writes the JSON files of one data folder."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        for part in (folder, folder / "secrets", folder / "cache", folder / "received", folder / "plugins"):
            part.mkdir(parents=True, exist_ok=True)
            part.chmod(PRIVATE_DIR)
        self.guard = Guard(folder / LOCK_FILE)

    def read(self, name: str, default: Any) -> Any:
        """The content of a file, `default` when it does not exist."""
        path = self.folder / name
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except (OSError, ValueError) as error:
            raise StoreError(f"{path} is unreadable: {error}") from error

    def read_cache(self, name: str, default: Any) -> Any:
        """Like `read`, but a damaged file is only logged: the cache is rebuilt by the next collection."""
        try:
            return self.read(f"cache/{name}", default)
        except StoreError as error:
            LOG.warning("%s", error)
            return default

    def write(self, name: str, content: Any) -> None:
        """Replace a file in one go; `mkstemp` creates it readable by its owner only."""
        path = self.folder / name
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump(content, file, ensure_ascii=False, indent=1)
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise

    def delete(self, name: str) -> None:
        """Remove a file if it is there."""
        (self.folder / name).unlink(missing_ok=True)

    def delete_folder(self, name: str) -> None:
        """Remove a folder with what it holds, if it is there."""
        shutil.rmtree(self.folder / name, ignore_errors=True)
