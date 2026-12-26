"""Live systemd state of the registry's units: properties, timers and the rows per kind."""

from __future__ import annotations

import datetime
import json
import shutil
from pathlib import Path
from typing import Any

from panels.system.shared import _epoch, _number, _run, _stamp

SYSTEMCTL_TIMEOUT_SECONDS = 8
MICROSECONDS_PER_SECOND = 1_000_000
DEFAULT_FRESH_MINUTES = 15
SECONDS_PER_MINUTE = 60
MAX_MAC_FILE_BYTES = 262_144
MAX_RESULT_CHARS = 120
NORMAL_STOP_SIGNAL = "Terminated"
PROPERTIES = (
    "Id,LoadState,ActiveState,SubState,Result,UnitFileState,Type,InactiveExitTimestamp,InactiveEnterTimestamp,"
    "ActiveEnterTimestamp,ExecMainStatus,NRestarts,MemoryCurrent,LastTriggerUSec,NextElapseUSecRealtime"
)


def query_units(units: list[str]) -> dict[str, dict[str, Any]]:
    """Properties of every unit in one `systemctl show` call: {unit: {property: value}}; {} without systemd."""
    if not units or not shutil.which("systemctl"):
        return {}
    out = _run(["systemctl", "show", "--timestamp=unix", "-p", PROPERTIES, "--", *units], SYSTEMCTL_TIMEOUT_SECONDS)
    found: dict[str, dict[str, str]] = {}
    block: dict[str, str] = {}
    for line in (out or "").splitlines() + [""]:
        if not line.strip():
            if block.get("Id"):
                found[block["Id"]] = block
            block = {}
            continue
        key, _, value = line.partition("=")
        block[key] = value
    return found


def query_timers() -> dict[str, dict[str, int | None]]:
    """Last and next elapse of every timer, in seconds since the epoch."""
    if not shutil.which("systemctl"):
        return {}
    out = _run(["systemctl", "list-timers", "--all", "--output=json", "--no-pager"], SYSTEMCTL_TIMEOUT_SECONDS)
    try:
        rows = json.loads(out or "[]")
    except ValueError:
        return {}
    timers = {}
    for r in rows:
        if isinstance(r, dict) and r.get("unit"):
            timers[r["unit"]] = {
                "next": (r.get("next") or 0) // MICROSECONDS_PER_SECOND or None,
                "last": (r.get("last") or 0) // MICROSECONDS_PER_SECOND or None,
            }
    return timers


def _scheduled(
    entry: dict[str, Any], unit: dict[str, Any], timer: dict[str, Any] | None, timer_unit: dict[str, Any] | None
) -> dict[str, Any]:
    """A oneshot service started by its timer: last run (start, end, duration, result) and next run."""
    active, result = unit.get("ActiveState"), unit.get("Result") or "success"
    start, end = _stamp(unit.get("InactiveExitTimestamp")), _stamp(unit.get("InactiveEnterTimestamp"))
    s: dict[str, Any] = {"last_start": start, "result": result, "exit_status": _number(unit.get("ExecMainStatus"))}
    if active in ("activating", "deactivating", "reloading") or (
        active == "active" and unit.get("SubState") == "running"
    ):
        s.update(status="running", since=start)
    elif active == "failed" or result != "success":
        s["status"] = "failed"
    elif start:
        s["status"] = "ok"
    else:
        s["status"] = "waiting"
    if start and end and end >= start and s["status"] != "running":
        s.update(last_end=end, duration=end - start)
    last_trigger = (timer or {}).get("last")
    if not start and last_trigger:
        s["last_trigger"] = last_trigger
    timer_off = not timer_unit or timer_unit.get("LoadState") != "loaded" or timer_unit.get("ActiveState") != "active"
    if timer_off:
        if s["status"] in ("ok", "waiting"):
            s["status"] = "suspended"
    else:
        s["next"] = (timer or {}).get("next") or _stamp((timer_unit or {}).get("NextElapseUSecRealtime"))
    return s


def _daemon(entry: dict[str, Any], unit: dict[str, Any]) -> dict[str, Any]:
    """A long-running service: up since when, restarts, memory; stopped is a problem only when it is enabled."""
    active, enabled = unit.get("ActiveState"), unit.get("UnitFileState")
    s = {
        "enabled": enabled,
        "result": unit.get("Result"),
        "restarts": _number(unit.get("NRestarts")),
        "memory": _number(unit.get("MemoryCurrent")),
    }
    if active == "active":
        s.update(status="active", since=_stamp(unit.get("ActiveEnterTimestamp")))
    elif active in ("activating", "deactivating", "reloading"):
        s["status"] = "starting"
    elif active == "failed":
        s["status"] = "failed"
    elif enabled in ("disabled", "masked", "linked", "indirect"):
        s["status"] = "disabled"
    else:
        s["status"] = "stopped"
    return s


