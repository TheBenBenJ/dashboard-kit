#!/usr/bin/env python3
"""Characterization test of collectors/batteries.py: Bluetooth, Chromecast (adb) and Mac battery levels.

`subprocess`, `socket`, `time` and the `server` module are replaced by fakes, files live in a temporary home: no
Bluetooth, no adb, no network.

python3 -I tests/test_collector_batteries.py
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import types
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Self
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_admin_tiles as harness  # noqa: E402

NOW = datetime.datetime(2026, 11, 24, 12, 0)
EPOCH_NOW = NOW.timestamp()
CACHES = harness.HOME / "Library" / "Caches"
APP = harness.HOME / "Library" / "Application Support" / "Dashboard perso" / "Dashboard batteries.app"
BINARY = APP / "Contents" / "MacOS" / "collecte-batteries-ble"
ADB = harness.HOME / "Library" / "Android" / "sdk" / "platform-tools" / "adb"
DEX = APP.parent / "battremote.dex"
BLE_OUTPUT = CACHES / "dashboard-batteries-ble.json"
ADB_OUTPUT = CACHES / "dashboard-batteries-adb.json"
MAC_OUTPUT = CACHES / "dashboard-batteries-mac.json"
CONFIG = harness.DATA / "config.json"
PROFILER = {
    "SPBluetoothDataType": [
        {
            "device_connected": [{"iPhone de Camille": {}}, {"Magic Mouse": {}}],
            "device_not_connected": [{"Manette": {"device_minorType": "Gamepad"}}, {"Apple Watch": {}}],
        }
    ]
}


class FakeSubprocess:
    """Answers every command from a handler(cmd) -> (returncode, stdout, stderr) and records the commands."""

    DEVNULL = subprocess.DEVNULL
    SubprocessError = subprocess.SubprocessError
    TimeoutExpired = subprocess.TimeoutExpired

    def __init__(self, handler: Callable[[list[str]], tuple[int, str, str]]) -> None:
        self.handler = handler
        self.calls: list[list[str]] = []

    def run(self, command: list[object], **_kwargs: object) -> types.SimpleNamespace:
        """Record the command and answer it from the handler, as bytes unless text output was asked for."""
        self.calls.append([str(part) for part in command])
        returncode, stdout, stderr = self.handler(self.calls[-1])
        if isinstance(stdout, str):
            stdout = stdout.encode() if _kwargs.get("text") is None else stdout
        return types.SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


class FakeSocket:
    """`socket.socket()` whose adb port is closed (connect_ex returns an error code)."""

    def __init__(self, port_open: bool = False) -> None:
        self.port_open = port_open

    def socket(self) -> object:
        """A socket whose adb probe connects or not, as `port_open` says."""
        outer = self

        class Probe:
            """Socket stand-in whose `connect_ex` reports the adb port open or closed."""

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *_exc: object) -> bool:
                return False

            def settimeout(self, _seconds: float) -> None:
                return None

            def connect_ex(self, _address: tuple[str, int]) -> int:
                return 0 if outer.port_open else 61

        return Probe()


def load() -> types.ModuleType:
    """Load the batteries collector as if on a Mac, under a private module name."""
    with mock.patch.object(sys, "platform", "darwin"):
        return harness.load_module(harness.collector_file("batteries"), "batteries_under_test")


def prepare(
    module: types.ModuleType, handler: Callable[[list[str]], tuple[int, str, str]], *, clock: float = EPOCH_NOW
) -> FakeSubprocess:
    """Fresh files, fake subprocess/socket/time/datetime/config; returns the fake subprocess."""
    harness.reset(harness.HOME)
    harness.reset(harness.DATA)
    CACHES.mkdir(parents=True)
    BINARY.parent.mkdir(parents=True)
    BINARY.write_text("binary", encoding="utf-8")
    CONFIG.write_text(json.dumps({"batteries": {"ble": ["Casque"]}}), encoding="utf-8")
    fake = FakeSubprocess(handler)
    module.subprocess = fake
    module.socket = FakeSocket()
    module.time = types.SimpleNamespace(time=lambda: clock, sleep=lambda _s: None)
    module.datetime = harness.frozen_datetime(NOW)
    module.config_path = lambda _name: CONFIG
    return fake


def bluetooth_handler(command: list[str]) -> tuple[int, str, str]:
    """Fake command runner: no probe app running, one `system_profiler` Bluetooth answer."""
    if command[0] == "pgrep":
        return 1, "", ""
    if command[0] == "system_profiler":
        return 0, json.dumps(PROFILER), ""
    return 0, "", ""


def adb_handler(command: list[str]) -> tuple[int, str, str]:
    """Fake command runner answering the `adb` calls of the remote-battery probe."""
    if command[0] != str(ADB):
        return 0, "", ""
    arguments = command[1:]
    if arguments == ["devices"]:
        return 0, "List of devices attached\nSER0\toffline\nSER1\tdevice\n", ""
    if arguments[:2] == ["-s", "SER1"] and "getprop" in arguments[-1]:
        return 0, "Chromecast\n", ""
    if arguments[:2] == ["-s", "SER1"] and arguments[-1].startswith("ls "):
        return 0, "", ""
    if arguments[:2] == ["-s", "SER1"] and "BattRemote" in arguments[-1]:
        return 0, "niveau\t55\tTélécommande\nautre\t1\tx\nniveau\t80\tManette\n", ""
    return 0, "", ""


class BatteriesTests(unittest.TestCase):
    """Bluetooth, Chromecast and Mac battery levels as the collector reads, stores and reports them."""

    def test_bluetooth_reads_the_levels_after_a_probe(self) -> None:
        module = load()
        fake = prepare(module, bluetooth_handler)
        BLE_OUTPUT.write_text(
            json.dumps({"etat": "ok", "appareils": [{"nom": "iPhone", "niveau": 81}, {"nom": "Montre", "niveau": 40}]}),
            encoding="utf-8",
        )
        got = harness.run_main(module)
        self.assertEqual(got, {"result": 0, "stdout": "Bluetooth : ok, iPhone 81 %, Montre 40 %\n"})
        opened = [c for c in fake.calls if c[0] == "open"]
        self.assertEqual(
            opened,
            [
                [
                    "open", "-W", "-g", "-j", "-n", str(APP), "--args",
                    "--nom", "Apple Watch", "--nom", "Casque", "--nom", "Manette", "--nom", "iPhone de Camille",
                    "--duree", "12",
                ]
            ],
        )  # fmt: skip

    def test_bluetooth_without_authorization_asks_once_then_waits(self) -> None:
        module = load()
        fake = prepare(module, bluetooth_handler)
        BLE_OUTPUT.write_text(json.dumps({"etat": "refuse"}), encoding="utf-8")
        old = EPOCH_NOW - 7 * 3600
        os.utime(BLE_OUTPUT, (old, old))
        got = harness.run_main(module)
        self.assertEqual(got["stdout"], "Bluetooth : demande d'autorisation lancée\n")
        self.assertEqual(fake.calls[-1][-2:], ["--attente", "3000"])
        os.utime(BLE_OUTPUT, (EPOCH_NOW - 3600, EPOCH_NOW - 3600))
        got = harness.run_main(module)
        self.assertEqual(got["stdout"], "Bluetooth : refuse, nouvel essai dans 6 h au plus\n")

    def test_bluetooth_probe_already_running(self) -> None:
        """A Bluetooth probe already running is reported and not started again."""
        module = load()
        prepare(module, lambda command: (0, "", "") if command[0] == "pgrep" else bluetooth_handler(command))
        got = harness.run_main(module)
        self.assertEqual(got["stdout"], "sonde déjà en cours (demande d'autorisation encore à l'écran ?)\n")

    def test_chromecast_levels_are_stored_and_reported(self) -> None:
        module = load()
        fake = prepare(
            module, lambda command: adb_handler(command) if command[0] == str(ADB) else bluetooth_handler(command)
        )
        ADB.parent.mkdir(parents=True)
        ADB.write_text("adb", encoding="utf-8")
        DEX.write_text("dex", encoding="utf-8")
        BLE_OUTPUT.write_text(json.dumps({"etat": "ok", "appareils": []}), encoding="utf-8")
        got = harness.run_main(module)
        self.assertEqual(
            got["stdout"], "Bluetooth : ok, aucun appareil à portée · Chromecast : Télécommande 55 %, Manette 80 %\n"
        )
        written = json.loads(ADB_OUTPUT.read_text(encoding="utf-8"))
        self.assertEqual(
            written,
            {
                "essai": EPOCH_NOW,
                "lu": True,
                "lu_a": "2026-11-24T12:00:00+00:00",
                "appareils": [{"nom": "Télécommande", "niveau": 55}, {"nom": "Manette", "niveau": 80}],
            },
        )
        self.assertFalse(ADB_OUTPUT.with_suffix(".tmp").exists())
        adb_calls = [c[1:] for c in fake.calls if c[0] == str(ADB)]
        self.assertEqual(adb_calls[0], ["start-server"])
        self.assertEqual(adb_calls[-1], ["kill-server"])
        self.assertIn(["-s", "SER1", "push", str(DEX), "/data/local/tmp/battremote.dex"], adb_calls)

    def test_avahi_rows_connect_adb_to_the_ipv4_address_and_port(self) -> None:
        module = load()
        listing = (
            "+;eth0;IPv4;adb-X;_adb-tls-connect._tcp;local\n"
            "=;eth0;IPv6;adb-X;_adb-tls-connect._tcp;local;cc.local;fe80::1;40001;\n"
            "=;eth0;IPv4;adb-X;_adb-tls-connect._tcp;local;cc.local;192.0.2.20;40001;\n"
            "=;eth0;IPv4;short\n"
        )
        fake = prepare(module, lambda command: (0, listing if command[0] == "avahi-browse" else "", ""))
        module.connect_adb_over_avahi()
        self.assertEqual([c[1:] for c in fake.calls if c[0] == str(module.ADB)], [["connect", "192.0.2.20:40001"]])

    def test_only_the_bedroom_box_models_are_read(self) -> None:
        """The Xiaomi box answers like the Chromecast it replaced; any other adb device is left alone."""
        for model, expected in (("Chromecast", "SER1"), ("MiTV-AFMU0", "SER1"), ("Pixel 9", None)):
            with self.subTest(model=model):
                module = load()
                prepare(module, lambda cmd, m=model: (0, m, "") if "getprop" in cmd[-1] else adb_handler(cmd))
                self.assertEqual(module.find_chromecast(), expected)

    def test_chromecast_is_not_asked_again_too_soon(self) -> None:
        module = load()
        fake = prepare(module, bluetooth_handler)
        ADB.parent.mkdir(parents=True)
        ADB.write_text("adb", encoding="utf-8")
        BLE_OUTPUT.write_text(json.dumps({"etat": "ok", "appareils": []}), encoding="utf-8")
        ADB_OUTPUT.write_text(json.dumps({"essai": EPOCH_NOW - 3600, "lu": True}), encoding="utf-8")
        got = harness.run_main(module)
        self.assertEqual(got["stdout"], "Bluetooth : ok, aucun appareil à portée\n")
        self.assertEqual([c for c in fake.calls if c[0] == str(ADB)], [])
        ADB_OUTPUT.write_text(json.dumps({"essai": EPOCH_NOW - 3600, "lu": False}), encoding="utf-8")
        DEX.write_text("dex", encoding="utf-8")
        got = harness.run_main(module)
        self.assertEqual(
            got["stdout"], "Bluetooth : ok, aucun appareil à portée · Chromecast : débogage sans fil coupé\n"
        )

    def test_chromecast_failure_is_reported_in_the_journal_line(self) -> None:
        module = load()

        def handler(command: list[str]) -> tuple[int, str, str]:
            if command[0] == str(ADB) and command[1:] == ["start-server"]:
                raise OSError("adb cassé " + "x" * 200)
            return bluetooth_handler(command)

        prepare(module, handler)
        ADB.parent.mkdir(parents=True)
        ADB.write_text("adb", encoding="utf-8")
        DEX.write_text("dex", encoding="utf-8")
        BLE_OUTPUT.write_text(json.dumps({"etat": "ok", "appareils": []}), encoding="utf-8")
        got = harness.run_main(module)
        first, note = got["stdout"].rstrip("\n").split(" · ")
        self.assertEqual(first, "Bluetooth : ok, aucun appareil à portée")
        self.assertEqual(note, ("Chromecast : adb cassé " + "x" * 200)[:90])

    def test_relay_mode_writes_the_mac_levels(self) -> None:
        module = load()
        prepare(module, bluetooth_handler)
        BLE_OUTPUT.write_text(json.dumps({"etat": "ok", "appareils": []}), encoding="utf-8")
        os.utime(BLE_OUTPUT, (EPOCH_NOW - 60, EPOCH_NOW - 60))
        fake_server = types.ModuleType("server")
        fake_server.read_batteries = lambda: [{"nom": "Mac", "niveau": 90}, {"nom": "Souris", "niveau": 20}]
        with mock.patch.dict(sys.modules, {"server": fake_server}):
            got = harness.run_main(module, "--relais")
        self.assertEqual(got, {"result": 0, "stdout": "Mac : 2 appareils\n"})
        self.assertEqual(
            json.loads(MAC_OUTPUT.read_text(encoding="utf-8")),
            {
                "lu_a": "2026-11-24T12:00:00+00:00",
                "appareils": [{"nom": "Mac", "niveau": 90}, {"nom": "Souris", "niveau": 20}],
            },
        )

    def test_write_json_atomically_creates_missing_parent(self) -> None:
        """A fresh HOME has no `.cache/` yet; writing a reading must create it instead of raising ENOENT."""
        module = load()
        target = harness.HOME / "new-home" / ".cache" / "dashboard-batteries-adb.json"
        self.assertFalse(target.parent.exists())
        module.write_json_atomically(target, {"essai": 1, "lu": False})
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"essai": 1, "lu": False})


if __name__ == "__main__":
    unittest.main()
