#!/usr/bin/env python3
"""Problems block of the admin mode's Notifications screen: what the home server's problem watch found wrong."""

from __future__ import annotations

import dataclasses
import json
import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.follow_ups import ID_PREFIX as FOLLOW_UP_PREFIX
from core.paths import store_path

LIST = Path(os.environ.get("DASHBOARD_PROBLEMS") or store_path("problems.json"))
SEEN = LIST.with_name("problems-seen.json")
SECONDS_PER_DAY = 86400
IGNORE_SECONDS = 7 * SECONDS_PER_DAY
KEEP_ACKS_SECONDS = 30 * SECONDS_PER_DAY
KEEP_DONE_SECONDS = 365 * SECONDS_PER_DAY
STALE_SECONDS = 30 * 60
MAX_FILE_BYTES = 4_000_000
MAX_RESOLVED_SHOWN = 30
ACKS_FILE_MODE = 0o600
ACTIONS = ("vu", "ignorer", "rouvrir")
SOURCE_FIELDS = (
    "id",
    "family",
    "family_label",
    "title",
    "since",
    "since_text",
    "todo",
    "detail",
    "where",
    "where_label",
    "source",
    "monitor",
    "opened",
    "link",
)
RESOLVED_FIELDS = ("id", "family", "family_label", "title", "since", "cleared")

Acks = dict[str, dict[str, Any]]

_lock = threading.Lock()


@dataclass(slots=True)
class OpenProblem:


    id: Any
    family: Any
    family_label: Any
    title: Any
    since: Any
    since_text: Any
    todo: Any
    detail: Any
    where: Any
    where_label: Any
    source: Any
    monitor: Any
    opened: Any
    link: Any
    seen: int | None
    until: int | None
    new: bool


def available() -> bool:
    """True once the watch has written its list here."""
    return LIST.is_file()


