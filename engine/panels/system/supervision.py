"""Supervision of the host: open alerts, power use, processor, temperatures and graphics card."""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.owner import owner
from panels.system.shared import _epoch, _run

MAX_ENERGY_FILE_BYTES = 262144
ENERGY_MEASURED_MAX_CHARS = 300
ENERGY_HISTORY_DAYS = 31
WATTS_DECIMALS = 3
CPU_IDLE_INDEX = 3
CPU_IOWAIT_INDEX = 4
CPU_SAMPLE_MAX_AGE_SECONDS = 60
CPU_SAMPLE_GAP_SECONDS = 0.2
PERCENT = 100
PERCENT_DECIMALS = 1
MILLIDEGREES_PER_DEGREE = 1000
NVIDIA_SMI_TIMEOUT_SECONDS = 5
GPU_FIELD_COUNT = 6
GPU_TEMP_INDEX = 1
GPU_UTIL_INDEX = 2
GPU_MEM_USED_INDEX = 3
GPU_MEM_TOTAL_INDEX = 4
GPU_POWER_INDEX = 5
LOADAVG_VALUES = 3
BYTES_PER_KIB = 1024
GPU_TTL = 15


_gpu: dict[str, Any] = {"t": 0.0, "data": None}


_cpu: dict[str, Any] = {"t": 0.0, "sample": None, "percent": None}


ALERT_TEXTS = {
    "disk-": "Disque système presque plein",
    "disk-boot": "Partition /boot presque pleine",
    "disk-srv-timemachine": "Disque Time Machine presque plein",
    "smart-crucial": "Disque Crucial : santé à vérifier",
    "smart-kingston": "Disque Kingston : santé à vérifier",
    "time-machine": "Pas de sauvegarde Time Machine du Mac depuis 3 jours",
    "timer-power-meter": "Mesure de la consommation : minuterie arrêtée ou dernier passage en échec",
    "service-dashboard-server": "Page du Dashboard arrêtée",
    "service-car-bridge": "Pont voiture arrêté",
    "timer-mail-sorting": "Tri des mails : minuterie arrêtée ou dernier passage en échec",
    "timer-outlook-sorting": "Passage Outlook : minuterie arrêtée ou dernier passage en échec",
    "timer-file-sorting": "Tri des fichiers : minuterie arrêtée ou dernier passage en échec",
    "timer-vat-check": "Contrôle TVA : minuterie arrêtée ou dernier passage en échec",
    "timer-dashboard-refresh": "Actualisation du Dashboard : minuterie arrêtée ou dernier passage en échec",
    "timer-dashboard-backup": "Sauvegarde des relevés : minuterie arrêtée ou dernier passage en échec",
    "timer-dashboard-morning": "Routine Claude du matin : minuterie arrêtée ou dernier passage en échec",
    "timer-claude-morning": "Session Claude de 6 h 30 : minuterie arrêtée ou dernier passage en échec",
    "timer-deploy-watch": "Mise en production automatique : minuterie arrêtée ou dernier passage en échec",
    "vps-backup": "Pas de sauvegarde vers le VPS depuis 2 jours",
    "service-beszel-hub": "Beszel arrêté",
    "service-beszel-agent": "Agent Beszel arrêté",
    "mount-icloud-mount": "iCloud Drive n’est plus monté sur le serveur",
    "icloud-reconnect": "Reconnexion iCloud à faire avant 5 jours",
    "mount-google-drive-mount": "Google Drive n’est plus monté sur le serveur",
    "service-google-bridge": "Pont Google des assistants arrêté",
    "service-homebridge": "Homebridge arrêté",
    "service-chromecast-bridge": "Pont Chromecast arrêté",
    "service-tv-wake": "Réveil de la TV arrêté",
    "homebridge-folder": "Dossier de Homebridge de nouveau lisible par tous les comptes",
    "service-local-llm": "Modèle local arrêté",
    **owner().server.alerts,
}


ALERT_UNITS = {
    "vps-backup": "vps-backup.service",
    "icloud-reconnect": "icloud-mount.service",
    "homebridge-folder": "homebridge.service",
    "time-machine": "smbd.service",
}


