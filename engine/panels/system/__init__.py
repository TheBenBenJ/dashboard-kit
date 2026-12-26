#!/usr/bin/env python3
"""System tab of the Dashboard: the home server's routines with their live state, supervision, open alerts and the VPN card."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from panels import ai_provider
from panels.system.activity_days import activity_day, activity_group
from panels.system.activity_journal import (
    ACTIVITY_MAX,
    ACTIVITY_PAGE,
    DEPLOY_ACTIONS,
    SUMMARY_DAYS,
    _activity_lock,
    _activity_parse,
    _ActivityCounts,
    _count_events,
    _deployer_unit,
    _known_counts,
    _known_hours,
    _merged,
    _summary,
    _tickets,
    activity,
    activity_summary,
    merged_activity,
)
from panels.system.runs import (
    LOG_LINE,
    REFRESH_LOG,
    REFRESH_OTHER,
    REFRESH_SILENCE,
    REFRESH_STEPS,
    STALE_REPORT,
    STEP_ORDER,
    _deploy_parse,
    _refresh_parse,
    _step,
    deploy_run,
    read_deploys,
    refresh_run,
    status_report,
)
from panels.system.shared import (
    MOVED,
    REGISTRY,
    REPO_NAME,
    TAIL,
    UNIT_NAME,
    _epoch,
    _number,
    _parsed,
    _parsed_once,
    _present,
    _registry,
    _run,
    _stamp,
    _tail,
    available,
    load_registry,
)
from panels.system.supervision import (
    ALERT_TEXTS,
    ALERT_UNITS,
    GPU_TTL,
    _cpu,
    _cpu_percent,
    _gpu,
    _temperatures,
    cpu_temperature,
    gpu_state,
    read_alerts,
    read_power,
    resources,
)
from panels.system.units import (
    PROPERTIES,
    _boot,
    _daemon,
    _enabled_since,
    _mac,
    _next_daily,
    _on_demand,
    _scheduled,
    query_timers,
    query_units,
)
from panels.system.updates import read_updates

STATE_TTL = 4


SYSTEMCTL_START_TIMEOUT_SECONDS = 15
ERROR_ECHO_CHARS = 120
SYSTEMCTL_DETAIL_CHARS = 160
START_COOLDOWN = 20
COMMAND_WITH_ARGUMENT_ARGC = 3


_lock = threading.Lock()


_cache: dict[str, Any] = {"t": 0.0, "data": None}


_started: dict[Any, Any] = {}


SERVICE_FIELDS = (
    "id",
    "timer",
    "label",
    "description",
    "layer",
    "where",
    "kind",
    "account",
    "schedule",
    "reads",
    "writes",
    "logs",
    "installer",
    "rollback",
    "manual",
    "manual_note",
    "repo",
    "ai",
    "workflow",
    "flow",
)


UNIT_ALERT_WORDING = {
    "service": "{label} : arrêté",
    "timer": "{label} : minuterie arrêtée ou dernier passage en échec",
    "mount": "{label} : plus monté",
}


def _watched_unit_names(entries: list[dict[str, Any]], deploy_timer: str) -> list[str]:
    """The systemd units to query: the deployment timer, then each server service (not on demand) and its timer."""
    names = [deploy_timer]
    for e in entries:
        if e.get("where") == "server" and e.get("kind") != "on-demand":
            names += [e["id"]] + ([e["timer"]] if e.get("timer") else [])
    return [n for n in dict.fromkeys(names) if UNIT_NAME.fullmatch(n)]


def _boot_time() -> float | None:
    """The machine's boot time (epoch seconds), None when /proc/uptime cannot be read."""
    try:
        return int(time.time() - float(Path("/proc/uptime").read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        return None


def _service_status(
    e: dict[str, Any],
    now: float,
    units: dict[str, dict[str, Any]],
    timers: dict[str, dict[str, Any]],
    systemd: bool,
    boot: float | None,
) -> dict[str, Any]:
    """The status fields of one service, according to where it runs and what systemd says about it."""
    if e.get("where") == "mac":
        return _mac(e, now)
    if e.get("kind") == "on-demand":
        return _on_demand(e)
    if not systemd:
        return {"status": "unknown"}
    if e["id"] not in units or units[e["id"]].get("LoadState") == "not-found":
        return {"status": "missing"}
    if e.get("kind") == "scheduled":
        timer_name = e.get("timer")
        return _scheduled(e, units[e["id"]], timers.get(timer_name), units.get(timer_name))
    if e.get("kind") == "boot":
        return _boot(e, units[e["id"]], boot)
    return _daemon(e, units[e["id"]])


def _service_run(
    e: dict[str, Any], service: dict[str, Any], repos: list[dict[str, Any]], now: float
) -> dict[str, Any] | None:
    """The steps of the last run: the routine's own report, else what the page knows of two routines."""
    run = status_report(e, service.get("last_start"))
    if not run and e["id"] == "dashboard-refresh.service":
        run = refresh_run(now)
    if not run and e["id"] == "deploy-watch.service":
        run = deploy_run(repos, service.get("status"))
    return run


def _service_row(e: dict[str, Any], now: float, context: dict[str, Any]) -> dict[str, Any]:
    """One service of the tab: its registry fields, its status, its open alert and its run."""
    service = {k: e.get(k) for k in SERVICE_FIELDS}
    service["activity"] = bool(e.get("activity_file"))
    service["manual"] = bool(e.get("manual"))
    service.update(_service_status(e, now, context["units"], context["timers"], context["systemd"], context["boot"]))
    if e["id"] in context["alert_units"]:
        service["alert"] = context["alert_units"][e["id"]]
    if e.get("workflow"):
        run = _service_run(e, service, context["repos"], now)
        if run:
            service["run"] = run
    return service


def _word_unit_alerts(alerts: dict[str, Any], services: list[dict[str, Any]]) -> None:
    """Give the unit alerts without a text their wording, from the registry's labels."""
    for a in alerts["items"]:
        if not a["text"] and a.get("unit"):
            label = next((s["label"] for s in services if s["id"] == a["unit"]), a["unit"].removesuffix(".service"))
            wording = UNIT_ALERT_WORDING.get(a["kind"])
            a["text"] = wording.format(label=label) if wording else label
        a["text"] = a["text"] or a["id"]


def _collect() -> dict[str, Any]:
    registry = load_registry()
    now = int(time.time())
    if not registry:
        return {"available": False, "now": now}
    entries = [e for e in registry.get("services") or [] if isinstance(e, dict) and e.get("id")]
    deploy_conf = registry.get("deploy") or {}
    deploy_timer = deploy_conf.get("timer") or "deploy-watch.timer"
    units, timers = query_units(_watched_unit_names(entries, deploy_timer)), query_timers()
    supervision = registry.get("supervision") or {}
    alerts = read_alerts(supervision.get("alerts") or "/run/home-server/open-alerts")
    repos = read_deploys(deploy_conf)
    context = {
        "units": units,
        "timers": timers,
        "systemd": bool(units),
        "boot": _boot_time(),
        "alert_units": {a["unit"]: a["id"] for a in alerts["items"] if a.get("unit")},
        "repos": repos,
    }
    services = [_service_row(e, now, context) for e in entries]
    _word_unit_alerts(alerts, services)
    timer = units.get(deploy_timer) or {}
    deploy = {
        "auto": (timer.get("ActiveState") == "active") if timer.get("LoadState") == "loaded" else None,
        "repos": repos,
    }
    return {
        "available": True,
        "now": now,
        "systemd": context["systemd"],
        "layers": registry.get("layers") or [],
        "where": registry.get("where") or {},
        "places": registry.get("places") or {},
        "hosts": registry.get("hosts") or [],
        "components": registry.get("components") or [],
        "links": registry.get("links") or [],
        "vpn": registry.get("vpn"),
        "alerts": alerts,
        "resources": resources(registry),
        "power": read_power(supervision.get("power") or "/run/home-server/power.json"),
        "deploy": deploy,
        "services": services,
        "summary": activity_summary(registry, now),
        "agent_cloud": ai_provider.state(),
        "updates": read_updates(),
    }


def state() -> dict[str, Any]:
    """Everything the System tab shows, cached STATE_TTL seconds (GET /systeme)."""
    with _lock:
        if _cache["data"] is None or time.monotonic() - _cache["t"] >= STATE_TTL:
            _cache.update(data=_collect(), t=time.monotonic())
        return _cache["data"]


def start(unit: str) -> dict[str, Any]:
    """Starts a unit the registry flags as manual, without waiting for it to finish (the page polls the state)."""
    registry = load_registry() or {}
    entry = next((e for e in registry.get("services") or [] if isinstance(e, dict) and e.get("id") == unit), None)
    if (
        not isinstance(unit, str)
        or not UNIT_NAME.fullmatch(unit)
        or not unit.endswith(".service")
        or not entry
        or not entry.get("manual")
        or entry.get("where") != "server"
        or entry.get("kind") != "scheduled"
    ):
        raise PermissionError("Cette routine ne se lance pas depuis la page.")
    current = query_units([unit]).get(unit, {})
    if current.get("ActiveState") in ("activating", "deactivating", "reloading"):
        return {"unit": unit, "deja": True}
    with _lock:
        last = _started.get(unit, 0)
        if time.monotonic() - last < START_COOLDOWN:
            raise ValueError("Déjà lancée à l'instant : le résultat arrive.")
        _started[unit] = time.monotonic()
    try:
        r = subprocess.run(
            ["systemctl", "start", "--no-block", "--no-ask-password", unit],
            capture_output=True,
            text=True,
            timeout=SYSTEMCTL_START_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as e:
        _started.pop(unit, None)
        raise RuntimeError("systemctl injoignable : " + str(e)[:ERROR_ECHO_CHARS]) from e
    if r.returncode != 0:
        _started.pop(unit, None)
        detail = (r.stderr or r.stdout or "").strip().splitlines()
        raise RuntimeError("Refusé par le serveur" + (" : " + detail[0][:SYSTEMCTL_DETAIL_CHARS] if detail else ""))
    sys.stdout.write(f"system tab: {unit} started from the page\n")
    sys.stdout.flush()
    with _lock:
        _cache["data"] = None
    return {"unit": unit, "deja": False}
