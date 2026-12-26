"""Activity journal of the admin mode and the summary figures of the band that opens the System tab."""

from __future__ import annotations

import datetime
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from panels.system.shared import _epoch, _parsed_once, _present, load_registry

_merged: dict[str, Any] = {
    "key": None,
    "events": [],
}


_summary: dict[str, Any] = {
    "key": None,
    "data": None,
}


_activity_lock = threading.Lock()


ACTIVITY_MAX = 6_000_000


ACTIVITY_PAGE = 50
ACTION_MAX_CHARS = 60
OBJECT_MAX_CHARS = 300
FIELD_MAX_CHARS = 300
DETAIL_MAX_CHARS = 1000
CONFIDENCE_DECIMALS = 3
SEARCH_MAX_CHARS = 100
MAX_FILTER_DAYS = 366
SECONDS_PER_DAY = 86400


SUMMARY_DAYS = 7


DEPLOY_ACTIONS = {
    "déployé": "ok",
    "échec du déploiement": "failed",
}


def _activity_parse(text: str) -> list[dict[str, Any]]:
    """Events of one activity file (convention: docs/architecture.md of home-server, Activity journal), oldest first; a bad line is skipped."""
    events = []
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict) or not ev.get("action") or not ev.get("object"):
            continue
        t = _epoch(ev.get("time"))
        if not t:
            continue
        e = {"t": t, "action": str(ev["action"])[:ACTION_MAX_CHARS], "object": str(ev["object"])[:OBJECT_MAX_CHARS]}
        for k in ("from", "to", "detail", "engine", "model", "run"):
            if ev.get(k) not in (None, ""):
                e[k] = str(ev[k])[: DETAIL_MAX_CHARS if k == "detail" else FIELD_MAX_CHARS]
        if isinstance(ev.get("confidence"), (int, float)) and not isinstance(ev.get("confidence"), bool):
            e["confidence"] = round(float(ev["confidence"]), CONFIDENCE_DECIMALS)
        events.append(e)
    return events


def _tickets() -> Any:

    try:
        from panels import tickets as tickets_panel
    except ImportError:
        return None
    return tickets_panel if tickets_panel.available() else None


def merged_activity(
    registry: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], tuple[Any, ...], list[dict[str, Any]]]:

    entries = [
        e
        for e in (registry or {}).get("services") or []
        if isinstance(e, dict) and isinstance(e.get("activity_file"), str)
    ]
    tickets = None if any(str(e.get("id", "")).startswith("ticket") for e in entries) else _tickets()
    keys: list[tuple[Any, ...]] = [("tickets", tickets.activity_key())] if tickets else []
    for e in entries:
        try:
            st = Path(_present(e["activity_file"])).stat()
            keys.append((e["id"], st.st_mtime_ns, st.st_size))
        except OSError:
            keys.append((e["id"], None, None))
    files_key = tuple(keys)
    with _activity_lock:
        if _merged["key"] != files_key:
            merged: list[dict[str, Any]] = []
            for e in entries:
                for ev in _parsed_once(_present(e["activity_file"]), _activity_parse, ACTIVITY_MAX) or []:
                    merged.append({**ev, "routine": e["id"]})
            if tickets:
                merged.extend({**ev, "routine": "tickets"} for ev in tickets.activity_events())
            merged.sort(key=lambda ev: ev["t"], reverse=True)
            _merged.update(key=files_key, events=merged)
        return entries + ([{"id": "tickets", "label": "Tickets"}] if tickets else []), files_key, _merged["events"]


@dataclass(slots=True)
class _ActivityCounts:
    """What one pass over the journal's events counts for the summary band."""

    per_day: list[int]
    deploys_day: list[int]
    deploys_hour: list[int]
    routines_today: dict[str, int]
    repos_today: dict[str, int]
    failed_today: int = 0


def _deployer_unit(registry: dict[str, Any] | None) -> str:
    """The service unit whose events are deployments (the registry names its timer)."""
    timer = ((registry or {}).get("deploy") or {}).get("timer") or "deploy-watch.timer"
    return timer.removesuffix(".timer") + ".service"


def _count_events(
    events: list[dict[str, Any]], days: list[datetime.date], here: datetime.datetime, deployer: str
) -> _ActivityCounts:
    """Count the events of the window per day, and of today per routine, hour and repository."""
    start = datetime.datetime.combine(days[0], datetime.time()).timestamp()
    midnight = datetime.datetime.combine(here.date(), datetime.time()).timestamp()
    counts = _ActivityCounts([0] * SUMMARY_DAYS, [0] * SUMMARY_DAYS, [0] * (here.hour + 1), {}, {})
    for ev in events:
        if ev["t"] < start:
            break
        moment = datetime.datetime.fromtimestamp(ev["t"])
        i = (moment.date() - days[0]).days
        if not 0 <= i < SUMMARY_DAYS:
            continue
        counts.per_day[i] += 1
        deploy = ev["routine"] == deployer and ev["action"] in DEPLOY_ACTIONS
        counts.deploys_day[i] += deploy
        if ev["t"] >= midnight:
            counts.routines_today[ev["routine"]] = counts.routines_today.get(ev["routine"], 0) + 1
            if deploy:
                if moment.hour < len(counts.deploys_hour):
                    counts.deploys_hour[moment.hour] += 1
                counts.failed_today += DEPLOY_ACTIONS[ev["action"]] == "failed"
                repo = ev["object"].split()[0]
                counts.repos_today[repo] = counts.repos_today.get(repo, 0) + 1
    return counts


