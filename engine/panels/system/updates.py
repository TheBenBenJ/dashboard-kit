"""Reader for server-updates status.json served in GET /systeme under `updates`."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_UPDATES_STATUS = Path("/var/lib/home-server/updates/status.json")
MAX_UPDATES_BYTES = 131072
MAX_ITEMS = 64
MAX_TEXT_CHARS = 200
VALID_STATUSES = frozenset({"ok", "updated", "available", "rolled_back", "failed", "unknown"})
VALID_MODES = frozenset({"auto", "watch"})
VALID_CATEGORIES = frozenset({"agent", "tool", "system", "service", "repo"})


def _status_path() -> Path:
    override = os.environ.get("DASHBOARD_UPDATES_STATUS")
    return Path(override) if override else DEFAULT_UPDATES_STATUS


def _clean_text(value: Any, limit: int = MAX_TEXT_CHARS) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned[:limit] if cleaned else None


def _clean_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


@dataclass(slots=True)
class UpdateEntry:
    """One sanitized dependency or cloud-agent entry exposed to the System tab."""

    id: str
    label: str
    category: str
    mode: str
    installed: str | None
    latest: str | None
    status: str
    repo: str | None = None
    domain: str | None = None
    updated_at: int | None = None
    previous: str | None = None
    detail: str | None = None
    ticket_id: int | None = None
    first_seen_outdated: int | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "label": self.label,
            "category": self.category,
            "mode": self.mode,
            "installed": self.installed,
            "latest": self.latest,
            "status": self.status,
        }
        optional: list[tuple[str, Any]] = [
            ("repo", self.repo),
            ("domain", self.domain),
            ("updated_at", self.updated_at),
            ("previous", self.previous),
            ("detail", self.detail),
            ("ticket_id", self.ticket_id),
            ("first_seen_outdated", self.first_seen_outdated),
        ]
        for key, value in optional:
            if value is not None:
                payload[key] = value
        return payload


@dataclass(slots=True)
class UpdatesState:
    """Payload served under `updates` in GET /systeme."""

    available: bool
    at: int | None = None
    ok: bool = True
    mode: str = "full"
    reboot_required: bool = False
    summary: dict[str, int] = field(default_factory=dict)
    items: list[UpdateEntry] = field(default_factory=list)
    tickets_created: list[int] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        if not self.available:
            return {"available": False}
        return {
            "available": True,
            "at": self.at,
            "ok": self.ok,
            "mode": self.mode,
            "reboot_required": self.reboot_required,
            "summary": dict(self.summary),
            "items": [item.to_dict() for item in self.items],
            "tickets_created": list(self.tickets_created),
        }


def _parse_entry(raw: Any) -> UpdateEntry | None:
    if not isinstance(raw, dict):
        return None
    item_id = _clean_text(raw.get("id"), 60)
    label = _clean_text(raw.get("label"), 80)
    if not item_id or not label:
        return None
    category = raw.get("category") if raw.get("category") in VALID_CATEGORIES else "tool"
    mode = raw.get("mode") if raw.get("mode") in VALID_MODES else "watch"
    status = raw.get("status") if raw.get("status") in VALID_STATUSES else "unknown"
    return UpdateEntry(
        id=item_id,
        label=label,
        category=str(category),
        mode=str(mode),
        installed=_clean_text(raw.get("installed"), 40),
        latest=_clean_text(raw.get("latest"), 40),
        status=str(status),
        repo=_clean_text(raw.get("repo"), 60),
        domain=_clean_text(raw.get("domain"), 80),
        updated_at=_clean_int(raw.get("updated_at")),
        previous=_clean_text(raw.get("previous"), 40),
        detail=_clean_text(raw.get("detail")),
        ticket_id=_clean_int(raw.get("ticket_id")),
        first_seen_outdated=_clean_int(raw.get("first_seen_outdated")),
    )


def _compute_summary(items: list[UpdateEntry]) -> dict[str, int]:
    counts = {"total": len(items), "updated": 0, "available": 0, "failed": 0, "rolled_back": 0}
    for item in items:
        if item.status in counts:
            counts[item.status] += 1
    return counts


def read_updates(path: Path | None = None) -> dict[str, Any]:
    """Read and sanitize the latest server-updates status report."""
    target = path or _status_path()
    try:
        if not target.is_file() or target.stat().st_size > MAX_UPDATES_BYTES:
            return UpdatesState(available=False).to_dict()
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return UpdatesState(available=False).to_dict()
    if not isinstance(raw, dict):
        return UpdatesState(available=False).to_dict()
    raw_items = raw.get("items")
    if not isinstance(raw_items, list):
        raw_items = []
    entries = [entry for item in raw_items[:MAX_ITEMS] if (entry := _parse_entry(item)) is not None]
    tickets = [
        int(tid) for tid in (raw.get("tickets_created") or []) if isinstance(tid, int) and not isinstance(tid, bool)
    ]
    state = UpdatesState(
        available=True,
        at=_clean_int(raw.get("at")),
        ok=bool(raw.get("ok", True)),
        mode=_clean_text(raw.get("mode"), 20) or "full",
        reboot_required=bool(raw.get("reboot_required", False)),
        summary=_compute_summary(entries),
        items=entries,
        tickets_created=tickets[:10],
    )
    return state.to_dict()
