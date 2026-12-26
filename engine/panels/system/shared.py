"""Registry loading and file/process helpers shared by the System tab modules."""

from __future__ import annotations

import datetime
import json
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

REGISTRY = Path(os.environ.get("HOME_SERVER_SERVICES", "/usr/local/share/home-server/services.json"))


UNIT_NAME = re.compile(r"[A-Za-z0-9@._-]{1,120}\.(service|timer)")


REPO_NAME = re.compile(r"[a-z][a-z0-9-]{0,60}")


TAIL = 262144


MOVED = {
    "/var/lib/home-server/deploy": "/var/lib/deploy",
    "/var/lib/routines/dashboard/activity.jsonl": "/var/lib/routines/dashboard/data/logs/activity.jsonl",
    "/var/lib/routines/dashboard/data/logs/activity.jsonl": "/var/lib/routines/dashboard/activity.jsonl",
}


_registry: dict[str, Any] = {"key": None, "data": None}


_parsed: dict[Any, Any] = {}


def available() -> bool:

    return REGISTRY.is_file()


def load_registry() -> dict[str, Any] | None:
    """The registry, re-read when its file changes; None when it is missing or unreadable."""
    try:
        st = REGISTRY.stat()
    except OSError:
        return None
    key = (st.st_mtime_ns, st.st_size)
    if _registry["key"] != key:
        try:
            _registry["data"] = json.loads(REGISTRY.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _registry["data"] = None
        _registry["key"] = key
    return _registry["data"]


def _run(cmd: list[str], timeout: float) -> str | None:
    """stdout of a command, or None when it is missing, fails or takes too long."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _stamp(value: str | None) -> int | None:
    """systemctl --timestamp=unix prints "@<seconds>"; anything else (empty, "n/a") means never."""
    if value and value.startswith("@"):
        try:
            return int(value[1:])
        except ValueError:
            return None
    return None


def _number(value: Any) -> int | None:
    """`int(value)`, None when it is missing or not a number."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _epoch(value: Any) -> int | None:
    """Seconds since the epoch from a number or an ISO 8601 date-time (with its offset; local time without one)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    try:
        return int(datetime.datetime.fromisoformat(str(value)).timestamp())
    except (TypeError, ValueError):
        return None


def _tail(path: str | Path, size: int = TAIL) -> str | None:
    """The last `size` bytes of a text file, from a line start; None when unreadable."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            end = f.tell()
            f.seek(max(0, end - size))
            data = f.read()
    except OSError:
        return None
    if end > size:
        data = data.partition(b"\n")[2]
    return data.decode("utf-8", errors="replace")


def _present(path: str | Path) -> str:
    """The path itself, or its former place (MOVED) while only that one exists."""
    p = str(path)
    if Path(p).exists():
        return p
    for new, old in MOVED.items():
        if p == new or p.startswith(new + "/"):
            former = old + p[len(new) :]
            if Path(former).exists():
                return former
    return p


def _parsed_once(path: str | Path, parse: Callable[[str], Any], size: int = TAIL) -> Any:
    """parse(text) of a log, kept until the file changes."""
    try:
        st = Path(path).stat()
    except OSError:
        return None
    key = (st.st_mtime_ns, st.st_size)
    hit = _parsed.get(str(path))
    if hit and hit[0] == key:
        return hit[1]
    text = _tail(path, size)
    result = parse(text) if text is not None else None
    _parsed[str(path)] = (key, result)
    return result
