#!/usr/bin/env python3
"""Batteries read over Bluetooth: the iPhone and whatever exposes the standard battery service, which the Mac does
not show otherwise.

Launches the "Dashboard batteries" app (collecte-batteries-ble.swift), which carries its own Bluetooth authorization,
and names the devices to read: it connects to nothing else. It writes ~/Library/Caches/dashboard-batteries-ble.json,
read back by server.py (GET /batteries). Started by refresh.py.

The Chromecast remote is only connected to the Chromecast: tools/BattRemote.java, compiled to dex and run there through
adb, writes ~/Library/Caches/dashboard-batteries-adb.json. It needs wireless debugging, already paired with this Mac
(Settings > System > Developer options); when it is off, the last level stays displayed, without an error.
To change BattRemote.java: delete battremote.dex here and /data/local/tmp/battremote.dex on the Chromecast.

On the Linux server: the remote only (Ubuntu's adb, paired key copied from the Mac into ~/.android, dex copied where
DASHBOARD_BATTREMOTE_DEX says), reading stored in ~/.cache; the rest comes from the Mac relay.

--relais (Mac, started by the server's Mac relay every 5 min): the Bluetooth probe when its reading is older than 10
min, and what server.py reads live on the Mac (itself and its accessories) into
~/Library/Caches/dashboard-batteries-mac.json. The relay drops both files on the server; no adb.

The summary line printed at the end is shown in the refresh journal: keep its wording.
"""

from __future__ import annotations

import datetime
import json
import os
import plistlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.shared.mac_apps import adopt_legacy_apps, app_path  # noqa: E402
from core.owner import owner  # noqa: E402
from core.paths import config_path, mac_collector_path  # noqa: E402

MAC = sys.platform == "darwin"
CACHES = Path.home() / "Library" / "Caches" if MAC else Path.home() / ".cache"  # same place as server.py
APP = app_path("Dashboard batteries.app")
APP_BINARY = APP / "Contents" / "MacOS" / "collecte-batteries-ble"
BLE_OUTPUT = CACHES / "dashboard-batteries-ble.json"
PROBE_DURATION_S = 12  # the iPhone answers in under 5
PROBE_REFRESH_H = 6  # without authorization: the question does not come back at every pass
PROBE_FRESH_S = 600  # relay mode: a Bluetooth reading younger than this is not redone
AUTHORIZATION_WAIT_MS = 3000
AUTHORIZATION_OPEN_TIMEOUT_S = 20  # `open` of the probe app that asks for the Bluetooth authorization
PROBE_LAUNCH_MARGIN_S = 90  # `open -W` waits for the probe app: its duration plus this launch margin
COMPILE_ERROR_TAIL_CHARS = 300  # how much of a failed app compilation is kept in the error
JAVAC_ERROR_TAIL_CHARS = 200  # how much of a failed javac run is kept in the error
APP_COMPILE_TIMEOUT_S = 300
ADB = Path.home() / "Library" / "Android" / "sdk" / "platform-tools" / "adb" if MAC else Path("/usr/bin/adb")
JDK = Path("/opt/homebrew/opt/openjdk@21")
DEX = Path(
    os.environ.get("DASHBOARD_BATTREMOTE_DEX")
    or (APP.parent / "battremote.dex" if MAC else Path.home() / ".local" / "share" / "dashboard" / "battremote.dex")
)  # server: given by the unit
REMOTE_DEX = "/data/local/tmp/battremote.dex"
ADB_OUTPUT = CACHES / "dashboard-batteries-adb.json"
MAC_OUTPUT = CACHES / "dashboard-batteries-mac.json"
# `ro.product.model` of the bedroom's box: the Chromecast, then the Xiaomi TV Box that replaced it.
ANDROID_TV_MODELS = frozenset({"Chromecast", "MiTV-AFMU0"})
ADB_REFRESH_H = 6  # remote batteries drop slowly; only one hour when the last reading found nothing
ADB_RETRY_H = 1
ADB_COMMAND_TIMEOUT_S = 25
ADB_REMOTE_RUN_TIMEOUT_S = 60
ADB_PORT = 5037
ADB_PROBE_TIMEOUT_S = 1
AVAHI_TIMEOUT_S = 20
DEVICE_SEARCH_ATTEMPTS = 5
DEVICE_SEARCH_PAUSE_S = 2
# Fields of a resolved `avahi-browse -p` row: "=", interface, protocol, name, type, domain, host, address, port.
AVAHI_PROTOCOL_FIELD, AVAHI_ADDRESS_FIELD, AVAHI_PORT_FIELD = 2, 7, 8
LEVEL_ROW_FIELDS = 3  # a BattRemote level row: "niveau", percent, device name (tab-separated)
PROFILER_TIMEOUT_S = 15
DEX_JAVAC_TIMEOUT_S = 180
SECONDS_PER_HOUR = 3600
NOTE_MAX_CHARS = 90
RELAY_FLAG = "--relais"

