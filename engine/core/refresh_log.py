#!/usr/bin/env python3
"""The refresh journal shown in the profile menu (GET /actualisations): what starts and what ends, as it happens.

`actualisations.log` holds one JSON line per event, written by refresh.py and server.py and kept 3 days.
`actualiser.log` stays the text journal of the diagnostics. A "run" is a refresh (launchd, the page's button) or what
follows a tick or a setting. Its plan lists its steps in order: a step of the plan that never ran was skipped (its
reading was still fresh), which `read_runs()` deduces. A run never closed whose process is gone was interrupted.

The names of the keys in the file and in the JSON served to the page (`passage`, `debut`, `fin`, `etapes`, `etat`…)
are a contract with the page and with panels/system/, and old lines must stay readable: only the Python names are
English.
"""

from __future__ import annotations

import datetime
import fcntl
import json
import logging
import os
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple, TypeVar

from core.addons import added_script
from core.clock import paris_now, paris_today, paris_wall_now
from core.paths import ROOT, log_path

T = TypeVar("T")

logger = logging.getLogger(__name__)

JOURNAL_PATH = log_path("actualisations.log")
RETENTION_SECONDS = 3 * 24 * 3600
INCIDENT_RETENTION_DAYS = 30
# launchd starts refresh.py again 10 minutes after the end of the previous run (setup.sh's plist)
AUTO_INTERVAL_SECONDS = 600
# Set for the scripts a run starts: outside_run() then knows it has nothing to log. The value is a name that scripts
# started before a deployment still know: keep it.
RUN_ENV_VAR = "JOURNAL_PASSAGE"
# No step stays this long without writing a line (write_brief.py, the longest, takes 330 s): beyond it, a run never
# closed is no longer believed alive, even if its process number was reused.
MAX_SILENCE_SECONDS = 600
REBUILD_TIMEOUT_SECONDS = 120
SUMMARY_MAX_CHARS = 300
ERROR_MAX_CHARS = 300
DEFAULT_RUNS_SHOWN = 30  # runs the profile menu's journal asks for by default
REBUILD_PLAN = ["build_site.py"]
OUTSIDE_RUN_ORIGIN = "Routine ou session Claude"


class ScriptResult(NamedTuple):
    """What `RefreshRun.run_script` reports: the same four values, in the same order, as the tuple it replaces."""

    ok: bool
    summary: str
    duration: float
    error: str


@dataclass(slots=True)
class RunRecord:
    """One run (or refusal) of the journal, as `read_runs()` serves it: `to_wire()` writes the keys the page reads."""

    id: str
    started_at: float
    origin: str | None
    plan: list[str] = field(default_factory=list)
    pid: int | None = None
    last_seen: float = 0.0
    steps_seen: dict[str, dict[str, Any]] = field(default_factory=dict)
    duration: float | None = None
    ended_at: float | None = None
    reason: str | None = None
    state: str | None = None
    steps: list[dict[str, Any]] | None = None

    def to_wire(self) -> dict[str, Any]:
        """Serialize this run record into the French wire-JSON keys expected by the frontend."""
        return {
            "id": self.id,
            "debut": self.started_at,
            "fin": self.ended_at,
            "duree": self.duration,
            "origine": self.origin,
            "raison": self.reason,
            "etat": self.state,
            "etapes": self.steps,
        }


@dataclass(slots=True)
class SkippedStep:
    """A planned step that a finished run did not reach; `depuis` is written even when it never finished."""

    step: str
    state: str
    last_finished: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "s": self.step,
            "etat": self.state,
            "depuis": self.last_finished,
        }


@dataclass(slots=True)
class IncidentEntry:
    """A line of incidents.json."""

    date: str
    seen_at: str
    category: str
    text: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "date": self.date,
            "vu_a": self.seen_at,
            "rubrique": self.category,
            "texte": self.text,
        }


def log_event(**fields: Any) -> None:
    """Append one event line; the journal must never keep a refresh from running, so a write failure only warns."""
    try:
        JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(JOURNAL_PATH, "a", encoding="utf-8") as journal_file:
            fcntl.flock(journal_file, fcntl.LOCK_EX)
            line = json.dumps({"t": round(time.time(), 2), **fields}, ensure_ascii=False)
            journal_file.write(line + "\n")
    except OSError as error:
        logger.warning("refresh journal write failed: %s", error)


