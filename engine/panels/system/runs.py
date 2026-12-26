"""Steps of a routine's last run: refresh journal, step reports and the automatic deployments."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.paths import log_path
from panels.system.shared import REPO_NAME, _epoch, _parsed_once, _present

DETAIL_MAX_CHARS = 200
MAX_REPORT_FILE_BYTES = 65536
ACTION_MAX_CHARS = 40
FAILED_STEP_MAX_CHARS = 40
MANUAL_STEPS_KEPT = 10
COMMIT_LOG_FIELDS = 3
SHORT_COMMIT_CHARS = 7
STALE_REPORT = 120


REFRESH_LOG = log_path("actualisations.log")


REFRESH_SILENCE = 600


REFRESH_STEPS = {
    "collectors/gmail.py": "google",
    "collectors/groceries.py": "google",
    "collectors/agenda.py": "google",
    "collectors/calendar_workouts.py": "google",
    "collectors/freelance.py": "google",
    "write_brief.py": "texts",
    "build_site.py": "page",
    "collectors/daily_recap.py": "recap",
}


REFRESH_OTHER = (
    "web"
)


STEP_ORDER = {"failed": 0, "running": 1, "ok": 2, "waiting": 3, "skipped": 4}


_NO_END: Any = object()


@dataclass(slots=True)
class WorkflowStep:
    """One step of a workflow run on the Système screen; `detail` (None when absent) says why it failed."""

    state: str
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the keys the Système screen reads, `detail` only when there is one."""
        return {"state": self.state, **({"detail": self.detail} if self.detail is not None else {})}


@dataclass(slots=True)
class WorkflowRun:
    """The last run of a routine: where it was read (`journal`, `report` or `deploy`), when, and its steps."""

    source: str
    time: Any
    steps: dict[str, dict[str, Any]] = field(default_factory=dict)
    end: Any = _NO_END

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the keys the Système screen reads."""
        payload: dict[str, Any] = {"source": self.source, "time": self.time}
        if self.end is not _NO_END:
            payload["end"] = self.end
        payload["steps"] = self.steps
        return payload


def _step(state: str, detail: Any = None) -> dict[str, Any]:
    """One step of a workflow run: its state and, when given, a detail capped at 200 characters."""
    return WorkflowStep(state, str(detail)[:DETAIL_MAX_CHARS] if detail else None).to_dict()


def _refresh_parse(text: str) -> dict[str, Any] | None:
    """The last full passage of actualiser.py in the refresh journal (actualisations.log): its start, end, plan and each script's result."""
    events = []
    for line in text.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if isinstance(ev, dict) and isinstance(ev.get("t"), (int, float)):
            events.append(ev)
    pid = next(
        (
            ev.get("p")
            for ev in reversed(events)
            if ev.get("e") == "passage" and ev.get("origine") in ("auto", "demande")
        ),
        None,
    )
    if not pid:
        return None
    run: dict[str, Any] = {"scripts": {}, "plan": [], "start": None, "end": None, "seen": None}
    for ev in events:
        if ev.get("p") != pid:
            continue
        run["seen"] = ev["t"]
        if ev.get("e") == "passage":
            run.update(start=ev["t"], plan=[x for x in ev.get("plan") or [] if isinstance(x, str)])
        elif ev.get("e") == "debut" and isinstance(ev.get("s"), str):
            run["scripts"][ev["s"]] = {"ok": None}
        elif ev.get("e") == "fin" and isinstance(ev.get("s"), str):
            run["scripts"][ev["s"]] = {
                "ok": bool(ev.get("ok")),
                "error": (ev.get("x") or "") if not ev.get("ok") else "",
            }
        elif ev.get("e") == "clos":
            run["end"] = ev["t"]
    return run


def refresh_run(now: float) -> dict[str, Any] | None:
    """Steps of the last passage of dashboard-refresh, from its per-script journal: a step failed when one of its scripts failed."""
    run = _parsed_once(REFRESH_LOG, _refresh_parse)
    if not run or not run["start"]:
        return None
    alive = not run["end"] and now - (run["seen"] or 0) <= REFRESH_SILENCE
    reached = max((i for i, s in enumerate(run["plan"]) if s in run["scripts"]), default=-1)
    steps: dict[str, dict[str, Any]] = {}
    for i, script in enumerate(run["plan"] + [s for s in run["scripts"] if s not in run["plan"]]):
        if script in REFRESH_STEPS:
            sid = REFRESH_STEPS[script]
        elif script.startswith("collecte-"):
            sid = REFRESH_OTHER
        else:
            continue
        r = run["scripts"].get(script)
        if r is None:
            state, detail = ("waiting" if alive and i > reached else "skipped"), None
        elif r["ok"] is None:
            state, detail = ("running", None) if alive else ("failed", script + " : interrompu")
        elif r["ok"]:
            state, detail = "ok", None
        else:
            state, detail = "failed", script + (" : " + r["error"] if r["error"] else "")
        old = steps.get(sid)
        if not old or STEP_ORDER[state] < STEP_ORDER[old["state"]]:
            steps[sid] = _step(state, detail)
    return WorkflowRun(
        source="journal",
        time=int(run["start"]),
        end=int(run["end"]) if run["end"] else None,
        steps=steps,
    ).to_dict()