CHROMECAST_ERRORS = (OSError, ValueError, subprocess.SubprocessError, RuntimeError, IndexError, KeyError)
APP_BUNDLE_ID = (
    f"{owner().mac.app_prefix}.dashboard-perso.batteries"  # kept from the project's former name: see ensure_app
)


@dataclass(slots=True)
class Battery:
    """A level read on a remote device; `to_dict` writes the wire keys of the adb cache file."""

    name: str
    level: int

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of batteries.json."""
        return {"nom": self.name, "niveau": self.level}


def emit(line: str) -> None:
    """Write the summary line that refresh.py shows in the journal."""
    sys.stdout.write(line + "\n")


def write_json_atomically(path: Path, document: dict[str, Any]) -> None:
    """Write through a temporary file so server.py never reads a half-written level."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def now_iso() -> str:
    """Local time with its offset, to the second: the format of the `lu_a` fields."""
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def write_app_bundle_plist() -> None:
    """Info.plist of the helper app.

    The identifier is kept from the project's former name (dashboard-perso): macOS attaches the Bluetooth access
    already granted to it, and changing it would ask again.
    """
    plist = {
        "CFBundleIdentifier": APP_BUNDLE_ID,
        "CFBundleName": "Dashboard batteries",
        "CFBundleDisplayName": "Dashboard batteries",
        "CFBundleExecutable": "collecte-batteries-ble",
        "CFBundlePackageType": "APPL",
        "CFBundleVersion": "1",
        "CFBundleShortVersionString": "1",
        "LSMinimumSystemVersion": "14.0",
        "LSUIElement": True,
        "NSBluetoothAlwaysUsageDescription": (
            "Le Dashboard perso lit le niveau de batterie de tes appareils Bluetooth, comme le widget Batteries."
        ),
    }
    (APP / "Contents" / "Info.plist").write_bytes(plistlib.dumps(plist))


def ensure_app() -> None:
    """Compile the helper app when it is missing.

    Recompiling changes its ad hoc signature and macOS asks for access again: delete the app to rebuild it.
    """
    adopt_legacy_apps()
    if APP_BINARY.exists():
        return
    APP_BINARY.parent.mkdir(parents=True, exist_ok=True)
    write_app_bundle_plist()
    source = str(mac_collector_path("collecte-batteries-ble.swift"))
    for command in (
        ["xcrun", "swiftc", "-O", "-o", str(APP_BINARY), source],
        ["codesign", "--force", "--sign", "-", str(APP)],
    ):
        done = subprocess.run(command, capture_output=True, text=True, timeout=APP_COMPILE_TIMEOUT_S)
        if done.returncode:
            APP_BINARY.unlink(missing_ok=True)
            raise RuntimeError(command[1] + " : " + done.stderr.strip()[-COMPILE_ERROR_TAIL_CHARS:])


def paired_device_names() -> list[str]:
    """Devices paired with this Mac that can answer (iPhone, iPad, Watch, gamepads), plus config batteries.ble."""
    config = json.loads(config_path("routine-config.json").read_text(encoding="utf-8")).get("batteries") or {}
    names = set(config.get("ble") or [])
    profile = json.loads(
        subprocess.run(
            ["system_profiler", "SPBluetoothDataType", "-json"], capture_output=True, timeout=PROFILER_TIMEOUT_S
        ).stdout
    )["SPBluetoothDataType"][0]
    for section in ("device_connected", "device_not_connected"):
        for entry in profile.get(section) or []:
            names.update(
                name
                for name, details in entry.items()
                if re.search(r"iphone|ipad|watch", name, re.I) or details.get("device_minorType") == "Gamepad"
            )
    return sorted(names)


def run_build_tool(command: tuple[str, ...], env: dict[str, str]) -> None:
    """Run one step of the dex build; the tail of its stderr explains a failure."""
    done = subprocess.run(command, capture_output=True, text=True, timeout=DEX_JAVAC_TIMEOUT_S, env=env)
    if done.returncode:
        raise RuntimeError(Path(command[0]).name + " : " + done.stderr.strip()[-JAVAC_ERROR_TAIL_CHARS:])