def _read(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    """A JSON file of the same type as `default`; the default when it is missing, damaged, too big or another type."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return default
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def _acks() -> Acks:

    acks = _read(SEEN, {}).get("acks")
    if not isinstance(acks, dict):
        return {}
    return {key: value for key, value in acks.items() if isinstance(key, str) and isinstance(value, dict)}


def _num(value: Any) -> int | None:
    """An epoch kept as an integer; anything that is not a number (a boolean included) is nothing."""
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _pick(source: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    """The listed fields of `source`, a missing one being None (the page reads every key)."""
    return {field: source.get(field) for field in fields}


def _open_problem(raw: dict[str, Any], acks: Acks, now: int) -> OpenProblem:

    answer_given = acks.get(raw.get("id")) or {}
    until = _num(answer_given.get("until"))
    seen = _num(answer_given.get("seen"))
    opened = _num(raw.get("opened")) or 0
    seen_since_opened = seen if seen and seen >= opened else None
    still_ignored = until if until and until > now else None
    return OpenProblem(
        **_pick(raw, SOURCE_FIELDS),
        seen=seen_since_opened,
        until=still_ignored,
        new=not seen_since_opened and not still_ignored,
    )


def _is_follow_up(problem_id: Any) -> bool:
    """A dated follow-up: shown in the home « Rappels » card, never among the problems."""
    return str(problem_id or "").startswith(FOLLOW_UP_PREFIX)


def _resolved(document: dict[str, Any]) -> list[dict[str, Any]]:
    """The problems cleared recently (a number is needed for the clearing time), the first ones only."""
    return [
        _pick(raw, RESOLVED_FIELDS)
        for raw in document.get("resolved") or []
        if isinstance(raw, dict) and isinstance(raw.get("cleared"), (int, float)) and not _is_follow_up(raw.get("id"))
    ][:MAX_RESOLVED_SHOWN]


def state() -> dict[str, Any]:
    """What GET /problemes serves."""
    document = _read(LIST, {})
    if not document:
        return {"available": False}
    now = int(time.time())
    with _lock:
        acks = _acks()
    raw_open = document.get("open") or []
    problems = [
        _open_problem(raw, acks, now)
        for raw in raw_open
        if isinstance(raw, dict) and isinstance(raw.get("id"), str) and not _is_follow_up(raw["id"])
    ]
    shown = [problem for problem in problems if not problem.until]
    epoch = _num(document.get("epoch"))
    return {
        "available": True,
        "now": now,
        "time": epoch,
        "stale": bool(epoch and now - epoch > STALE_SECONDS),
        "host": document.get("host"),
        "server": document.get("server") if isinstance(document.get("server"), dict) else {},
        "checks": document.get("checks") if isinstance(document.get("checks"), dict) else {},
        "open": [dataclasses.asdict(problem) for problem in shown],
        "ignored": [dataclasses.asdict(problem) for problem in problems if problem.until],
        "resolved": _resolved(document),
        "counts": {
            "open": len(shown),
            "new": sum(1 for problem in shown if problem.new),
            "ignored": len(problems) - len(shown),
        },
    }


def count() -> int:

    current = state()
    return current["counts"]["new"] if current.get("available") else 0


def _check_answer(problem_id: Any, action: str, known: set[Any]) -> None:
    """ValueError: an unknown action or problem."""
    if action not in ACTIONS:
        raise ValueError("action inconnue")
    if not isinstance(problem_id, str) or not (problem_id in known or (action == "rouvrir" and problem_id in _acks())):
        raise ValueError("problème inconnu ou déjà réglé")


def _apply_answer(acks: Acks, problem_id: str, action: str, now: int) -> None:

    if action == "rouvrir":
        acks.pop(problem_id, None)
    elif action == "vu":
        acks[problem_id] = {"seen": now}
    else:
        acks[problem_id] = {"seen": now, "until": now + IGNORE_SECONDS}


def _prune_acks(acks: Acks, current: set[Any], now: int) -> Acks:
    """Keep the answers about problems still there, and the recent ones (a done follow-up for a year)."""
    return {
        key: value
        for key, value in acks.items()
        if key in current
        or now - (_num(value.get("done")) or _num(value.get("seen")) or 0)
        < (KEEP_DONE_SECONDS if value.get("done") else KEEP_ACKS_SECONDS)
    }


def _write_acks(acks: Acks, now: int) -> None:
    """Replace problems-seen.json atomically (a private temporary file, then a rename): the watch reads it."""
    temporary = SEEN.with_name("." + SEEN.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, ACKS_FILE_MODE)
    with os.fdopen(descriptor, "w", encoding="utf-8") as acks_file:
        json.dump({"acks": acks, "time": now}, acks_file, ensure_ascii=False, indent=1)
    os.replace(temporary, SEEN)


def done_follow_ups() -> dict[str, int]:
    """When each ticked follow-up was done, keyed by its id."""
    with _lock:
        acks = _acks()
    return {key: done for key, value in acks.items() if _is_follow_up(key) and (done := _num(value.get("done")))}


def mark_follow_up(follow_up_id: str, done: bool) -> None:
    """Tick (or untick) a dated follow-up, for good."""
    now = int(time.time())
    with _lock:
        acks = _acks()
        if done:
            acks[follow_up_id] = {"seen": now, "done": now}
        else:
            acks.pop(follow_up_id, None)
        _write_acks(acks, now)


def answer(pid: Any, action: str) -> dict[str, Any]:
    """« Vu », « Ignorer 7 jours » or « Rouvrir » on one problem; returns the new state."""
    document = _read(LIST, {})
    known = {
        raw.get("id")
        for raw in document.get("open") or []
        if isinstance(raw, dict) and not _is_follow_up(raw.get("id"))
    }
    _check_answer(pid, action, known)
    now = int(time.time())
    with _lock:
        acks = _acks()
        _apply_answer(acks, pid, action, now)
        current = known | set(document.get("pending") or {})
        _write_acks(_prune_acks(acks, current, now), now)
    return state()


def _write_line(stream: Any, text: str) -> None:
    stream.write(text + "\n")


def main(argv: list[str]) -> int:
    """The command line (its output is its interface): the state, an answer, or the usage on stderr (exit 2)."""
    if len(argv) == 2 and argv[0] in ACTIONS:
        _write_line(sys.stdout, json.dumps(answer(argv[1], argv[0]), ensure_ascii=False, indent=1))
        return 0
    if argv:
        _write_line(sys.stderr, "\n".join(str(__doc__).strip().splitlines()[-2:]))
        return 2
    _write_line(sys.stdout, json.dumps(state(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
