"""Battery aggregator: Mac, Bluetooth, relayed, Chromecast, watch and car levels with their history."""

from __future__ import annotations

import datetime
import json
import logging
import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.parsers.expat import ExpatError

from api.home import car as home_car
from api.home.car import SECONDS_PER_DAY, SECONDS_PER_HOUR
from api.state import RECOVERABLE_ERRORS
from build.wire_fields import OMITTED, add_set
from core import batteries as core_batteries
from core.batteries import (  # noqa: F401
    BATTERY_COMMAND_TIMEOUT_SECONDS,
    BATTERY_NAME_PATTERNS,
    BATTERY_RELAY_FRESH_SECONDS,
    BATTERY_TYPES,
    BluetoothBattery,
    _parse_bt_device,
    _read_bluetooth_batteries,
    _read_hid_batteries,
    _read_pmset_batteries,
    _run_battery_cmd,
    battery_type,
)
from core.dates_fr import date_fr
from core.followed_car import read_followed_car
from core.paths import config_path, store_path

logger = logging.getLogger(__name__)

BATTERIES_STATE: dict[str, Any] = {"read_at": 0, "devices": []}
LOCK_BATTERIES = threading.Lock()
CACHES_DIR = Path.home() / "Library" / "Caches" if sys.platform == "darwin" else Path.home() / ".cache"
MAC_RELAY_DIR = Path(os.environ.get("DASHBOARD_MAC_RELAY") or CACHES_DIR)
BATTERIES_BLE_FILE = MAC_RELAY_DIR / "dashboard-batteries-ble.json"
BATTERIES_MAC_FILE = MAC_RELAY_DIR / "dashboard-batteries-mac.json"
BATTERIES_ADB_FILE = CACHES_DIR / "dashboard-batteries-adb.json"

BATTERY_CACHE_SECONDS = 60
SECONDS_PER_MINUTE = 60
UNKNOWN_PREVIOUS_LEVEL_PERCENT = 101  # above any real level: a new reading is never read as a charge
BATTERY_HISTORY_MAX_DAYS = 60
DEFAULT_FRESHNESS_HOURS = 168
DEFAULT_CRITICAL_PERCENT = 10
DEFAULT_WARNING_PERCENT = 20
CHROMECAST_FRESHNESS_HOURS = 720
WATCH_FRESHNESS_HOURS = 48
CAR_SERVICE_BATTERY_WARNING_PERCENT = 50
CAR_SERVICE_BATTERY_CRITICAL_PERCENT = 30
BATTERY_ERRORS = (*RECOVERABLE_ERRORS, ExpatError)
BATTERY_SHORT_LABELS = {
    "mac": "Mac",
    "clavier": "Clavier",
    "souris": "Souris",
    "telephone": "iPhone",
    "tablette": "iPad",
    "montre": "Montre",
    "manette": "Manette",
    "telecommande": "Télécommande",
}


@dataclass(slots=True)
class RemoteBattery:
    """A battery read through a relay; a key left at OMITTED is not written."""

    name: str
    kind: str
    level: Any
    charging: bool
    connected: bool
    read_at: Any
    dated_detail: bool
    detail: str
    short: Any = OMITTED
    no_alert: Any = OMITTED
    warning_percent: Any = OMITTED
    critical_percent: Any = OMITTED
    ble: Any = OMITTED
    freshness_hours: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        out: dict[str, Any] = {}
        out["nom"] = self.name
        out["type"] = self.kind
        add_set(out, ("court", self.short))
        out["niveau"] = self.level
        out["charge"] = self.charging
        out["connecte"] = self.connected
        add_set(out, ("sans_alerte", self.no_alert))
        add_set(out, ("seuil", self.warning_percent))
        add_set(out, ("critique", self.critical_percent))
        add_set(out, ("ble", self.ble))
        out["releve"] = self.read_at
        add_set(out, ("frais_h", self.freshness_hours))
        out["detail_date"] = self.dated_detail
        out["detail"] = self.detail
        return out


def read_local_batteries() -> list[dict[str, Any]]:
    """Read local Mac batteries (pmset, ioreg, Bluetooth), or relayed readings on Linux."""
    return core_batteries.read_local_batteries(mac_file=BATTERIES_MAC_FILE)


def read_relayed_batteries() -> list[dict[str, Any]]:
    """On Linux server, read Mac batteries relayed every 5 minutes."""
    return core_batteries.read_relayed_batteries(BATTERIES_MAC_FILE)