def read_power(path: str | Path) -> dict[str, Any] | None:
    """Power use of the server (power-meter.service): watts now (CPU and GPU measured, the rest estimated), today's kWh, averages, the projection over a year, and the last days."""
    try:
        p = Path(path)
        if p.stat().st_size > MAX_ENERGY_FILE_BYTES:
            return None
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None

    def num(x: Any) -> float | None:
        """A non-negative number rounded to 3 decimals, or None for anything else (booleans included)."""
        return (
            round(float(x), WATTS_DECIMALS)
            if isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0
            else None
        )

    w, avg, pr = d.get("watts") or {}, d.get("average_watts") or {}, d.get("projection") or {}
    if not isinstance(w, dict) or not isinstance(avg, dict) or not isinstance(pr, dict):
        return None
    out: dict[str, Any] = {
        "time": _epoch(d.get("time")) or int(p.stat().st_mtime),
        "watts": {k: num(w.get(k)) for k in ("cpu", "gpu", "wall_estimate")},
        "today_kwh": num(d.get("today_kwh")),
        "average_watts": {k: num(avg.get(k)) for k in ("24h", "7d")},
        "projection": {k: num(pr.get(k)) for k in ("kwh_per_year", "eur_per_year", "price_eur_per_kwh")},
        "measured": str(d.get("measured") or "")[:ENERGY_MEASURED_MAX_CHARS],
        "estimates": {
            k: num((d.get("estimates") or {}).get(k)) if isinstance(d.get("estimates"), dict) else None
            for k in ("rest_watts", "psu_efficiency")
        },
        "days": [
            {"date": x["date"], "kwh": num(x.get("kwh"))}
            for x in (d.get("days") or [])[-ENERGY_HISTORY_DAYS:]
            if isinstance(x, dict) and re.fullmatch(r"\d{4}-\d\d-\d\d", str(x.get("date")))
        ],
    }
    return out if out["watts"]["wall_estimate"] is not None or out["today_kwh"] is not None else None


@dataclass(slots=True)
class ServerAlert:
    """An open alert of server-monitor (English wire keys)."""

    alert_id: str
    text: str | None
    since: int | None
    unit: str | None
    kind: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "id": self.alert_id,
            "text": self.text,
            "since": self.since,
            "unit": self.unit,
            "kind": self.kind,
        }


@dataclass(slots=True)
class DiskUsage:
    """Usage of one supervised disk (English wire keys)."""

    path: str
    label: str
    total: int
    used: int
    percent: float | None
    warn: Any
    alert: Any
    temp: Any

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "path": self.path,
            "label": self.label,
            "total": self.total,
            "used": self.used,
            "percent": self.percent,
            "warn": self.warn,
            "alert": self.alert,
            "temp": self.temp,
        }


def read_alerts(path: str | Path) -> dict[str, Any]:
    """Open alerts of server-monitor: [{"id", "text", "since", "unit"}]; known is False when the list is not published yet."""
    p = Path(path)
    try:
        lines = p.read_text(encoding="utf-8").splitlines()
        updated = int(p.stat().st_mtime)
    except OSError:
        return {"known": False, "items": []}
    items = []
    for line in lines:
        name, _, since_text = line.strip().partition("\t")
        if not re.fullmatch(r"[A-Za-z0-9._@-]{1,120}", name):
            continue
        unit = None
        for prefix in ("service-", "timer-", "mount-"):
            if name.startswith(prefix):
                unit = name[len(prefix) :] + ".service"
        try:
            since: int | None = int(float(since_text))
        except ValueError:
            since = None
        items.append(
            ServerAlert(
                alert_id=name,
                text=ALERT_TEXTS.get(name),
                since=since,
                unit=unit or ALERT_UNITS.get(name),
                kind=name.split("-", 1)[0],
            ).to_dict()
        )
    return {"known": True, "updated": updated, "items": items}


def _cpu_percent() -> float | None:
    """CPU use since the previous reading (sampled over 0.2 s when there is none recent)."""

    def sample() -> tuple[int, int]:
        """One reading of /proc/stat: (total jiffies, idle jiffies), iowait counted as idle."""
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:]]
        return sum(v), v[CPU_IDLE_INDEX] + (v[CPU_IOWAIT_INDEX] if len(v) > CPU_IOWAIT_INDEX else 0)

    try:
        now, prev = time.monotonic(), _cpu["sample"]
        if not prev or now - _cpu["t"] > CPU_SAMPLE_MAX_AGE_SECONDS:
            prev = sample()
            time.sleep(CPU_SAMPLE_GAP_SECONDS)
        cur = sample()
        total, idle = cur[0] - prev[0], cur[1] - prev[1]
        if total > 0:
            _cpu["percent"] = round(PERCENT * (total - idle) / total, PERCENT_DECIMALS)
        _cpu.update(t=now, sample=cur)
    except (OSError, ValueError, IndexError):
        pass
    return _cpu["percent"]


