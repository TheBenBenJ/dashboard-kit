"""What was answered to the problems and to the dated follow-ups: `problems-seen.json`, beside the problems' list.

The home page ticks a follow-up, the module that lists the problems marks one as seen: one file, one lock.
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from core.follow_ups import ID_PREFIX as FOLLOW_UP_PREFIX
from core.paths import store_path

LIST = Path(os.environ.get("DASHBOARD_PROBLEMS") or store_path("problems.json"))
MAX_FILE_BYTES = 4_000_000
ACKS_FILE_MODE = 0o600

Acks = dict[str, dict[str, Any]]

lock = threading.Lock()


def seen_file() -> Path:
    """Where the answers are written, beside the list."""
    return LIST.with_name("problems-seen.json")


def read_object(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    """A JSON file of the same type as `default`; the default when it is missing, damaged, too big or another type."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return default
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def read_acks() -> Acks:
    """The owner's answers, keyed by problem id; entries of another shape are ignored."""
    acks = read_object(seen_file(), {}).get("acks")
    if not isinstance(acks, dict):
        return {}
    return {key: value for key, value in acks.items() if isinstance(key, str) and isinstance(value, dict)}


def number_or_none(value: Any) -> int | None:
    """An epoch kept as an integer; anything that is not a number (a boolean included) is nothing."""
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def is_follow_up(problem_id: Any) -> bool:
    """A dated follow-up: shown in the home « Rappels » card, never among the problems."""
    return str(problem_id or "").startswith(FOLLOW_UP_PREFIX)


def write_acks(acks: Acks, now: int) -> None:
    """Replace problems-seen.json atomically (a private temporary file, then a rename): the watch reads it."""
    seen = seen_file()
    temporary = seen.with_name("." + seen.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, ACKS_FILE_MODE)
    with os.fdopen(descriptor, "w", encoding="utf-8") as acks_file:
        json.dump({"acks": acks, "time": now}, acks_file, ensure_ascii=False, indent=1)
    os.replace(temporary, seen)


def done_follow_ups() -> dict[str, int]:
    """When each ticked follow-up was done, keyed by its id."""
    with lock:
        acks = read_acks()
    ticked = {key: number_or_none(value.get("done")) for key, value in acks.items() if is_follow_up(key)}
    return {key: done for key, done in ticked.items() if done}


def mark_follow_up(follow_up_id: str, done: bool) -> None:
    """Tick (or untick) a dated follow-up, for good."""
    now = int(time.time())
    with lock:
        acks = read_acks()
        if done:
            acks[follow_up_id] = {"seen": now, "done": now}
        else:
            acks.pop(follow_up_id, None)
        write_acks(acks, now)