def read_car_batteries() -> list[dict[str, Any]]:
    """Read traction and 12V battery levels from the car bridge without waking the car."""
    state = home_car.car_state().get("etat") or {}
    if state.get("batterie") is None:
        return []
    charging, car = state.get("charge") == "InProgress", read_followed_car()
    parts = ["En charge" if charging else "Branchée" if state.get("branchee") else "Débranchée"]
    if state.get("autonomie_elec") is not None:
        parts.append(f"{state['autonomie_elec']:.0f} km")
    when, read_iso = None, None
    try:
        read_at = datetime.datetime.fromisoformat(state["releve"]).astimezone()
        read_iso = read_at.isoformat(timespec="seconds")
        when = (
            "relevé à " + date_fr(read_at, "heure")
            if read_at.date() == datetime.datetime.now().date()
            else "relevé le " + date_fr(read_at, "date")
        )
        parts.append(when)
    except (KeyError, TypeError, ValueError):
        pass
    cars = [
        RemoteBattery(
            name=car.model,
            kind="voiture",
            level=round(state["batterie"]),
            charging=charging,
            connected=True,
            read_at=read_iso,
            dated_detail=True,
            detail=" · ".join(parts),
            short=car.short,
            no_alert=True,
        ).to_dict()
    ]
    if state.get("batterie_12v") is not None:
        cars.append(
            RemoteBattery(
                name=f"{car.model}, batterie 12 V",
                kind="rk-eclair",
                level=round(state["batterie_12v"]),
                charging=False,
                connected=True,
                read_at=read_iso,
                dated_detail=True,
                detail=(when or "Batterie de service").capitalize(),
                short=f"{car.short} 12 V",
                warning_percent=CAR_SERVICE_BATTERY_WARNING_PERCENT,
                critical_percent=CAR_SERVICE_BATTERY_CRITICAL_PERCENT,
            ).to_dict()
        )
    return cars


def read_ble_batteries() -> list[dict[str, Any]]:
    """Read BLE battery probe output (iPhone and BLE battery-service devices)."""
    try:
        data = json.loads(BATTERIES_BLE_FILE.read_text(encoding="utf-8"))
        read_at = datetime.datetime.fromisoformat(data["lu_a"]).astimezone()
    except (OSError, ValueError, KeyError):
        return []
    return [
        RemoteBattery(
            name=a["nom"],
            kind=core_batteries.battery_type(a["nom"]),
            level=a["niveau"],
            charging=False,
            connected=time.time() - read_at.timestamp() < BATTERY_RELAY_FRESH_SECONDS,
            read_at=read_at.isoformat(timespec="seconds"),
            dated_detail=True,
            detail="Relevé à " + date_fr(read_at, "heure"),
            ble=True,
        ).to_dict()
        for a in data.get("appareils") or []
        if a.get("nom") and a.get("niveau") is not None
    ]


def read_chromecast_batteries() -> list[dict[str, Any]]:
    """Read Chromecast remote battery collected over adb."""
    try:
        data = json.loads(BATTERIES_ADB_FILE.read_text(encoding="utf-8"))
        read_at = datetime.datetime.fromisoformat(data["lu_a"]).astimezone()
    except (OSError, ValueError, KeyError):
        return []
    return [
        RemoteBattery(
            name=a["nom"],
            kind=core_batteries.battery_type(a["nom"]),
            level=a["niveau"],
            charging=False,
            connected=data.get("lu", False),
            read_at=read_at.isoformat(timespec="seconds"),
            dated_detail=True,
            detail="Relevé à " + date_fr(read_at, "heure")
            if read_at.date() == datetime.datetime.now().date()
            else "Relevé le " + date_fr(read_at, "date"),
            freshness_hours=CHROMECAST_FRESHNESS_HOURS,
        ).to_dict()
        for a in data.get("appareils") or []
    ]


def read_watch_batteries() -> list[dict[str, Any]]:
    """Read Garmin watch battery from the last activity stored in garmin.json."""
    info = json.loads(store_path("garmin.json").read_text(encoding="utf-8")).get("batterie") or {}
    if info.get("niveau") is None:
        return []
    return [
        RemoteBattery(
            name=info["nom"],
            kind="montre",
            level=info["niveau"],
            charging=False,
            connected=False,
            read_at=info["releve"],
            dated_detail=True,
            detail="À la fin de la séance du " + date_fr(datetime.datetime.fromisoformat(info["releve"]), "date"),
            freshness_hours=WATCH_FRESHNESS_HOURS,
        ).to_dict()
    ]


def battery_age_label(seconds: float) -> str:
    """Format a reading age in French ("il y a 3 h")."""
    if seconds < SECONDS_PER_HOUR:
        return f"il y a {max(1, round(seconds / SECONDS_PER_MINUTE))} min"
    if seconds < SECONDS_PER_DAY:
        return f"il y a {round(seconds / SECONDS_PER_HOUR)} h"
    return f"il y a {round(seconds / SECONDS_PER_DAY)} j"