def _parse_event(line: str) -> dict[str, Any]:
    """The event of a journal line, or {} for a line cut by a brutal stop or without a numeric time."""
    try:
        event = json.loads(line)
    except ValueError:
        return {}
    return event if isinstance(event, dict) and isinstance(event.get("t"), int | float) else {}


def prune() -> None:
    """Drop what is older than the retention, in place and under the lock: another process may write meanwhile."""
    if not JOURNAL_PATH.exists():
        return
    try:
        with open(JOURNAL_PATH, "r+", encoding="utf-8", errors="replace") as journal_file:
            fcntl.flock(journal_file, fcntl.LOCK_EX)
            lines = journal_file.readlines()
            limit = time.time() - RETENTION_SECONDS
            if lines and _parse_event(lines[0]).get("t", 0) < limit:
                journal_file.seek(0)
                journal_file.truncate()
                journal_file.writelines(line for line in lines if _parse_event(line).get("t", 0) >= limit)
    except OSError as error:
        logger.warning("refresh journal prune failed: %s", error)


def script_arguments(script: str) -> tuple[str, ...]:
    """What Python is given to run a script of the pass: its file, or the added module that does it."""
    module = added_script(script)
    return ("-m", module) if module else (str(ROOT / script),)


class RefreshRun:
    """A run of the refresh: it logs its start, each script it launches, and its end."""

    def __init__(self, origin: str, plan: list[str] | tuple[str, ...] = ()) -> None:
        self.started_at = time.time()
        self.run_id = f"{os.getpid()}-{self.started_at:.2f}"
        prune()
        log_event(e="passage", p=self.run_id, origine=origin, plan=list(plan), pid=os.getpid())

    def run_script(self, script: str, timeout: float, *options: str, python: str = sys.executable) -> ScriptResult:
        """Run a script, logging it first so that the journal shows it running, then logging its end."""
        started = time.time()
        log_event(e="debut", p=self.run_id, s=script)
        try:
            completed = subprocess.run(
                [python, *script_arguments(script), *options],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=timeout,
                env={**os.environ, RUN_ENV_VAR: self.run_id},
            )
            ok = completed.returncode == 0
            summary = (completed.stdout.strip().splitlines() or [""])[-1]
            error = completed.stderr.strip()
        except subprocess.TimeoutExpired:
            # a stuck script must stop neither the next ones nor the rebuild of the page
            ok, summary, error = False, "", f"rien rendu en {timeout} s"
        duration = time.time() - started
        last_error_line = (error.splitlines() or [""])[-1]
        log_event(
            e="fin",
            p=self.run_id,
            s=script,
            ok=ok,
            d=round(duration, 1),
            r=summary[:SUMMARY_MAX_CHARS],
            x="" if ok else last_error_line[:ERROR_MAX_CHARS],
        )
        return ScriptResult(ok, summary, duration, error)

    def close(self) -> None:
        """Record the closing event and total duration for this refresh run."""
        log_event(e="clos", p=self.run_id, d=round(time.time() - self.started_at, 1))


def rebuild_page(origin: str) -> None:
    """build_site.py alone, after a tick or a change made from the page."""
    run = RefreshRun(origin, REBUILD_PLAN)
    run.run_script("build_site.py", REBUILD_TIMEOUT_SECONDS)
    run.close()


def outside_run(script: str, action: Callable[[], T]) -> T:
    """Run `action` for a script started outside refresh.py and server.py (a Claude routine, a session): it logs itself.

    The journal then says why the page changed between two runs.
    """
    if os.environ.get(RUN_ENV_VAR):
        return action()
    run = RefreshRun(OUTSIDE_RUN_ORIGIN, [script])
    started, error = time.time(), ""
    log_event(e="debut", p=run.run_id, s=script)
    try:
        return action()
    # Must catch BaseException because build_site.py signals refusals via sys.exit(...), which must be logged first.
    except BaseException as caught:
        error = str(caught)[:ERROR_MAX_CHARS] or type(caught).__name__
        raise
    finally:
        log_event(e="fin", p=run.run_id, s=script, ok=not error, d=round(time.time() - started, 1), r="", x=error)
        run.close()


