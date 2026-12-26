"""Atomic writes of the Dashboard's data files: a reader never sees half a file, a crash never leaves one.

`Path.write_text` empties the file, then writes it. A reader in another thread or process (the page server, a
collector, the build) can read it empty or cut, and a process killed in between (a deployment restarts the server,
a refresh step reaching its timeout) leaves it so. Several readers then fall back to an empty default, and the next
write saves that empty default over the whole store. Here the text goes to a unique temporary file in the same
folder, is flushed to disk, gets the permissions of the file it replaces, and is renamed over it in one step
(`os.replace`).

The folder itself is not synced: this protects the content of a file, not the survival of the very last write
through a power cut.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

NEW_FILE_MODE = 0o600  # a store that does not exist yet is private: most of them hold personal data
PERMISSION_BITS = 0o7777  # the permission bits of st_mode, the file type bits left out

__all__ = ["NEW_FILE_MODE", "write_json_atomic", "write_text_atomic"]


def _permissions_for(target: Path, mode: int | None) -> int:
    """Permission bits of the new file: `mode` when given, else those of the file replaced, else NEW_FILE_MODE.

    An explicit `mode` wins over the existing file's so that a private store stays private even if someone made it
    readable (traitements.json is forced to 0600 on every write). Without it the file keeps its own mode, which is
    what `write_text` did by rewriting the same inode. A new file is created 0600 instead of following the umask
    (0644 on the server): the stores hold personal data.
    """
    if mode is not None:
        return mode
    try:
        return target.stat().st_mode & PERMISSION_BITS
    except FileNotFoundError:
        return NEW_FILE_MODE


def write_text_atomic(path: Path, text: str, *, mode: int | None = None) -> None:
    """Replace `path` by `text` (UTF-8) in one step, so readers see the old content or the new one, never a mix.

    `mode`: see `_permissions_for`. A symbolic link is followed, as `write_text` does: its target is replaced. The
    file gets the owner of the writing process, and its folder must be writable. On any error, the temporary file
    is removed, `path` is left as it was, and the error is raised again.
    """
    target = Path(os.path.realpath(path))
    permissions = _permissions_for(target, mode)
    descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    replaced = False
    try:
        with open(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fchmod(stream.fileno(), permissions)
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        replaced = True
    finally:
        if not replaced:
            Path(temporary).unlink(missing_ok=True)


def write_json_atomic(
    path: Path, data: object, *, indent: int | None = None, trailing_newline: bool = False, mode: int | None = None
) -> None:
    """Write `data` as JSON (accents kept) through `write_text_atomic`; the text is exactly what `json.dumps` gives.

    `indent` and `trailing_newline` reproduce the format a store already has, so switching a writer to this
    function leaves its file byte-identical.
    """
    text = json.dumps(data, ensure_ascii=False, indent=indent)
    write_text_atomic(path, text + "\n" if trailing_newline else text, mode=mode)