def _merge_device_with_history(dev: dict[str, Any], prev: dict[str, Any], now: datetime.datetime) -> None:
    """Fill a reading from the remembered one: missing level, BLE charging trend, reading date."""
    if dev.get("niveau") is None:
        if prev.get("niveau") is not None:
            dev.update(niveau=prev["niveau"], boitier=prev.get("boitier"), releve=prev.get("releve"))
    elif dev.get("ble"):
        is_new = dev["releve"] != prev.get("releve")
        dev["charge"] = (
            prev.get("charge", False)
            if not is_new or dev["niveau"] == prev.get("niveau")
            else dev["niveau"] > prev.get("niveau", UNKNOWN_PREVIOUS_LEVEL_PERCENT)
        )
        if dev["charge"]:
            dev["detail"] = "En charge · " + dev["detail"][0].lower() + dev["detail"][1:]
    elif not dev.get("releve"):
        dev["releve"] = (
            prev["releve"]
            if not dev.get("direct") and dev["niveau"] == prev.get("niveau") and prev.get("releve")
            else now.isoformat(timespec="seconds")
        )


def _finalize_battery_device(dev: dict[str, Any], now: datetime.datetime, cfg: dict[str, Any]) -> None:
    """Compute staleness, short label and the amber/red alert of one device."""
    age = (now - datetime.datetime.fromisoformat(dev["releve"])).total_seconds() if dev.get("releve") else None
    freshness_hours = dev.get("frais_h", cfg.get("fraicheur_h", DEFAULT_FRESHNESS_HOURS))
    dev["perime"] = age is not None and age > SECONDS_PER_HOUR * freshness_hours
    if age is not None and not dev.get("direct") and not dev.get("detail_date"):
        dev["detail"] = " · ".join(x for x in (dev["detail"], f"relevé {battery_age_label(age)}") if x)
        dev["detail"] = dev["detail"][0].upper() + dev["detail"][1:]
    dev["court"] = dev.get("court") or (
        dev["nom"].split()[0] if dev["type"] == "casque" else BATTERY_SHORT_LABELS.get(dev["type"], dev["nom"])
    )
    levels = [] if dev.get("charge") or dev.get("secteur") else [dev.get("niveau")]
    levels = [n for n in levels + [dev.get("boitier")] if n is not None]
    if levels and not dev["perime"] and not dev.get("sans_alerte") and dev["nom"] not in cfg.get("sans_alerte", []):
        low = min(levels)  # type: ignore[type-var]  # None levels were filtered out above
        tone = (
            "rouge"
            if low <= dev.get("critique", cfg.get("critique", DEFAULT_CRITICAL_PERCENT))
            else "ambre"
            if low <= dev.get("seuil", cfg.get("seuil", DEFAULT_WARNING_PERCENT))
            else None
        )
        if tone:
            dev.update(alerte=tone, alerte_niveau=low)


def remember_batteries(readings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge readings with batteries.json history and compute amber/red battery alerts."""
    path = store_path("batteries.json", ensure=True)
    try:
        memory = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        memory = {}
    try:
        cfg = json.loads(config_path("routine-config.json").read_text(encoding="utf-8")).get("batteries") or {}
    except (OSError, ValueError):
        cfg = {}
    now = datetime.datetime.now().astimezone()
    for dev in readings:
        _merge_device_with_history(dev, memory.get(dev["nom"]) or {}, now)
    seen = {d["nom"] for d in readings}
    for name, prev in memory.items():
        if (
            name not in seen
            and prev.get("releve")
            and (now - datetime.datetime.fromisoformat(prev["releve"])).days < BATTERY_HISTORY_MAX_DAYS
        ):
            readings.append(
                {**prev, "connecte": False, "direct": False, "charge": False, "detail": "", "detail_date": False}
            )
    saved = {d["nom"]: dict(d) for d in readings if d.get("niveau") is not None}
    for dev in readings:
        _finalize_battery_device(dev, now, cfg)
    if saved != memory:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
    return readings


def batteries_state() -> list[dict[str, Any]]:
    """Return all device batteries cached for up to 60 seconds."""
    with LOCK_BATTERIES:
        if time.time() - BATTERIES_STATE["read_at"] > BATTERY_CACHE_SECONDS:
            by_name = {a["nom"]: a for a in read_local_batteries()}
            for source in (read_car_batteries, read_ble_batteries, read_chromecast_batteries, read_watch_batteries):
                try:
                    for item in source():
                        if by_name.get(item["nom"], {}).get("niveau") is None:
                            by_name[item["nom"]] = item
                except BATTERY_ERRORS as error:
                    logger.warning("batteries, %s : %s", source.__name__, error)
            devices = remember_batteries(list(by_name.values()))
            devices.sort(
                key=lambda a: ({"rouge": 0, "ambre": 1}.get(a.get("alerte"), 2), not a["connecte"])  # type: ignore[arg-type]
            )
            BATTERIES_STATE.update(read_at=time.time(), devices=devices)
        return BATTERIES_STATE["devices"]


# ---- HomeKit shortcuts (macOS Shortcuts + Linux-to-Mac relay) ----
