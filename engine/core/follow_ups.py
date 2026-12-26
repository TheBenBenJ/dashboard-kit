"""The owner's dated follow-ups (`follow-ups.json`), shown in the home « Rappels » card from their date on.

They are personal reminders, not server problems: the admin « Problèmes » list never carries them. The file is
written by hand and by the bookings routine of mail-sorter; a tick is remembered beside it (`problems-seen.json`),
so the file itself is never rewritten here.
"""

from __future__ import annotations

import datetime
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ID_PREFIX = "follow-up:"
TEXT_MAX_LENGTH = 300


@dataclass(slots=True)
class FollowUp:
    """One dated follow-up that is due."""

    identifier: str
    day: datetime.date
    text: str
    todo: str


def follow_up_id(day: datetime.date, text: str) -> str:
    """The stable id of a follow-up: the ticks already given under this form stay valid."""
    digest = hashlib.sha1(text.encode("utf-8"), usedforsecurity=False).hexdigest()[:10]
    return f"{ID_PREFIX}{day.isoformat()}:{digest}"


def _follow_up(item: Any) -> FollowUp | None:
    """One entry of the file, or None when it is malformed."""
    if not isinstance(item, dict) or not isinstance(item.get("text"), str) or not isinstance(item.get("date"), str):
        return None
    try:
        day = datetime.date.fromisoformat(item["date"])
    except ValueError:
        return None
    return FollowUp(
        identifier=follow_up_id(day, item["text"]),
        day=day,
        text=item["text"].strip()[:TEXT_MAX_LENGTH],
        todo=str(item.get("todo") or "").strip()[:TEXT_MAX_LENGTH],
    )


def read_follow_ups(path: Path) -> Any:
    """The parsed file, `{}` while it has never been written; a damaged one raises."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def due_follow_ups(document: Any, today: datetime.date) -> list[FollowUp]:
    """The follow-ups dated today or before, oldest first."""
    items = document.get("follow_ups") if isinstance(document, dict) else None
    if not isinstance(items, list):
        return []
    found = [follow_up for follow_up in map(_follow_up, items) if follow_up and follow_up.day <= today]
    return sorted(found, key=lambda follow_up: follow_up.day)
