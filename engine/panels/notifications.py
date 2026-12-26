#!/usr/bin/env python3
"""Notifications screen of the Dashboard's admin mode: which phone notification groups of the home server reach him."""

from __future__ import annotations

import dataclasses
import datetime
import json
import os
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TextIO

from core.owner import owner

OWNER_ACCOUNT = owner().account
REGISTRY = Path(os.environ.get("HOME_SERVER_NOTIFICATIONS") or "/usr/local/share/home-server/notifications.json")
FOLDER = Path(os.environ.get("NOTIFICATIONS_DIR") or "/var/lib/home-server/notifications")
SETTINGS = FOLDER / "settings.json"
JOURNAL = FOLDER / "journal.jsonl"
STATES = ("sent", "muted", "failed")
WEEK_SECONDS = 7 * 86400
RECENT_SHOWN = 200
JOURNAL_MAX_BYTES = 2_000_000
SETTINGS_MAX_BYTES = 65536
SECTION_LABEL_CHARS = 80
GROUP_LABEL_CHARS = 120
GROUP_SUMMARY_CHARS = 300
GROUP_SENDER_CHARS = 600
GROUP_WHY_CHARS = 600
EXAMPLE_TITLE_CHARS = 200
EXAMPLE_MESSAGE_CHARS = 500
EXAMPLES_PER_GROUP = 8
EVENT_TITLE_CHARS = 200
EVENT_MESSAGE_CHARS = 500
DEFAULT_SECTION = "other"
DEFAULT_PRIORITY = 3
PRIORITY_RANGE = range(1, 6)

_lock = threading.Lock()
_files: dict[Path, tuple[tuple[int, int], Any]] = {}


class Unavailable(Exception):
    ...


@dataclass(slots=True)
class Section:
    """A heading of the screen that gathers groups."""

    id: str
    label: str


@dataclass(slots=True)
class Example:
    """What a notification of a group looks like."""

    title: str
    message: str


@dataclass(slots=True)
class Group:
    """One switchable family of phone notifications, as the home server's registry declares it."""

    id: str
    section: str
    label: str
    summary: str
    sender: str
    why: str
    fixed: bool
    examples: list[Example] = field(default_factory=list)


@dataclass(slots=True)
class Registry:
    """The registry of the home server: the screen's sections and groups, in order."""

    sections: list[Section]
    groups: list[Group]


@dataclass(slots=True)
class Settings:
    """The groups switched off (settings.json) and when they were last set (epoch seconds)."""

    off: list[str]
    time: int | None


@dataclass(slots=True)
class Event:
    """One line of notifier's journal."""

    time: int
    group: str | None
    title: str
    message: str
    priority: int
    state: str


def available() -> bool:
    """True where notifier's groups are installed: the screen exists only there."""
    return REGISTRY.is_file() and os.access(REGISTRY, os.R_OK)


def writable() -> bool:
    """The settings file the installer creates for routines, which the page rewrites in place."""
    return SETTINGS.is_file() and not SETTINGS.is_symlink() and os.access(SETTINGS, os.W_OK)


def _cached(path: Path, parse: Callable[[Path], T], default: T) -> T:
    """Parse a file again only when its modification time or size changed; the default when it cannot be read."""
    try:
        stat = path.stat()
    except OSError:
        return default
    key = (stat.st_mtime_ns, stat.st_size)
    hit = _files.get(path)
    if hit and hit[0] == key:
        return hit[1]
    try:
        value = parse(path)
    except (OSError, ValueError):
        return default
    _files[path] = (key, value)
    return value


def _text(value: Any, limit: int) -> str:
    """A string cut to `limit` characters; anything else is an empty string."""
    return value[:limit] if isinstance(value, str) else ""


def _parse_examples(raw_examples: Any) -> list[Example]:
    return [
        Example(_text(raw.get("title"), EXAMPLE_TITLE_CHARS), _text(raw.get("message"), EXAMPLE_MESSAGE_CHARS))
        for raw in raw_examples or []
        if isinstance(raw, dict) and isinstance(raw.get("title"), str)
    ][:EXAMPLES_PER_GROUP]


