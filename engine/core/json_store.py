"""Atomic writes of the Dashboard's data files: a reader never sees half a file, a crash never leaves one."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

NEW_FILE_MODE = 0o600
PERMISSION_BITS = 0o7777

__all__ = ["NEW_FILE_MODE", "write_json_atomic", "write_text_atomic"]


def _permissions_for(target: Path, mode: int | None) -> int:
    """Permission bits of the new file: `mode` when given, else those of the file replaced, else NEW_FILE_MODE."""
    if mode is not None:
        return mode
    try:
        return target.stat().st_mode & PERMISSION_BITS
    except FileNotFoundError:
        return NEW_FILE_MODE


def write_text_atomic(path: Path, text: str, *, mode: int | None = None) -> None:
    """Replace `path` by `text` (UTF-8) in one step, so readers see the old content or the new one, never a mix."""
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
    """Write `data` as JSON (accents kept) through `write_text_atomic`; the text is exactly what `json.dumps` gives."""
    text = json.dumps(data, ensure_ascii=False, indent=indent)
    write_text_atomic(path, text + "\n" if trailing_newline else text, mode=mode)