def _temperatures() -> dict[str, float]:
    """CPU (k10temp, coretemp) and SSD (nvme) temperatures from hwmon, in °C."""
    temps = {}
    for d in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        try:
            name = (d / "name").read_text().strip()
        except OSError:
            continue
        role = {"k10temp": "cpu", "coretemp": "cpu", "zenpower": "cpu", "nvme": "ssd"}.get(name)
        if not role or role in temps:
            continue
        best = None
        for f in sorted(d.glob("temp*_input")):
            try:
                value = int(f.read_text()) / MILLIDEGREES_PER_DEGREE
                label = (
                    (d / f.name.replace("_input", "_label")).read_text().strip()
                    if (d / f.name.replace("_input", "_label")).exists()
                    else ""
                )
            except (OSError, ValueError):
                continue
            if best is None or label in ("Tctl", "Tdie", "Composite") or label.startswith("Package"):
                best = value
                if label in ("Tctl", "Tdie", "Composite") or label.startswith("Package"):
                    break
        if best is not None:
            temps[role] = round(best, 1)
    return temps


def cpu_temperature() -> float | None:
    """Processor temperature in °C, None without a known sensor."""
    return _temperatures().get("cpu")


def gpu_state(max_age: float = GPU_TTL) -> dict[str, Any] | None:
    """Name, temperature, use, memory and power of the first NVIDIA card, read at most `max_age` seconds ago; None without nvidia-smi."""
    if time.monotonic() - _gpu["t"] < max_age:
        return _gpu["data"]
    data = None
    exe = shutil.which("nvidia-smi")
    if exe:
        out = _run(
            [
                exe,
                "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw",
                "--format=csv,noheader,nounits",
            ],
            NVIDIA_SMI_TIMEOUT_SECONDS,
        )
        if out and out.strip():
            f = [x.strip() for x in out.strip().splitlines()[0].split(",")]

            def num(x: str | None) -> float | None:
                """A plain decimal as float, or None when the field is empty or not numeric."""
                return float(x) if x is not None and re.fullmatch(r"[\d.]+", x) else None

            if len(f) >= GPU_FIELD_COUNT:
                data = {
                    "name": f[0].replace("NVIDIA GeForce ", ""),
                    "temp": num(f[GPU_TEMP_INDEX]),
                    "util": num(f[GPU_UTIL_INDEX]),
                    "mem_used": num(f[GPU_MEM_USED_INDEX]),
                    "mem_total": num(f[GPU_MEM_TOTAL_INDEX]),
                    "power": num(f[GPU_POWER_INDEX]),
                }
    _gpu.update(t=time.monotonic(), data=data)
    return data


def resources(registry: dict[str, Any]) -> dict[str, Any]:
    """Supervision readings, each part independent: a failing sensor leaves its value at None."""
    r: dict[str, Any] = {"cpu": {}, "memory": None, "disks": [], "gpu": None, "host": {}}
    try:
        load = [float(x) for x in Path("/proc/loadavg").read_text().split()[:LOADAVG_VALUES]]
        r["cpu"].update(load=load, cores=os.cpu_count())
    except (OSError, ValueError):
        pass
    r["cpu"]["percent"] = _cpu_percent()
    temps = _temperatures()
    r["cpu"]["temp"] = temps.get("cpu")
    try:
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            k, _, v = line.partition(":")
            info[k] = int(v.split()[0]) * BYTES_PER_KIB
        total, avail = info["MemTotal"], info.get("MemAvailable", info.get("MemFree", 0))
        r["memory"] = {
            "total": total,
            "used": total - avail,
            "percent": round(PERCENT * (total - avail) / total, PERCENT_DECIMALS),
        }
    except (OSError, ValueError, KeyError, ZeroDivisionError):
        pass
    for disk in ((registry or {}).get("supervision") or {}).get("disks") or []:
        try:
            st = os.statvfs(disk["path"])
        except (OSError, KeyError):
            continue
        used, avail = (st.f_blocks - st.f_bfree) * st.f_frsize, st.f_bavail * st.f_frsize
        r["disks"].append(
            DiskUsage(
                path=disk["path"],
                label=disk.get("label") or disk["path"],
                total=st.f_blocks * st.f_frsize,
                used=used,
                percent=round(PERCENT * used / (used + avail), PERCENT_DECIMALS) if used + avail else None,
                warn=disk.get("warn"),
                alert=disk.get("alert"),
                temp=temps.get("ssd") if disk["path"] == "/" else None,
            ).to_dict()
        )
    r["gpu"] = gpu_state()
    try:
        up = float(Path("/proc/uptime").read_text().split()[0])
        r["host"].update(uptime=int(up), boot=int(time.time() - up))
    except (OSError, ValueError):
        pass
    try:
        rel = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
        r["host"]["os"] = rel.get("PRETTY_NAME", "").strip('"')
    except OSError:
        pass
    r["host"]["name"] = os.uname().nodename
    return r