def _parse_group(raw: dict[str, Any]) -> Group:
    return Group(
        id=raw["id"],
        section=section if isinstance(section := raw.get("section"), str) else DEFAULT_SECTION,
        label=_text(raw.get("label"), GROUP_LABEL_CHARS) or raw["id"],
        summary=_text(raw.get("summary"), GROUP_SUMMARY_CHARS),
        sender=_text(raw.get("sender"), GROUP_SENDER_CHARS),
        why=_text(raw.get("why"), GROUP_WHY_CHARS),
        fixed=raw.get("fixed") is True,
        examples=_parse_examples(raw.get("examples")),
    )


def _parse_registry(path: Path) -> Registry:
    """The registry file, cleaned: ValueError when it declares no group; sections only groups use are added."""
    data = json.loads(path.read_text(encoding="utf-8"))
    sections = [
        Section(raw["id"], _text(raw.get("label"), SECTION_LABEL_CHARS) or raw["id"])
        for raw in data.get("sections") or []
        if isinstance(raw, dict) and isinstance(raw.get("id"), str)
    ]
    groups = [
        _parse_group(raw)
        for raw in data.get("groups") or []
        if isinstance(raw, dict) and isinstance(raw.get("id"), str)
    ]
    if not groups:
        raise ValueError("no group")
    known = {section.id for section in sections}
    sections += [Section(name, name) for name in dict.fromkeys(group.section for group in groups) if name not in known]
    return Registry(sections, groups)


def _registry() -> Registry:
    registry = _cached(REGISTRY, _parse_registry, None)
    if registry is None:
        raise Unavailable("groups of notifications not installed")
    return registry


def _parse_settings(path: Path) -> Settings:
    raw = path.read_bytes()[:SETTINGS_MAX_BYTES]
    data = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    off = data.get("off") if isinstance(data, dict) else None
    return Settings(
        off=[group for group in off if isinstance(group, str)] if isinstance(off, list) else [],
        time=_epoch(data.get("time")) if isinstance(data, dict) else None,
    )


def _settings() -> Settings:
    """The groups off, as notifier reads them: anything it would not understand counts as nothing off."""
    return _cached(SETTINGS, _parse_settings, Settings([], None))


def _epoch(value: Any) -> int | None:
    """Seconds since the epoch from an ISO time with its offset; None otherwise."""
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.astimezone()
    return int(moment.timestamp())


def _parse_event(line: str) -> Event | None:
    """One journal line as an event; None for a line that is not JSON, has no time, or has an unknown state."""
    try:
        raw = json.loads(line)
    except ValueError:
        return None
    moment = _epoch(raw.get("time")) if isinstance(raw, dict) else None
    if moment is None or raw.get("state") not in STATES:
        return None
    priority = raw.get("priority")
    valid_priority = isinstance(priority, int) and not isinstance(priority, bool) and priority in PRIORITY_RANGE
    return Event(
        time=moment,
        group=raw.get("group") if isinstance(raw.get("group"), str) else None,
        title=_text(raw.get("title"), EVENT_TITLE_CHARS),
        message=_text(raw.get("message"), EVENT_MESSAGE_CHARS),
        priority=priority if valid_priority else DEFAULT_PRIORITY,
        state=raw["state"],
    )


def _parse_journal(path: Path) -> list[Event]:
    with open(path, "rb") as journal_file:
        size = journal_file.seek(0, os.SEEK_END)
        journal_file.seek(max(0, size - JOURNAL_MAX_BYTES))
        raw = journal_file.read()
    events = [_parse_event(line) for line in raw.decode("utf-8", "replace").splitlines()]
    return sorted((event for event in events if event), key=lambda event: event.time)


def _journal() -> list[Event]:
    return _cached(JOURNAL, _parse_journal, [])


def _week_and_last(events: list[Event], group_ids: list[str], now: int) -> tuple[dict, dict]:
    """Per group, the notifications of the last week by state, and the latest event (whatever its age)."""
    known = set(group_ids)
    week = {group_id: dict.fromkeys(STATES, 0) for group_id in group_ids}
    last: dict[str, Event] = {}
    for event in events:
        group_id = event.group if event.group in known else DEFAULT_SECTION
        if event.time >= now - WEEK_SECONDS and group_id in week:
            week[group_id][event.state] += 1
        last[group_id] = event
    return week, last


