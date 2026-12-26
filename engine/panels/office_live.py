"""Live readings of the office view: what each model and the server's processor are doing right now, and for whom."""

from __future__ import annotations

import json
import os
import pwd
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from core.local_ai import MACHINE_MODEL_URL
from core.owner import owner
from panels.office_work import server_work

MODEL_PORT = 11234
SERVER_SLOTS_URL = MACHINE_MODEL_URL + "/slots"
MAC_METRICS_URL = f"http://{owner().mac.host}:11234/metrics"
READ_TIMEOUT_SECONDS = 0.5
MAC_RETRY_SECONDS = 20
MAX_METRICS_BYTES = 131072
TCP_ESTABLISHED = "01"
TCP_STATE_FIELD, TCP_REMOTE_FIELD, TCP_UID_FIELD, TCP_INODE_FIELD = 3, 2, 7, 9
UNIT_IN_CGROUP = re.compile(r"([\w@.\\-]+\.service)(?:/|$)")
UNKNOWN_CALLER = "Origine inconnue"
ACCOUNT_LABELS = {"orca": "Agents des tickets", "routines": "Routines", **owner().server.accounts}

_mac_retry: dict[str, float] = {"at": 0.0}


@dataclass(slots=True)
class ServerModel:
    """Progress of the server model's current call."""

    available: bool = False
    busy: int | None = None
    total: int | None = None
    call: int | None = None
    prompt_tokens: int | None = None
    decoded: int | None = None
    limit: int | None = None


@dataclass(slots=True)
class MacModel:


    available: bool = False
    running: int | None = None
    waiting: int | None = None
    tokens: int | None = None
    gpu: int | None = None
    memory_mb: int | None = None
    finished: int | None = None


@dataclass(slots=True)
class ModelClient:
    """One established connection to the server model."""

    uid: int
    inode: str


@dataclass(slots=True)
class LiveCaller:
    """Who holds a connection to the server model: a routine when its unit is readable, else its account."""

    label: str
    routine: str | None


def parse_slots(slots: Any) -> ServerModel:
    """Aggregate the slots of llama-server; ValueError when the shape is not the expected one."""
    if not isinstance(slots, list) or not all(
        isinstance(slot, dict) and isinstance(slot.get("is_processing"), bool) for slot in slots
    ):
        raise ValueError("unexpected slots")
    busy = [slot for slot in slots if slot["is_processing"]]
    model = ServerModel(available=True, busy=len(busy), total=len(slots))
    shown = busy[0] if busy else (slots[0] if slots else {})
    model.call = shown.get("id_task")
    if busy:
        tokens = shown.get("next_token")
        first = tokens[0] if isinstance(tokens, list) and tokens else tokens if isinstance(tokens, dict) else {}
        model.prompt_tokens = shown.get("n_prompt_tokens")
        model.decoded = first.get("n_decoded")
        limit = (shown.get("params") or {}).get("n_predict")
        model.limit = limit if isinstance(limit, int) and limit > 0 else None
    return model


def server_model() -> ServerModel:
    """Read the server model's slots; unavailable when it does not answer."""
    try:
        with urllib.request.urlopen(SERVER_SLOTS_URL, timeout=READ_TIMEOUT_SECONDS) as response:
            return parse_slots(json.load(response))
    except (OSError, ValueError, AttributeError):
        return ServerModel()


def parse_mac_metrics(metrics: str) -> MacModel:
    """Read the gauges of mlx-serve; ValueError without the request gauges."""

    def gauge(name: str) -> int | None:
        match = re.search(rf"^{name}\s+(\d+)(?:\.\d+)?\s*$", metrics, re.MULTILINE)
        return int(match.group(1)) if match else None

    running, waiting = gauge("vllm:num_requests_running"), gauge("vllm:num_requests_waiting")
    if running is None or waiting is None:
        raise ValueError("missing request gauges")
    return MacModel(
        available=True,
        running=running,
        waiting=waiting,
        tokens=gauge("mlx_serve:generation_tokens_live"),
        gpu=gauge("mlx_serve:gpu_utilization_pct"),
        memory_mb=gauge("mlx_serve:memory_mb"),
        finished=gauge("vllm:request_success_total"),
    )


