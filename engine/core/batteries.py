"""Shared Mac, relayed, and stored device battery readers.

Provides stdlib-only helpers so both `api/` routes and `collectors/batteries.py` can read local macOS
(`pmset`, `ioreg`, `system_profiler`), relayed Linux, and stored `batteries.json` readings without upward
layer imports or import-time directory creation.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import plistlib
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.parsers.expat import ExpatError

from core.paths import store_path

logger = logging.getLogger(__name__)

BATTERY_COMMAND_TIMEOUT_SECONDS = 8
BATTERY_RELAY_FRESH_SECONDS = 900  # a relayed reading older than 15 min counts as disconnected
BATTERY_ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, ExpatError)

BATTERY_TYPES: dict[str, str] = {
    "Keyboard": "clavier",
    "Mouse": "souris",
    "Trackpad": "souris",
    "Headphones": "casque",
    "Headset": "casque",
    "Gamepad": "manette",
}
BATTERY_NAME_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"remote|t[ée]l[ée]commande", "telecommande"),
    (r"iphone", "telephone"),
    (r"ipad", "tablette"),
    (r"watch|forerunner|fenix|garmin", "montre"),
    (r"keyboard|clavier", "clavier"),
    (r"mouse|souris|trackpad", "souris"),
    (r"airpods|beats|headphone|headset|casque|buds", "casque"),
    (r"xbox|dualsense|dualshock|controller|manette", "manette"),
)

CommandRunner = Callable[..., bytes]


@dataclass(slots=True)
class BluetoothBattery:
    """One paired Bluetooth device in the battery list of the Home screen (the Mac reads it, the API serves it).

    `to_dict()` writes the wire keys the front reads; `case_level` is the charging case of earbuds (None otherwise)
    and `direct` says the reading comes from the device itself rather than from the stored file.
    """

    name: str
    kind: str
    level: int | None
    case_level: int | None
    charging: bool
    connected: bool
    direct: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of a battery row."""
        return {
            "nom": self.name,
            "type": self.kind,
            "niveau": self.level,
            "boitier": self.case_level,
            "charge": self.charging,
            "connecte": self.connected,
            "direct": self.direct,
            "detail": self.detail,
        }


@dataclass(slots=True)
class MacBattery:
    """The internal battery of the Mac in the battery list."""

    name: str
    kind: str
    level: int
    charging: bool
    plugged: bool
    connected: bool
    direct: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "nom": self.name,
            "type": self.kind,
            "niveau": self.level,
            "charge": self.charging,
            "secteur": self.plugged,
            "connecte": self.connected,
            "direct": self.direct,
            "detail": self.detail,
        }


@dataclass(slots=True)
class AccessoryBattery:
    """An accessory only known from pmset or ioreg."""

    name: str
    kind: str
    connected: bool
    direct: bool
    detail: str
    level: int
    charging: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "nom": self.name,
            "type": self.kind,
            "connecte": self.connected,
            "direct": self.direct,
            "detail": self.detail,
            "niveau": self.level,
            "charge": self.charging,
        }


def default_caches_dir() -> Path:
    """Return the OS-specific user caches directory lazily."""
    return Path.home() / "Library" / "Caches" if sys.platform == "darwin" else Path.home() / ".cache"


def default_mac_relay_file() -> Path:
    """Return the relayed Mac batteries JSON path lazily, honoring `DASHBOARD_MAC_RELAY`."""
    relay_dir = Path(os.environ.get("DASHBOARD_MAC_RELAY") or default_caches_dir())
    return relay_dir / "dashboard-batteries-mac.json"


def default_batteries_store_file() -> Path:
    """Return the persistent `batteries.json` store path lazily without creating directories."""
    return store_path("batteries.json")


def battery_type(name: str) -> str:
    """Guess the pictogram family of a device from its name (generic battery when unknown)."""
    return next((kind for pattern, kind in BATTERY_NAME_PATTERNS if re.search(pattern, name, re.I)), "rk-batterie")


def _run_battery_cmd(*cmd: str) -> bytes:
    """Execute a local macOS system command with a bounded timeout and return stdout bytes."""
    return subprocess.run(cmd, capture_output=True, timeout=BATTERY_COMMAND_TIMEOUT_SECONDS).stdout


def read_batteries_store(path: Path | None = None) -> dict[str, Any]:
    """Read the persisted `batteries.json` history, returning `{}` when missing or invalid."""
    target = path if path is not None else default_batteries_store_file()
    if not target.exists():
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        logger.warning("batteries store read failed (%s): %s", target, error)
        return {}
    return data if isinstance(data, dict) else {}