def compile_dex() -> None:
    """tools/BattRemote.java as dex, when missing (Android SDK and Homebrew JDK, as for ~/airplay-chromecast)."""
    adopt_legacy_apps()  # the dex sits beside the app: found in the former folder, it is moved, not rebuilt
    if DEX.exists():
        return
    if not MAC:
        raise RuntimeError(f"{DEX.name} manquant : le compiler sur le Mac et le copier dans {DEX.parent}")
    sdk = ADB.parents[1]
    jar = sorted((sdk / "platforms").glob("android-*"))[-1] / "android.jar"
    d8 = sorted((sdk / "build-tools").iterdir())[-1] / "d8"
    env = {**os.environ, "JAVA_HOME": str(JDK), "PATH": f"{JDK}/bin:" + os.environ.get("PATH", "")}
    with tempfile.TemporaryDirectory() as folder:
        javac = (str(JDK / "bin" / "javac"), "--release", "11", "-nowarn", "-cp", str(jar), "-d", folder)
        run_build_tool((*javac, str(ROOT / "tools" / "BattRemote.java")), env)
        classes = map(str, Path(folder).glob("*.class"))
        run_build_tool((str(d8), "--lib", str(jar), "--min-api", "34", "--output", folder, *classes), env)
        DEX.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(Path(folder) / "classes.dex", DEX)


def run_adb(*arguments: str, timeout_s: int = ADB_COMMAND_TIMEOUT_S) -> str:
    """Stdout of one adb command."""
    done = subprocess.run([str(ADB), *arguments], capture_output=True, text=True, errors="replace", timeout=timeout_s)
    return done.stdout


def connect_adb_over_avahi() -> None:
    """Ubuntu's adb does not find wireless debugging by itself: avahi finds it, adb connects with the paired key."""
    listing = subprocess.run(
        ["avahi-browse", "-rpt", "_adb-tls-connect._tcp"], capture_output=True, text=True, timeout=AVAHI_TIMEOUT_S
    ).stdout
    for row in listing.splitlines():
        fields = row.split(";")
        if len(fields) > AVAHI_PORT_FIELD and fields[0] == "=" and fields[AVAHI_PROTOCOL_FIELD] == "IPv4":
            run_adb("connect", f"{fields[AVAHI_ADDRESS_FIELD]}:{fields[AVAHI_PORT_FIELD]}")


def find_chromecast() -> str | None:
    """Serial of the paired Chromecast: adb finds a paired device by itself within a few seconds."""
    for _ in range(DEVICE_SEARCH_ATTEMPTS):
        serial = None
        for line in run_adb("devices").splitlines()[1:]:
            fields = line.split()
            if (
                len(fields) == 2
                and fields[1] == "device"
                and run_adb("-s", fields[0], "shell", "getprop ro.product.model").strip() in ANDROID_TV_MODELS
            ):
                serial = fields[0]
        if serial:
            return serial
        time.sleep(DEVICE_SEARCH_PAUSE_S)
    return None


def read_chromecast_levels(serial: str) -> list[Battery]:
    """Run BattRemote on the Chromecast (pushing the dex first when absent) and parse its `niveau` lines."""
    if run_adb("-s", serial, "shell", f"ls {REMOTE_DEX} 2>/dev/null").strip() != REMOTE_DEX:
        run_adb("-s", serial, "push", str(DEX), REMOTE_DEX)
    output = run_adb(
        "-s",
        serial,
        "shell",
        f"CLASSPATH={REMOTE_DEX} /system/bin/app_process /system/bin BattRemote 2>/dev/null",
        timeout_s=ADB_REMOTE_RUN_TIMEOUT_S,
    )
    rows = (line.split("\t") for line in output.splitlines())
    return [
        Battery(fields[2], int(fields[1]))
        for fields in rows
        if len(fields) == LEVEL_ROW_FIELDS and fields[0] == "niveau"
    ]


def chromecast_is_due(cache: dict[str, Any]) -> bool:
    """False when the last attempt is too recent (long delay after a reading, short after an empty one)."""
    delay_h = ADB_REFRESH_H if cache.get("lu") else ADB_RETRY_H
    return time.time() - cache.get("essai", 0) >= delay_h * SECONDS_PER_HOUR


def adb_server_already_running() -> bool:
    """A running adb server (Chromecast development) stays open: it is not ours to stop afterwards."""
    with socket.socket() as probe:
        probe.settimeout(ADB_PROBE_TIMEOUT_S)
        return probe.connect_ex(("127.0.0.1", ADB_PORT)) == 0


def read_chromecast_session() -> tuple[str | None, list[Battery]]:
    """Start adb, find the Chromecast and read its levels; adb is stopped again unless it was already running."""
    already_running = adb_server_already_running()
    devnull: dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "timeout": ADB_COMMAND_TIMEOUT_S,
    }
    subprocess.run([str(ADB), "start-server"], **devnull)
    if not MAC:
        connect_adb_over_avahi()
    serial, levels = None, []
    try:
        serial = find_chromecast()
        if serial:
            levels = read_chromecast_levels(serial)
    finally:
        if not already_running:  # no connection left open: the Chromecast would display "Wireless debugging connected"
            subprocess.run([str(ADB), "kill-server"], **devnull)
    return serial, levels