def mac_model(now: float) -> MacModel:

    if now < _mac_retry["at"]:
        return MacModel()
    url = os.environ.get("DASHBOARD_MAC_MLX_METRICS", MAC_METRICS_URL)
    try:
        with urllib.request.urlopen(url, timeout=READ_TIMEOUT_SECONDS) as response:
            return parse_mac_metrics(response.read(MAX_METRICS_BYTES).decode("utf-8"))
    except (OSError, ValueError):
        _mac_retry["at"] = now + MAC_RETRY_SECONDS
        return MacModel()


def parse_clients(table: str, port: int = MODEL_PORT) -> list[ModelClient]:
    """Established client sockets towards `port`, from the text of /proc/net/tcp."""
    wanted = f"{port:04X}"
    clients = []
    for line in table.splitlines()[1:]:
        fields = line.split()
        if len(fields) <= TCP_INODE_FIELD or fields[TCP_STATE_FIELD] != TCP_ESTABLISHED:
            continue
        if fields[TCP_REMOTE_FIELD].rsplit(":", 1)[-1] == wanted:
            clients.append(ModelClient(int(fields[TCP_UID_FIELD]), fields[TCP_INODE_FIELD]))
    return clients


def unit_of_cgroup(text: str) -> str | None:
    """The systemd service a /proc/<pid>/cgroup names, None for a process outside any service."""
    units = UNIT_IN_CGROUP.findall(text)
    return units[-1] if units else None


def _process_of(inode: str, proc: Path) -> int | None:
    """The process that holds a socket, among those this account may read."""
    target = f"socket:[{inode}]"
    for folder in proc.iterdir():
        if not folder.name.isdigit():
            continue
        try:
            if any(os.readlink(link) == target for link in (folder / "fd").iterdir()):
                return int(folder.name)
        except OSError:
            continue
    return None


def _account_name(uid: int) -> str | None:
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return None


def name_caller(unit: str | None, account: str | None, labels: dict[str, str]) -> LiveCaller:
    """Name a caller by its routine when the registry knows its unit, else by its account."""
    if unit and unit in labels:
        return LiveCaller(labels[unit], unit)
    if account:
        return LiveCaller(ACCOUNT_LABELS.get(account, account), None)
    return LiveCaller(UNKNOWN_CALLER, None)


def model_callers(labels: dict[str, str], proc: Path = Path("/proc")) -> list[LiveCaller]:
    """Who is connected to the server model, this process excepted; empty when nothing can be read."""
    callers: dict[str, LiveCaller] = {}
    for name in ("tcp", "tcp6"):
        try:
            clients = parse_clients((proc / "net" / name).read_text(encoding="ascii"))
        except (OSError, ValueError):
            continue
        for client in clients:
            unit = None
            if client.uid == os.getuid():
                pid = _process_of(client.inode, proc)
                if pid == os.getpid():
                    continue
                unit = _unit_of_process(pid, proc) if pid else None
            caller = name_caller(unit, _account_name(client.uid), labels)
            callers[caller.label] = caller
    return list(callers.values())


def _unit_of_process(pid: int, proc: Path) -> str | None:
    try:
        return unit_of_cgroup((proc / str(pid) / "cgroup").read_text(encoding="utf-8"))
    except OSError:
        return None


def labels_of(services: Iterable[dict[str, Any]]) -> dict[str, str]:
    """Label of each registered unit."""
    return {str(s["id"]): str(s.get("label") or s["id"]) for s in services if s.get("id")}


def live_state(
    system: dict[str, Any], gpu: Callable[[], dict[str, Any] | None], cpu_temp: Callable[[], float | None]
) -> dict[str, Any]:

    server = server_model()
    labels = labels_of(system.get("services") or [])
    callers = model_callers(labels) if server.busy else []
    return {
        "now": time.time(),
        "server": asdict(server),
        "work": asdict(server_work(labels, cpu_temp())),
        "gpu": gpu(),
        "mac": asdict(mac_model(time.monotonic())),
        "callers": [asdict(caller) for caller in callers],
    }