def _group_view(group: Group, off: set[str], week: dict, last: dict) -> dict[str, Any]:
    """A group with its switch, and (unless it is fixed) its week and its latest notification."""
    return {
        **dataclasses.asdict(group),
        "on": group.fixed or group.id not in off,
        "week": None if group.fixed else week[group.id],
        "last": None if group.fixed or group.id not in last else dataclasses.asdict(last[group.id]),
    }


def state() -> dict[str, Any]:
    """What GET /notifications serves: the groups with their switch and their week, and the latest notifications."""
    if not available():
        return {"available": False}
    with _lock:
        try:
            registry = _registry()
        except Unavailable:
            return {"available": False}
        settings = _settings()
        events = _journal()
    now = int(time.time())
    group_ids = [group.id for group in registry.groups]
    week, last = _week_and_last(events, group_ids, now)
    off = set(settings.off)
    recent = [
        dataclasses.replace(event, group=event.group if event.group in group_ids else DEFAULT_SECTION)
        for event in reversed(events[-RECENT_SHOWN:])
    ]
    return {
        "available": True,
        "writable": writable(),
        "now": now,
        "sections": [dataclasses.asdict(section) for section in registry.sections],
        "groups": [_group_view(group, off, week, last) for group in registry.groups],
        "recent": [dataclasses.asdict(event) for event in recent],
        "recent_cut": len(events) > RECENT_SHOWN,
        "week": {name: sum(counts[name] for counts in week.values()) for name in STATES},
        "settings_time": settings.time,
    }


def _switchable_group(registry: Registry, group_id: Any) -> Group:
    """ValueError: not a group of the registry, or a fixed one (sent without notifier, never switched off)."""
    group = (
        next((group for group in registry.groups if group.id == group_id), None) if isinstance(group_id, str) else None
    )
    if group is None:
        raise ValueError("groupe de notifications inconnu")
    if group.fixed:
        raise ValueError(f"« {group.label} » ne passe pas par le serveur : toujours envoyées")
    return group


def _require_writable() -> None:
    """PermissionError, saying what is missing, unless the page may rewrite the settings file."""
    if writable():
        return
    reason = (
        "le Dashboard ne peut pas écrire le fichier des groupes coupés"
        if SETTINGS.exists()
        else "le fichier des groupes coupés n'est pas encore installé (notifier.sh)"
    )
    raise PermissionError("réglage impossible : " + reason)


def _settings_body(off: list[str]) -> bytes:
    """The text of settings.json for these groups off, stamped now and signed by the owner."""
    moment = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    document = {"off": off, "time": moment, "by": OWNER_ACCOUNT}
    return (json.dumps(document, ensure_ascii=False, indent=1) + "\n").encode("utf-8")


def _write_in_place(data: bytes) -> None:
    """Rewrite settings.json without a temporary file: its folder is root's, so no rename is possible."""
    descriptor = os.open(SETTINGS, os.O_WRONLY | os.O_TRUNC | os.O_NOFOLLOW)
    try:
        while data:
            data = data[os.write(descriptor, data) :]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def set_group(group_id: Any, on: Any) -> dict[str, Any]:
    """Switch one group on or off for the phone; returns the new state."""
    if not available():
        raise Unavailable("groups of notifications not installed")
    if not isinstance(on, bool):
        raise ValueError("« on » doit valoir true ou false")
    with _lock:
        registry = _registry()
        _switchable_group(registry, group_id)
        _require_writable()
        order = [group.id for group in registry.groups]
        off = [name for name in dict.fromkeys(_settings().off) if name != group_id] + ([] if on else [group_id])
        off.sort(key=lambda name: order.index(name) if name in order else len(order))
        _write_in_place(_settings_body(off))
        _files.pop(SETTINGS, None)
    return state()


def _write_line(stream: TextIO, text: str) -> None:
    stream.write(text + "\n")


def main(argv: list[str]) -> int:
    """The command line (its output is its interface): the state, a switch, or the usage on stderr (exit 2)."""
    if len(argv) == 2 and argv[0] in ("on", "off"):
        _write_line(sys.stdout, json.dumps(set_group(argv[1], argv[0] == "on"), ensure_ascii=False, indent=1))
        return 0
    if argv:
        _write_line(sys.stderr, "\n".join(str(__doc__).strip().splitlines()[-2:]))
        return 2
    _write_line(sys.stdout, json.dumps(state(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