def _read_pmset_batteries(run_cmd: CommandRunner) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Read the internal battery and the accessories that `pmset` lists (name -> level and charging)."""
    devices: list[dict[str, Any]] = []
    accessories: dict[str, dict[str, Any]] = {}
    try:
        pmset_out = run_cmd("pmset", "-g", "accps").decode("mac_roman")
        for match in re.finditer(r"^\s*-(.+?) \(id=\d+\)\s+(\d+)%; (.+?)(?:;.*?)? present: true", pmset_out, re.M):
            device, percent, power_state = match.groups()
            charging = power_state in ("charging", "finishing charge")
            if device.startswith("InternalBattery"):
                name = run_cmd("scutil", "--get", "ComputerName").decode().strip() or "Mac"
                detail = "En charge" if charging else "Sur batterie" if power_state == "discharging" else "Sur secteur"
                devices.append(
                    MacBattery(
                        name=name,
                        kind="mac",
                        level=int(percent),
                        charging=charging,
                        plugged=power_state != "discharging",
                        connected=True,
                        direct=True,
                        detail=detail,
                    ).to_dict()
                )
            else:
                accessories[device] = {"niveau": int(percent), "charge": charging}
    except BATTERY_ERRORS as error:
        logger.warning("batteries, pmset : %s", error)
    return devices, accessories


def _read_hid_batteries(run_cmd: CommandRunner) -> dict[str, dict[str, Any]]:
    """Read the battery of Apple HID accessories (keyboard, mouse) from `ioreg`."""
    hid: dict[str, dict[str, Any]] = {}
    try:
        raw = run_cmd("ioreg", "-r", "-c", "AppleDeviceManagementHIDEventService", "-a")
        for item in plistlib.loads(raw):
            if item.get("Product") and item.get("BatteryPercent") is not None:
                hid[item["Product"]] = {
                    "niveau": int(item["BatteryPercent"]),
                    "charge": bool(item.get("BatteryStatusFlags", 0) & 1),
                }
    except BATTERY_ERRORS as error:
        logger.warning("batteries, ioreg : %s", error)
    return hid


def _parse_bt_device(
    name: str,
    values: dict[str, Any],
    connected: bool,
    hid: dict[str, dict[str, Any]],
    accessories: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Turn one `system_profiler` Bluetooth entry into a battery row, consuming its HID and `pmset` readings."""
    minor_type = values.get("device_minorType")
    kind = BATTERY_TYPES.get(minor_type) if isinstance(minor_type, str) else None
    if not kind:
        return None

    def pct(field: str) -> int | None:
        """Extract an integer battery percentage from a Bluetooth attribute string."""
        found = re.search(r"\d+", str(values.get(field) or ""))
        return int(found[0]) if found else None

    part_fields = (
        ("G", "device_batteryLevelLeft"),
        ("D", "device_batteryLevelRight"),
        ("Boîtier", "device_batteryLevelCase"),
    )
    parts = [(label, val) for label, field in part_fields if (val := pct(field)) is not None]
    h_info, ps_info = hid.pop(name, {}), accessories.pop(name, {})
    main_level = h_info.get("niveau", pct("device_batteryLevelMain"))
    if main_level is None:
        buds = [val for label, val in parts if label != "Boîtier"] or [val for _, val in parts]
        main_level = min(buds) if buds else ps_info.get("niveau")
    charging = bool(h_info.get("charge") or ps_info.get("charge"))
    detail = (
        " · ".join(f"{label} {val} %" for label, val in parts)
        if parts
        else ("En charge" if charging else "Connecté" if connected else "Non connecté")
    )
    return BluetoothBattery(
        name=name,
        kind=kind,
        level=main_level,
        case_level=dict(parts).get("Boîtier"),
        charging=charging,
        connected=connected,
        direct=connected or bool(ps_info),
        detail=detail,
    ).to_dict()


def _read_bluetooth_batteries(
    hid: dict[str, dict[str, Any]], accessories: dict[str, dict[str, Any]], run_cmd: CommandRunner
) -> list[dict[str, Any]]:
    """List paired Bluetooth devices with a known battery family, connected or not."""
    devices: list[dict[str, Any]] = []
    try:
        bt = json.loads(run_cmd("system_profiler", "SPBluetoothDataType", "-json"))["SPBluetoothDataType"][0]
        for key, connected in (("device_connected", True), ("device_not_connected", False)):
            for entry in bt.get(key) or []:
                for name, values in entry.items():
                    device = _parse_bt_device(name, values, connected, hid, accessories)
                    if device:
                        devices.append(device)
    except BATTERY_ERRORS as error:
        logger.warning("batteries, Bluetooth : %s", error)
    return devices


def read_relayed_batteries(mac_file: Path | None = None, *, now_ts: float | None = None) -> list[dict[str, Any]]:
    """Read Mac batteries relayed to Linux every 5 minutes, returning `[]` when missing or unreadable."""
    target = mac_file if mac_file is not None else default_mac_relay_file()
    if not target.exists():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        read_at = datetime.datetime.fromisoformat(data["lu_a"]).astimezone()
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.warning("batteries relay read failed (%s): %s", target, error)
        return []
    current_ts = now_ts if now_ts is not None else time.time()
    fresh = current_ts - read_at.timestamp() < BATTERY_RELAY_FRESH_SECONDS
    return [
        {
            **device,
            "connecte": bool(device.get("connecte")) and fresh,
            "direct": False,
            "releve": read_at.isoformat(timespec="seconds"),
        }
        for device in data.get("appareils") or []
        if isinstance(device, dict) and device.get("nom")
    ]


def read_local_batteries(
    *, platform: str | None = None, mac_file: Path | None = None, run_cmd: CommandRunner | None = None
) -> list[dict[str, Any]]:
    """Read local Mac batteries (`pmset`, `ioreg`, Bluetooth), or relayed readings outside macOS."""
    active_platform = platform if platform is not None else sys.platform
    if active_platform != "darwin":
        return read_relayed_batteries(mac_file=mac_file)
    runner = run_cmd if run_cmd is not None else _run_battery_cmd
    devices, accessories = _read_pmset_batteries(runner)
    hid = _read_hid_batteries(runner)
    devices.extend(_read_bluetooth_batteries(hid, accessories, runner))
    known = [d["nom"] for d in devices]
    for name, info in {**accessories, **hid}.items():
        if not any(name != k and name.endswith(k) for k in known):
            devices.append(
                AccessoryBattery(
                    name=name,
                    kind=battery_type(name),
                    connected=True,
                    direct=True,
                    detail="En charge" if info["charge"] else "Connecté",
                    level=info["niveau"],
                    charging=info["charge"],
                ).to_dict()
            )
    return devices