def chromecast() -> str | None:
    """Chromecast accessories through adb, at their own pace. Returns a journal note, nothing when it is not time."""
    if not ADB.exists():
        return None
    try:
        cache = json.loads(ADB_OUTPUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if not chromecast_is_due(cache):
        return None
    compile_dex()
    serial, levels = read_chromecast_session()
    cache.update(essai=time.time(), lu=bool(levels))
    if levels:
        cache.update(lu_a=now_iso(), appareils=[level.to_dict() for level in levels])
    write_json_atomically(ADB_OUTPUT, cache)
    if levels:
        return "Chromecast : " + ", ".join(f"{level.name} {level.level} %" for level in levels)
    return "Chromecast : " + ("accessoire en veille" if serial else "débogage sans fil coupé")


def probe_running() -> bool:
    """True while a previous probe (or its authorization prompt) is still alive."""
    return subprocess.run(["pgrep", "-f", str(APP_BINARY)], capture_output=True).returncode == 0


def last_probe_state() -> str | None:
    """`etat` of the last probe output; no readable output counts as `sans_reponse`."""
    try:
        return json.loads(BLE_OUTPUT.read_text(encoding="utf-8")).get("etat")
    except (OSError, ValueError):
        return "sans_reponse"


def describe_ble_output() -> str:
    """The journal text of the probe output: state and one `name level %` per device."""
    document = json.loads(BLE_OUTPUT.read_text(encoding="utf-8"))
    devices = ", ".join(f"{d.get('nom')} {d.get('niveau')} %" for d in document.get("appareils", []))
    return f"Bluetooth : {document.get('etat')}, " + (devices or "aucun appareil à portée")


def bluetooth() -> str:
    """Run the Bluetooth probe when it is useful and return the journal text.

    State `ok`: probe now and wait for it. Otherwise the authorization prompt may stay on screen: ask at most every
    PROBE_REFRESH_H hours, without holding refresh.py while the owner answers.
    """
    ensure_app()
    if probe_running():
        return "sonde déjà en cours (demande d'autorisation encore à l'écran ?)"
    state = last_probe_state()
    arguments = [part for name in paired_device_names() for part in ("--nom", name)]
    duration = ["--duree", str(PROBE_DURATION_S)]
    if state == "ok":
        subprocess.run(
            ["open", "-W", "-g", "-j", "-n", str(APP), "--args", *arguments, *duration],
            capture_output=True,
            timeout=PROBE_DURATION_S + PROBE_LAUNCH_MARGIN_S,
        )
        return describe_ble_output()
    stale = not BLE_OUTPUT.exists() or time.time() - BLE_OUTPUT.stat().st_mtime > PROBE_REFRESH_H * SECONDS_PER_HOUR
    if not stale:
        return f"Bluetooth : {state}, nouvel essai dans {PROBE_REFRESH_H} h au plus"
    subprocess.run(
        ["open", "-g", "-j", "-n", str(APP), "--args", *arguments, *duration, "--attente", str(AUTHORIZATION_WAIT_MS)],
        capture_output=True,
        timeout=AUTHORIZATION_OPEN_TIMEOUT_S,
    )
    return "Bluetooth : demande d'autorisation lancée"


def mac() -> str:
    """For the relay: what server.py reads live on the Mac (read_batteries), dated, which the server page shows."""
    import server  # nothing starts at import: the server only launches through its __main__

    document = {"lu_a": now_iso(), "appareils": server.read_batteries()}
    write_json_atomically(MAC_OUTPUT, document)
    return f"Mac : {len(document['appareils'])} appareils"


def join_notes(*notes: str | None) -> str:
    """The notes that are not empty, in the ` · ` form of the journal."""
    return " · ".join(note for note in notes if note)


def main() -> int:
    """Relay mode (Mac) or normal pass; a Chromecast failure never stops the iPhone reading."""
    if RELAY_FLAG in sys.argv:
        fresh = BLE_OUTPUT.exists() and time.time() - BLE_OUTPUT.stat().st_mtime < PROBE_FRESH_S
        emit(join_notes(None if fresh else bluetooth(), mac()))
        return 0
    try:
        note = chromecast()
    except CHROMECAST_ERRORS as error:
        note = f"Chromecast : {error}"[:NOTE_MAX_CHARS]
    emit(join_notes(bluetooth() if MAC else None, note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
