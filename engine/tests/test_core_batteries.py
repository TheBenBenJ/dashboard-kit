#!/usr/bin/env python3
"""Offline unit tests for core/batteries.py and the backward-compatible server.read_batteries wrapper.

python3 -I tests/test_core_batteries.py
"""

from __future__ import annotations

import datetime
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
import server  # noqa: E402
from core import batteries  # noqa: E402


class CoreBatteriesTests(unittest.TestCase):
    """Battery types, the stored, relayed and local readings, and the server wrapper."""

    def test_battery_type_classification(self) -> None:
        """Battery types from device names, unknown ones getting the generic icon."""
        self.assertEqual(batteries.battery_type("iPhone de Camille"), "telephone")
        self.assertEqual(batteries.battery_type("Apple Watch"), "montre")
        self.assertEqual(batteries.battery_type("Magic Keyboard"), "clavier")
        self.assertEqual(batteries.battery_type("Unknown Gadget"), "rk-batterie")

    def test_read_batteries_store_handles_missing_valid_and_corrupt_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "batteries.json"
            self.assertEqual(batteries.read_batteries_store(path), {})

            path.write_text(json.dumps({"Mac": {"niveau": 88}}), encoding="utf-8")
            self.assertEqual(batteries.read_batteries_store(path), {"Mac": {"niveau": 88}})

            path.write_text("{corrupt", encoding="utf-8")
            with self.assertLogs("core.batteries", level="WARNING"):
                self.assertEqual(batteries.read_batteries_store(path), {})

    def test_read_relayed_batteries_freshness_and_resilience(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            mac_file = Path(folder) / "mac.json"
            self.assertEqual(batteries.read_relayed_batteries(mac_file), [])

            now_ts = datetime.datetime(2026, 11, 24, 12, 0, tzinfo=datetime.UTC).timestamp()
            payload = {
                "lu_a": "2026-11-24T11:55:00+00:00",
                "appareils": [{"nom": "Mac", "niveau": 90, "connecte": True}, {"niveau": 10}],
            }
            mac_file.write_text(json.dumps(payload), encoding="utf-8")
            fresh = batteries.read_relayed_batteries(mac_file, now_ts=now_ts)
            self.assertEqual(len(fresh), 1)
            self.assertTrue(fresh[0]["connecte"])
            self.assertFalse(fresh[0]["direct"])

            stale = batteries.read_relayed_batteries(mac_file, now_ts=now_ts + 3600)
            self.assertFalse(stale[0]["connecte"])

            mac_file.write_text("bad json", encoding="utf-8")
            with self.assertLogs("core.batteries", level="WARNING"):
                self.assertEqual(batteries.read_relayed_batteries(mac_file), [])

    def test_read_local_batteries_darwin_and_linux_paths_and_cmd_errors(self) -> None:
        def fake_cmd(*cmd: str) -> bytes:
            if cmd[0] == "pmset":
                return (
                    " -InternalBattery-0 (id=1)\t85%; discharging; 3:00 remaining present: true\n"
                    " -Magic Mouse (id=2)\t70%; discharging; present: true\n"
                ).encode("mac_roman")
            if cmd[0] == "scutil":
                return b"MacBook Pro\n"
            if cmd[0] == "ioreg":
                return plistlib.dumps([{"Product": "Magic Keyboard", "BatteryPercent": 60, "BatteryStatusFlags": 1}])
            if cmd[0] == "system_profiler":
                return json.dumps(
                    {
                        "SPBluetoothDataType": [
                            {
                                "device_connected": [
                                    {
                                        "AirPods Pro": {
                                            "device_minorType": "Headphones",
                                            "device_batteryLevelLeft": "80%",
                                            "device_batteryLevelCase": "50%",
                                        }
                                    }
                                ],
                                "device_not_connected": [],
                            }
                        ]
                    }
                ).encode("utf-8")
            return b""

        devices = batteries.read_local_batteries(platform="darwin", run_cmd=fake_cmd)
        by_name = {d["nom"]: d for d in devices}
        self.assertEqual(by_name["MacBook Pro"]["niveau"], 85)
        self.assertEqual(by_name["AirPods Pro"]["boitier"], 50)
        self.assertEqual(by_name["Magic Keyboard"]["charge"], True)
        self.assertEqual(by_name["Magic Mouse"]["niveau"], 70)

        def broken_cmd(*_cmd: str) -> bytes:
            raise subprocess.SubprocessError("command failed")

        with self.assertLogs("core.batteries", level="WARNING"):
            self.assertEqual(batteries.read_local_batteries(platform="darwin", run_cmd=broken_cmd), [])

        with tempfile.TemporaryDirectory() as folder:
            mac_file = Path(folder) / "mac.json"
            mac_file.write_text(
                json.dumps(
                    {
                        "lu_a": datetime.datetime.now(datetime.UTC).isoformat(),
                        "appareils": [{"nom": "Mac", "niveau": 50, "connecte": True}],
                    }
                ),
                encoding="utf-8",
            )
            relayed = batteries.read_local_batteries(platform="linux", mac_file=mac_file)
            self.assertEqual(relayed[0]["nom"], "Mac")

    def test_server_read_batteries_delegates_to_core(self) -> None:
        with mock.patch.object(server, "read_local_batteries", return_value=[{"nom": "Mac", "niveau": 99}]) as reader:
            self.assertEqual(server.read_batteries(), [{"nom": "Mac", "niveau": 99}])
        reader.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