def log_refusal(origin: str, reason: str) -> None:
    """A request left without effect is logged too: otherwise a click on Refresh during a run leaves no trace."""
    log_event(e="refus", origine=origin, r=reason)


def _is_alive(run: RunRecord, now: float) -> bool:
    if run.pid is None or now - run.last_seen > MAX_SILENCE_SECONDS:
        return False
    try:
        os.kill(run.pid, 0)
    except PermissionError:
        return True
    except (OSError, TypeError):
        return False
    return True


def _step_state(seen: dict[str, Any] | None, alive: bool) -> str | None:
    """State of a step that left a trace: finished (ok or failed), still running, or interrupted with its run."""
    if not seen:
        return None
    if "ok" in seen:
        return "ok" if seen["ok"] else "echec"
    return "en_cours" if alive else "interrompue"


def _build_steps(run: RunRecord, last_finished: dict[str, float], alive: bool) -> list[dict[str, Any]]:
    """The steps of a run in plan order, each with its state; a step outside the plan still appears, at the end."""
    plan, seen = run.plan, run.steps_seen
    reached = max((i for i, step in enumerate(plan) if step in seen), default=-1)
    steps: list[dict[str, Any]] = []
    for index, step in enumerate(plan + [name for name in seen if name not in plan]):
        trace = seen.get(step)
        if trace:
            steps.append({"s": step, "etat": _step_state(trace, alive), **trace})
        elif alive and index > reached:
            steps.append({"s": step, "etat": "attente"})
        else:
            steps.append(SkippedStep(step=step, state="sautee", last_finished=last_finished.get(step)).to_dict())
    return steps


def _read_journal() -> tuple[list[str], str]:
    """The journal's lines and a mark that changes when the file does ("vide" when it cannot be read)."""
    try:
        with open(JOURNAL_PATH, encoding="utf-8", errors="replace") as journal_file:
            fcntl.flock(journal_file, fcntl.LOCK_SH)
            lines, status = journal_file.readlines(), os.fstat(journal_file.fileno())
        return lines, f"{status.st_mtime_ns}-{status.st_size}"
    except OSError:
        return [], "vide"


def _apply_run_event(
    run: RunRecord, kind: str, event: dict[str, Any], timestamp: float, last_finished: dict[str, float]
) -> None:
    step = event.get("s")
    if kind == "debut" and isinstance(step, str):
        run.last_seen = timestamp
        run.steps_seen[step] = {"debut": timestamp}
    elif kind == "fin" and isinstance(step, str):
        run.last_seen = timestamp
        started = {"debut": timestamp - float(event.get("d") or 0)}
        run.steps_seen.setdefault(step, started).update(
            ok=event.get("ok"), duree=event.get("d"), resume=event.get("r"), erreur=event.get("x")
        )
        last_finished[step] = timestamp
    elif kind == "clos":
        run.ended_at, run.duration = timestamp, event.get("d")
        run.steps = _build_steps(run, last_finished, False)
        run.state = "echec" if any(entry["etat"] == "echec" for entry in run.steps) else "ok"


def _fold_events(lines: list[str]) -> tuple[dict[str, RunRecord], dict[str, float]]:
    """Fold the journal's events into runs, and the time each step last finished in any run."""
    runs: dict[str, RunRecord] = {}
    last_finished: dict[str, float] = {}
    for line in lines:
        event = _parse_event(line)
        kind, run_id, time_of = event.get("e"), event.get("p"), event.get("t")
        if not isinstance(time_of, int | float) or not isinstance(kind, str):
            continue
        timestamp = float(time_of)
        if kind == "passage" and isinstance(run_id, str):
            runs[run_id] = RunRecord(
                id=run_id,
                started_at=timestamp,
                origin=event.get("origine"),
                plan=event.get("plan") or [],
                pid=event.get("pid"),
                last_seen=timestamp,
            )
        elif kind == "refus":
            key = f"refus-{time_of}"
            runs[key] = RunRecord(
                id=key,
                started_at=timestamp,
                origin=event.get("origine"),
                reason=event.get("r"),
                steps=[],
                ended_at=timestamp,
                state="refus",
            )
        elif isinstance(run_id, str) and (run := runs.get(run_id)) is not None:
            _apply_run_event(run, kind, event, timestamp, last_finished)
    return runs, last_finished


