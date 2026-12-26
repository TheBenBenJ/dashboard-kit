"""What the server's processor is doing, for the office view: how busy it is and which services keep it busy."""

from __future__ import annotations

import os
import pwd
import re
import threading
import time
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

CGROUP_ROOT = Path("/sys/fs/cgroup")
USAGE_LINE = re.compile(r"^usage_usec (\d+)$", re.MULTILINE)
USER_SLICE = re.compile(r"user-(\d+)\.slice")
WINDOW_SECONDS = 12
MIN_WINDOW_SECONDS = 3
MIN_SAMPLE_GAP_SECONDS = 1
WORKER_MIN_CORES = 0.2
USEC_PER_SECOND = 1_000_000
CORES_DECIMALS = 2
PERCENT = 100
PERCENT_DECIMALS = 1
UNIT_LABELS = {"orca-server.service": "Agents des tickets"}


@dataclass(slots=True)
class CpuSample:
    """Processor time used so far, in microseconds: by the whole machine and by each unit."""

    at: float
    total: int
    units: dict[str, int]


@dataclass(slots=True)
class Worker:
    """A service, or a person's session, that keeps the processor busy."""

    label: str
    cores: float


@dataclass(slots=True)
class ServerWork:
    """Use of the processor over the last seconds; unavailable until it has been observed long enough."""

    available: bool = False
    percent: float | None = None
    cores: int | None = None
    temp: float | None = None
    workers: list[Worker] = field(default_factory=list)


def parse_usage(text: str) -> int:
    """Processor time in a cgroup's cpu.stat; ValueError without it."""
    match = USAGE_LINE.search(text)
    if not match:
        raise ValueError("no usage_usec")
    return int(match.group(1))


def read_sample(now: float, root: Path = CGROUP_ROOT) -> CpuSample | None:
    """Read every unit's counter; None on a machine without cgroups."""
    try:
        total = parse_usage((root / "cpu.stat").read_text(encoding="ascii"))
    except (OSError, ValueError):
        return None
    units = {}
    for folder in (*root.glob("system.slice/*.service"), *root.glob("user.slice/user-*.slice")):
        try:
            units[folder.name] = parse_usage((folder / "cpu.stat").read_text(encoding="ascii"))
        except (OSError, ValueError):
            continue
    return CpuSample(now, total, units)


def unit_usage(samples: Iterable[CpuSample]) -> dict[str, int]:
    """Processor time of each unit between the first and the last sample, those started or ended in between included."""
    used: dict[str, int] = {}
    for before, after in pairwise(samples):
        for unit, count in after.units.items():
            start = before.units.get(unit, 0)
            used[unit] = used.get(unit, 0) + (count - start if count >= start else count)
    return used


def unit_label(unit: str, labels: dict[str, str]) -> str:
    """The registry's label of a unit, or the account of a session."""
    session = USER_SLICE.fullmatch(unit)
    if session:
        try:
            return f"Session {pwd.getpwuid(int(session.group(1))).pw_name}"
        except KeyError:
            return "Session ouverte"
    return UNIT_LABELS.get(unit) or labels.get(unit) or unit.removesuffix(".service")


def measure(samples: list[CpuSample], cores: int, labels: dict[str, str]) -> ServerWork:
    """Use of the processor over these samples, its busiest units first."""
    seconds = samples[-1].at - samples[0].at if samples else 0
    if seconds < MIN_WINDOW_SECONDS or cores < 1:
        return ServerWork()
    share = {unit: used / USEC_PER_SECOND / seconds for unit, used in unit_usage(samples).items()}
    busy = sorted((unit for unit in share if share[unit] >= WORKER_MIN_CORES), key=lambda unit: -share[unit])
    machine = (samples[-1].total - samples[0].total) / USEC_PER_SECOND / seconds
    return ServerWork(
        available=True,
        percent=round(min(PERCENT, PERCENT * machine / cores), PERCENT_DECIMALS),
        cores=cores,
        workers=[Worker(unit_label(unit, labels), round(share[unit], CORES_DECIMALS)) for unit in busy],
    )


class WorkMeter:
    """Keeps the samples of the last seconds; shared by every viewer of the office."""

    def __init__(self, root: Path = CGROUP_ROOT) -> None:
        self._root = root
        self._samples: deque[CpuSample] = deque()
        self._lock = threading.Lock()

    def read(self, labels: dict[str, str], now: float) -> ServerWork:
        """Take a sample, forget the old ones and measure."""
        with self._lock:
            if not self._samples or now - self._samples[-1].at >= MIN_SAMPLE_GAP_SECONDS:
                sample = read_sample(now, self._root)
                if sample is None:
                    return ServerWork()
                self._samples.append(sample)
            while now - self._samples[0].at > WINDOW_SECONDS:
                self._samples.popleft()
            samples = list(self._samples)
        return measure(samples, os.cpu_count() or 0, labels)


_METER = WorkMeter()


def server_work(labels: dict[str, str], temp: float | None) -> ServerWork:
    """The processor's use right now, with the temperature read by the caller."""
    work = _METER.read(labels, time.monotonic())
    work.temp = temp
    return work