def _enabled_since(unit: str) -> float | None:
    """When a unit was enabled: the oldest link to it in a .wants folder (systemctl enable leaves an existing link alone)."""
    times = []
    for link in Path("/etc/systemd/system").glob("*.wants/" + unit):
        try:
            times.append(link.lstat().st_mtime)
        except OSError:
            pass
    return min(times) if times else None


def _boot(entry: dict[str, Any], unit: dict[str, Any], boot: float | None) -> dict[str, Any]:
    """A oneshot run at boot (firewall rules, GPU LED, boot notice): done, failed or disabled."""
    active, result = unit.get("ActiveState"), unit.get("Result") or "success"
    end = _stamp(unit.get("ActiveEnterTimestamp")) or _stamp(unit.get("InactiveEnterTimestamp"))
    s = {"result": result, "last_end": end}
    if active == "failed" or result != "success":
        s["status"] = "failed"
    elif active == "active" or end:
        s["status"] = "done"
    elif unit.get("UnitFileState") in ("disabled", "masked"):
        s["status"] = "disabled"
    else:
        since = _enabled_since(entry["id"])
        if boot and since and since < boot:
            s.update(status="done", at_boot=boot)
        else:
            s["status"] = "waiting"
    return s


def _next_daily(hhmm: str, now: float) -> int:
    """Epoch of the next occurrence of "HH:MM" (local time) after `now`."""
    h, m = (int(x) for x in hhmm.split(":"))
    t = datetime.datetime.fromtimestamp(now).replace(hour=h, minute=m, second=0, microsecond=0)
    if t.timestamp() <= now:
        t += datetime.timedelta(days=1)
    return int(t.timestamp())


def _json_file(path: str | Path) -> dict[str, Any] | None:

    try:
        f = Path(path)
        if f.stat().st_size > MAX_MAC_FILE_BYTES:
            return None
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def _mac_job(s: dict[str, Any], job: Any, awake: bool) -> None:

    if not isinstance(job, dict):
        if awake:
            s["status"] = "missing"
        return
    if not job.get("loaded"):
        s["status"] = "disabled"
        return
    if job.get("running"):
        s["status"] = "running"
        return
    code, signal = job.get("last_exit"), job.get("last_signal")
    if isinstance(code, int) and not isinstance(code, bool) and code != 0:
        s.update(status="failed", result=f"code {code}")
    elif isinstance(signal, str) and signal and not signal.startswith(NORMAL_STOP_SIGNAL):
        s.update(status="failed", result=signal[:MAX_RESULT_CHARS])


def _mac_report(s: dict[str, Any], report: dict[str, Any] | None) -> None:
    """The job's own report of its last run: when it ran, and where it failed."""
    if not report or s.get("status") == "running":
        return
    if "start" in report:
        start, end = _epoch(report.get("start")), _epoch(report.get("time"))
    else:
        start, end = _epoch(report.get("time")), _epoch(report.get("end"))
    if start:
        s["last_start"] = start
    if end:
        s["last_end"] = end
    if report.get("ok") is False and s.get("status") != "running":
        s.update(status="failed", result=str(report.get("step") or "échec")[:MAX_RESULT_CHARS])


def _mac(entry: dict[str, Any], now: float) -> dict[str, Any]:

    p = entry.get("probe") or {}
    try:
        seen = int(Path(p["file"]).stat().st_mtime)
    except (KeyError, OSError):
        return {"status": "unknown"}
    awake = now - seen <= int(p.get("fresh_minutes") or DEFAULT_FRESH_MINUTES) * SECONDS_PER_MINUTE
    s: dict[str, Any] = {"seen": seen, "last_start": seen, "status": "ok" if awake else "asleep"}
    if p.get("daily_at"):
        s["next"] = _next_daily(p["daily_at"], now)
    if p.get("label"):
        s.pop("last_start")
        jobs = (_json_file(p["file"]) or {}).get("jobs")
        _mac_job(s, jobs.get(p["label"]) if isinstance(jobs, dict) else None, awake)
    if p.get("report"):
        _mac_report(s, _json_file(p["report"]))
    return s


def _on_demand(entry: dict[str, Any]) -> dict[str, Any]:
    """An entry without a unit, run when something calls it (the Siri assistants over SSH): last use from its probe file, when known."""
    s: dict[str, Any] = {"status": "on_demand"}
    f = (entry.get("probe") or {}).get("file")
    if f:
        try:
            s["last_start"] = int(Path(f).stat().st_mtime)
        except OSError:
            pass
    return s