def _settle_open_runs(runs: list[RunRecord], last_finished: dict[str, float], now: float) -> list[str]:
    """Give a state to the runs never closed: running, or interrupted if their process is gone. Returns the live ids."""
    live: list[str] = []
    for run in runs:
        if run.state is not None:
            continue
        alive = _is_alive(run, now)
        run.steps = _build_steps(run, last_finished, alive)
        run.state = "en_cours" if alive else "interrompu"
        if alive:
            live.append(str(run.id))
    return live


def read_runs(version: str | None = None, count: int = DEFAULT_RUNS_SHOWN) -> dict[str, Any]:
    """The `count` latest runs, newest first, and today's in short for the timeline; only {"version"} if unchanged.

    `version` is what the page got last time: the file's mark plus the running ids, so that a poll costs nothing while
    nothing moves.
    """
    now = time.time()
    lines, mark = _read_journal()
    runs, last_finished = _fold_events(lines)
    ordered = sorted(runs.values(), key=lambda run: run.started_at)
    live = _settle_open_runs(ordered, last_finished, now)
    current_version = f"{mark}-{','.join(live)}"
    if current_version == version:
        return {"version": current_version}
    midnight = paris_now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    auto_ends = [run.ended_at for run in ordered if run.origin == "auto" and run.ended_at]
    return {
        "version": current_version,
        "maintenant": now,
        "total": len(ordered),
        "prochain": auto_ends[-1] + AUTO_INTERVAL_SECONDS if auto_ends else None,
        "jour": [
            {"t": run.started_at, "d": run.duration, "e": run.state} for run in ordered if run.started_at >= midnight
        ],
        "passages": [run.to_wire() for run in reversed(ordered[-count:])],
    }


def _load_existing_incidents(path: Path) -> list[dict[str, Any]]:
    """Read existing incident entries from `path`, returning `[]` when absent or damaged."""
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        logger.warning("incidents.json read failed (%s): %s", path, error)
        return []
    return [entry for entry in raw if isinstance(entry, dict)] if isinstance(raw, list) else []


def record_incidents(
    incidents: Sequence[tuple[str, str]],
    *,
    day_iso: str | None = None,
    incidents_path: Path | None = None,
    root: Path = ROOT,
    retention_days: int = INCIDENT_RETENTION_DAYS,
) -> list[str]:
    """Append deduplicated `(category, text)` entries to `incidents.json` and prune older entries."""
    if not incidents:
        return []
    active_day = day_iso or paris_today().isoformat()
    try:
        if incidents_path is not None:
            path = incidents_path
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            path = log_path("incidents.json", root=root, ensure=True)
        existing = _load_existing_incidents(path)
        seen = {(entry.get("date"), entry.get("rubrique"), entry.get("texte")) for entry in existing}
        added: list[str] = []
        stamp = paris_wall_now().isoformat(timespec="minutes")
        for category, text in incidents:
            if text and (active_day, category, text) not in seen:
                existing.append(IncidentEntry(date=active_day, seen_at=stamp, category=category, text=text).to_dict())
                seen.add((active_day, category, text))
                added.append(category)
        cutoff = (datetime.date.fromisoformat(active_day) - datetime.timedelta(days=retention_days)).isoformat()
        kept = [entry for entry in existing if str(entry.get("date", "")) >= cutoff]
        temporary = path.with_name(f"{path.name}.tmp")
        temporary.write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding="utf-8")
        temporary.replace(path)
        return added
    except OSError as error:
        logger.warning("incidents.json write failed: %s", error)
        return []


def record_incident(
    category: str,
    text: str,
    *,
    day_iso: str | None = None,
    incidents_path: Path | None = None,
    root: Path = ROOT,
) -> bool:
    """Append one deduplicated incident entry to `incidents.json`; return True if newly added."""
    return bool(record_incidents([(category, text)], day_iso=day_iso, incidents_path=incidents_path, root=root))