def _known_counts(counts: list[int], days: list[datetime.date], first: float | None) -> list[int | None]:
    """The counts from the day of the first event on, None before it (unknown, not zero)."""
    if first is None:
        return [None] * len(counts)
    first_day = datetime.date.fromtimestamp(first)
    return [n if day >= first_day else None for day, n in zip(days, counts)]


def _known_hours(deploys_hour: list[int], first_deploy: float | None, today: datetime.date) -> list[int | None] | None:
    """Deployments per hour today, None for the hours before the first deployment ever journaled."""
    if first_deploy is None:
        return None
    first = datetime.datetime.fromtimestamp(first_deploy)
    return [n if first.date() < today or h >= first.hour else None for h, n in enumerate(deploys_hour)]


def activity_summary(registry: dict[str, Any] | None, now: float) -> dict[str, Any]:
    """What the band of key figures of the System tab shows of the activity journal."""
    entries, keys, events = merged_activity(registry)
    here = datetime.datetime.fromtimestamp(now)
    key = (keys, here.strftime("%Y-%m-%d %H"))
    with _activity_lock:
        if _summary["key"] == key:
            return _summary["data"]
    today = here.date()
    days = [today - datetime.timedelta(days=SUMMARY_DAYS - 1 - i) for i in range(SUMMARY_DAYS)]
    deployer = _deployer_unit(registry)
    counts = _count_events(events, days, here, deployer)
    first = events[-1]["t"] if events else None
    first_deploy = next((ev["t"] for ev in reversed(events) if ev["routine"] == deployer), None)
    routines = sorted(counts.routines_today.items(), key=lambda x: (-x[1], x[0]))
    data = {
        "days": [d.isoformat() for d in days],
        "events": {
            "per_day": _known_counts(counts.per_day, days, first),
            "today": counts.per_day[-1],
            "last": events[0]["t"] if events else None,
            "routines": [{"id": r, "count": n} for r, n in routines],
        },
        "deploys": {
            "per_day": _known_counts(counts.deploys_day, days, first_deploy),
            "today": counts.deploys_day[-1],
            "failed": counts.failed_today,
            "per_hour": _known_hours(counts.deploys_hour, first_deploy, today),
            "repos": counts.repos_today,
        },
    }
    with _activity_lock:
        _summary.update(key=key, data=data)
    return data


def activity(params: dict[str, str] | None = None) -> dict[str, Any]:
    """The activity journal (GET /systeme/activite): every event of the files the registry declares (activity_file), newest first, filtered by routine, action, period in days and text, ACTIVITY_PAGE per page; with the routines and actions to filter on."""
    params = params or {}
    entries, _, events = merged_activity(load_registry() or {})
    per: dict[str, int] = {}
    for ev in events:
        per[ev["routine"]] = per.get(ev["routine"], 0) + 1
    routine, action = str(params.get("routine") or ""), str(params.get("action") or "")
    text = str(params.get("q") or "").strip().lower()[:SEARCH_MAX_CHARS]
    try:
        days = max(0, min(MAX_FILTER_DAYS, int(params.get("jours") or 0)))
        page = max(1, int(params.get("page") or 1))
    except ValueError:
        days, page = 0, 1
    since = int(time.time()) - days * SECONDS_PER_DAY if days else 0
    scope = [ev for ev in events if (not routine or ev["routine"] == routine) and ev["t"] >= since]
    actions: dict[str, int] = {}
    for ev in scope:
        actions[ev["action"]] = actions.get(ev["action"], 0) + 1
    found = [
        ev
        for ev in scope
        if (not action or ev["action"] == action)
        and (
            not text
            or text in " ".join(str(ev.get(k, "")) for k in ("object", "from", "to", "detail", "action")).lower()
        )
    ]
    pages = max(1, -(-len(found) // ACTIVITY_PAGE))
    page = min(page, pages)
    return {
        "now": int(time.time()),
        "total": len(found),
        "page": page,
        "pages": pages,
        "per_page": ACTIVITY_PAGE,
        "routines": [
            {"id": e["id"], "label": e.get("label") or e["id"], "count": per.get(e["id"], 0)} for e in entries
        ],
        "actions": [{"action": a, "count": n} for a, n in sorted(actions.items(), key=lambda x: (-x[1], x[0]))],
        "events": found[(page - 1) * ACTIVITY_PAGE : page * ACTIVITY_PAGE],
    }