def status_report(entry: dict[str, Any], last_start: float | None) -> dict[str, Any] | None:
    """The step report a routine writes itself (registry key status_file): {"time", "steps": {"<step id>": "ok" | "failed: <message>" | "skipped" | "running"}}."""
    path = entry.get("status_file")
    if not path:
        return None
    try:
        p = Path(path)
        if p.stat().st_size > MAX_REPORT_FILE_BYTES:
            return None
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    t = _epoch(d.get("time")) if isinstance(d, dict) else None
    if not t or not isinstance(d.get("steps"), dict) or (last_start and t < last_start - STALE_REPORT):
        return None
    ids = {x.get("id") for x in entry.get("workflow") or [] if isinstance(x, dict)}
    steps = {}
    for k, v in d["steps"].items():
        if k not in ids or not isinstance(v, str):
            continue
        state, _, message = v.partition(":")
        state = state.strip()
        if state in ("ok", "skipped", "running", "failed"):
            steps[k] = _step(state, message.strip() if state == "failed" else None)
    return WorkflowRun(source="report", time=t, steps=steps).to_dict()


LOG_LINE = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d) ([a-z][a-z0-9-]*) ([0-9a-f]{7}) (.+)")


def _deploy_parse(text: str) -> dict[str, dict[str, Any]]:
    """Last deployment of each repository in /var/log/deploy.log (deploy-apply of server/deployer.sh): action, duration, installers run, what is left to apply by hand, and the installer that failed."""
    blocks: dict[str, dict[str, Any]] = {}
    cur: dict[str, Any] = {"installers": []}
    for line in text.splitlines():
        m = LOG_LINE.fullmatch(line)
        if m:
            when, repo, short, msg = m.groups()
            if msg.startswith("applying"):
                cur = {"installers": [], "action": msg[len("applying") :].strip(" ()")[:ACTION_MAX_CHARS]}
            elif msg.startswith(("ok", "failed")):
                b = blocks[repo] = {"commit": short, **cur}
                n = re.search(r" in (\d+) s", msg)
                if n:
                    b["seconds"] = int(n.group(1))
                if msg.startswith("ok"):
                    if "to apply by hand:" in msg:
                        b["manual"] = [
                            x
                            for x in msg.split("to apply by hand:", 1)[1].split()
                            if re.fullmatch(r"[A-Za-z0-9._/-]{1,80}", x)
                        ][:MANUAL_STEPS_KEPT]
                elif msg.startswith("failed: "):
                    b["failed_at"] = msg[len("failed: ") :].split()[0][:FAILED_STEP_MAX_CHARS]
                cur = {"installers": []}
            continue
        if line.startswith("  "):
            s = line.strip()
            if s.startswith("installers run:"):
                cur["installers"] = [
                    x
                    for x in s[len("installers run:") :].split()
                    if re.fullmatch(r"[a-z][a-z0-9-]{0,40}", x) and x != "none"
                ]
            elif re.fullmatch(r"[a-z][a-z0-9-]{0,40} failed", s):
                cur["failed_at"] = s.split()[0]
    return blocks


def read_deploys(conf: dict[str, Any]) -> list[dict[str, Any]]:
    """What the automatic deployment applied, per repository: /var/lib/home-server/deploy/<repo> (formerly /var/lib/deploy) holds "<commit> <ISO time> <ok|failed|baseline>", completed from the log; in the deployer's order (/etc/home-server/deploy-repos)."""
    results = Path(_present(conf.get("results") or "/var/lib/home-server/deploy"))
    log = _parsed_once(_present(conf.get("log") or "/var/log/deploy.log"), _deploy_parse) or {}
    try:
        order = [
            row.split("|")[0]
            for row in Path("/etc/home-server/deploy-repos").read_text(encoding="utf-8").splitlines()
            if row and not row.startswith("#")
        ]
    except OSError:
        order = []
    try:
        names = [f.name for f in results.iterdir() if REPO_NAME.fullmatch(f.name)]
    except OSError:
        return []
    repos = []
    for name in sorted(names, key=lambda n: (order.index(n) if n in order else len(order), n)):
        try:
            parts = (results / name).read_text(encoding="utf-8").split()
        except OSError:
            continue
        if len(parts) < COMMIT_LOG_FIELDS or not re.fullmatch(r"[0-9a-f]{40}", parts[0]):
            continue
        r = {
            "repo": name,
            "commit": parts[0][:SHORT_COMMIT_CHARS],
            "time": _epoch(parts[1]),
            "result": parts[2] if parts[2] in ("ok", "failed", "baseline") else "unknown",
        }
        b = log.get(name) or {}
        if b.get("commit") == r["commit"]:
            r.update({k: b[k] for k in ("action", "seconds", "installers", "manual", "failed_at") if b.get(k)})
        repos.append(r)
    return repos


def deploy_run(repos: list[dict[str, Any]], unit_status: str | None) -> dict[str, Any] | None:
    """Steps of deploy-watch: reading GitHub fails with the unit; applying fails while the last deployment of a repository failed."""
    if not repos:
        return None
    latest = max(repos, key=lambda r: r["time"] or 0)
    failed = [r for r in repos if r["result"] == "failed"]
    steps = {"fetch": _step("failed" if unit_status == "failed" else "ok")}
    if failed:
        steps["apply"] = _step(
            "failed",
            " ; ".join(
                r["repo"] + " " + r["commit"] + (" : " + r["failed_at"] if r.get("failed_at") else "") for r in failed
            ),
        )
    else:
        steps["apply"] = _step("ok")
    return WorkflowRun(source="deploy", time=latest["time"], steps=steps).to_dict()
