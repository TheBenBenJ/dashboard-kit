"""A compact view of the registered routines that use a model, and of what they did today."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any

from core.local_ai import MACHINE_MODEL_URL
from core.owner import owner


@dataclass
class OfficeRoutine:
    id: str
    engines: list[str]
    running: bool
    label: str
    where: str
    status: str
    last_start: int | None
    next: int | None
    seen: int | None
    schedule: str | None


@dataclass
class OfficeActivity:
    available: bool
    observed_at: int | None
    routines: list[OfficeRoutine]

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


def from_system(data: dict[str, Any]) -> OfficeActivity:
    """Select routines, retaining source uncertainty and never implying inference activity."""
    routines = []
    for service in data.get("services") or []:
        engines = sorted({str(ai.get("engine")) for ai in service.get("ai") or [] if isinstance(ai, dict)})
        if service.get("kind") == "daemon" or not engines:
            continue
        status = service.get("status") or "unknown"
        seen = service.get("seen")
        if service.get("where") == "mac" and isinstance(seen, (int, float)):
            if isinstance(data.get("now"), (int, float)) and data["now"] - seen > 900:
                status = "asleep"
        routines.append(
            OfficeRoutine(
                id=str(service.get("id") or ""),
                engines=engines,
                running=status == "running",
                label=service.get("label") or service.get("id") or "Routine",
                where=service.get("where") or "unknown",
                status=status,
                last_start=service.get("last_start"),
                next=service.get("next"),
                seen=service.get("seen"),
                schedule=service.get("schedule"),
            )
        )
    return OfficeActivity(bool(data.get("available")), data.get("now"), routines)


def model_slots() -> dict[str, int | bool | None]:
    """Read only aggregate slot state; never expose prompts or generated text."""
    try:
        with urllib.request.urlopen(MACHINE_MODEL_URL + "/slots", timeout=0.5) as response:
            slots = json.load(response)
        if not isinstance(slots, list) or not all(
            isinstance(slot, dict) and isinstance(slot.get("is_processing"), bool) for slot in slots
        ):
            raise ValueError("unexpected slots")
        return {"available": True, "active": sum(slot["is_processing"] for slot in slots), "total": len(slots)}
    except (OSError, ValueError, urllib.error.URLError):
        return {"available": False, "active": None, "total": None}


def mac_model_activity() -> dict[str, int | bool | None]:
    """Read aggregate MLX request gauges, without request contents or model prompts."""
    url = os.environ.get("DASHBOARD_MAC_MLX_METRICS", f"http://{owner().mac.host}:11234/metrics")
    try:
        with urllib.request.urlopen(url, timeout=0.5) as response:
            metrics = response.read(131072).decode("utf-8")
        values = {}
        for name in ("running", "waiting"):
            match = re.search(rf"^vllm:num_requests_{name}\s+(\d+)(?:\.0+)?\s*$", metrics, re.M)
            if not match:
                raise ValueError("missing request gauge")
            values[name] = int(match.group(1))
        return {"available": True, "active": values["running"], "waiting": values["waiting"]}
    except (OSError, ValueError, UnicodeError, urllib.error.URLError):
        return {"available": False, "active": None, "waiting": None}


FEED_LENGTH = 24
HOURS_PER_DAY = 24
SECONDS_PER_HOUR = 3600


@dataclass(slots=True)
class FeedItem:
    """One line of the live feed: consecutive identical actions of a routine are a single line with their count."""

    time: int
    routine: str
    label: str
    action: str
    subject: str
    engine: str | None
    count: int = 1


@dataclass(slots=True)
class OfficeDay:
    """What the routines did since midnight, hour by hour."""

    total: int
    local: int
    hours: dict[str, list[int]]


def feed(entries: list[dict[str, Any]], events: list[dict[str, Any]], limit: int = FEED_LENGTH) -> list[dict[str, Any]]:
    """The newest actions of every journal, newest first, repeats folded."""
    labels = {entry.get("id"): str(entry.get("label") or entry.get("id")) for entry in entries}
    items: list[FeedItem] = []
    for event in events:
        if not isinstance(event.get("t"), int):
            continue
        routine, action = str(event.get("routine") or ""), str(event.get("action") or "")
        if items and (items[-1].routine, items[-1].action) == (routine, action):
            items[-1].count += 1
            continue
        if len(items) >= limit:
            break
        items.append(
            FeedItem(
                time=event["t"],
                routine=routine,
                label=labels.get(routine, routine or "Routine"),
                action=action,
                subject=str(event.get("object") or ""),
                engine=event.get("engine"),
            )
        )
    return [asdict(item) for item in items]


def day(events: list[dict[str, Any]], midnight: float) -> OfficeDay:
    """Count the events since `midnight`, per routine and per hour; events come newest first."""
    result = OfficeDay(total=0, local=0, hours={})
    for event in events:
        if not isinstance(event.get("t"), int):
            continue
        if event["t"] < midnight:
            break
        hour = min(HOURS_PER_DAY - 1, int((event["t"] - midnight) // SECONDS_PER_HOUR))
        result.total += 1
        result.local += event.get("engine") == "local"
        result.hours.setdefault(str(event.get("routine") or ""), [0] * HOURS_PER_DAY)[hour] += 1
    return result


@dataclass
class OfficeEvent:
    time: int
    routine: str
    action: str
    subject: str
    model: str | None


def local_events(entries: list[dict[str, Any]], events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return recent journal entries explicitly attributed to a local engine."""
    labels = {entry.get("id"): entry.get("label") or entry.get("id") for entry in entries}
    result = []
    for event in events:
        if event.get("engine") != "local" or not isinstance(event.get("t"), int):
            continue
        result.append(
            asdict(
                OfficeEvent(
                    time=event["t"],
                    routine=str(labels.get(event.get("routine")) or event.get("routine") or "Routine"),
                    action=str(event.get("action") or "Activité"),
                    subject=str(event.get("object") or ""),
                    model=str(event["model"]) if event.get("model") else None,
                )
            )
        )
        if len(result) >= 12:
            break
    return result
