#!/usr/bin/env python3
"""Offline unit and integration tests for the battery dataclasses.

Validates that MacBattery and AccessoryBattery serialize with the same wire keys,
order, and values as the original dicts. Also validates that read_local_batteries
returns identical output before and after the DTO conversion.

python3 -I tests/test_dto_batteries_core.py
"""

from __future__ import annotations

import json
import plistlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.batteries import AccessoryBattery, MacBattery, read_local_batteries  # noqa: E402


class MacBatteryTests(unittest.TestCase):
    """Order of keys, values, and exact fields for MacBattery."""

    def test_to_dict_key_order(self) -> None:
        """to_dict() returns keys in the wire order."""
        obj = MacBattery(
            name="MacBook Pro",
            kind="mac",
            level=85,
            charging=True,
            plugged=True,
            connected=True,
            direct=True,
            detail="En charge",
        )
        keys = list(obj.to_dict().keys())
        expected = ["nom", "type", "niveau", "charge", "secteur", "connecte", "direct", "detail"]
        self.assertEqual(keys, expected)

    def test_to_dict_values(self) -> None:
        """to_dict() returns the correct values."""
        obj = MacBattery(
            name="MacBook Pro",
            kind="mac",
            level=85,
            charging=True,
            plugged=True,
            connected=True,
            direct=True,
            detail="En charge",
        )
        result = obj.to_dict()
        self.assertEqual(result["nom"], "MacBook Pro")
        self.assertEqual(result["type"], "mac")
        self.assertEqual(result["niveau"], 85)
        self.assertTrue(result["charge"])
        self.assertTrue(result["secteur"])
        self.assertTrue(result["connecte"])
        self.assertTrue(result["direct"])
        self.assertEqual(result["detail"], "En charge")

    def test_to_dict_exact_json(self) -> None:
        """json.dumps output matches the expected wire format exactly."""
        obj = MacBattery(
            name="MacBook Pro",
            kind="mac",
            level=85,
            charging=True,
            plugged=True,
            connected=True,
            direct=True,
            detail="En charge",
        )
        self.assertEqual(
            json.dumps(obj.to_dict(), ensure_ascii=False),
            '{"nom": "MacBook Pro", "type": "mac", "niveau": 85, '
            '"charge": true, "secteur": true, "connecte": true, '
            '"direct": true, "detail": "En charge"}',
        )


class AccessoryBatteryTests(unittest.TestCase):
    """Order of keys, values, and exact fields for AccessoryBattery."""

    def test_to_dict_key_order(self) -> None:
        """to_dict() returns keys in the wire order."""
        obj = AccessoryBattery(
            name="Magic Mouse",
            kind="rk-batterie",
            connected=True,
            direct=True,
            detail="Connecté",
            level=70,
            charging=False,
        )
        keys = list(obj.to_dict().keys())
        expected = ["nom", "type", "connecte", "direct", "detail", "niveau", "charge"]
        self.assertEqual(keys, expected)

    def test_to_dict_values(self) -> None:
        """to_dict() returns the correct values."""
        obj = AccessoryBattery(
            name="Magic Mouse",
            kind="souris",
            connected=True,
            direct=True,
            detail="Connecté",
            level=70,
            charging=False,
        )
        result = obj.to_dict()
        self.assertEqual(result["nom"], "Magic Mouse")
        self.assertEqual(result["type"], "souris")
        self.assertTrue(result["connecte"])
        self.assertTrue(result["direct"])
        self.assertEqual(result["detail"], "Connecté")
        self.assertEqual(result["niveau"], 70)
        self.assertFalse(result["charge"])

    def test_to_dict_exact_json(self) -> None:
        """json.dumps output matches the expected wire format exactly."""
        obj = AccessoryBattery(
            name="Magic Mouse",
            kind="souris",
            connected=True,
            direct=True,
            detail="Connecté",
            level=70,
            charging=False,
        )
        self.assertEqual(
            json.dumps(obj.to_dict(), ensure_ascii=False),
            '{"nom": "Magic Mouse", "type": "souris", '
            '"connecte": true, "direct": true, '
            '"detail": "Connecté", "niveau": 70, "charge": false}',
        )


class BatteriesIntegrationTest(unittest.TestCase):
    """Integration test: read_local_batteries returns identical dicts before and after DTO conversion."""

    def test_read_local_batteries_output_unchanged(self) -> None:
        """read_local_batteries() returns the same dict structure as before the DTO conversion."""

        def fake_cmd(*cmd: str) -> bytes:
            if cmd[0] == "pmset":
                return (
                    " -InternalBattery-0 (id=1)\t85%; discharging; 3:00 remaining present: true\n"
                    " -Magic Mouse (id=2)\t70%; discharging; present: true\n"
                ).encode("mac_roman")
            if cmd[0] == "scutil":
                return b"Test Mac\n"
            if cmd[0] == "ioreg":
                return plistlib.dumps([{"Product": "Magic Keyboard", "BatteryPercent": 60, "BatteryStatusFlags": 1}])
            raise FileNotFoundError(cmd[0])

        devices = read_local_batteries(platform="darwin", run_cmd=fake_cmd)

        # Freeze the exact JSON output (key order, values, types)
        json_output = json.dumps(devices, ensure_ascii=False)

        # Validate structure: one Mac battery, one accessory from pmset, one from ioreg
        self.assertEqual(len(devices), 3)

        # Mac battery (from pmset InternalBattery)
        mac = devices[0]
        self.assertEqual(mac["nom"], "Test Mac")
        self.assertEqual(mac["type"], "mac")
        self.assertEqual(mac["niveau"], 85)
        self.assertFalse(mac["charge"])
        self.assertFalse(mac["secteur"])
        self.assertTrue(mac["connecte"])
        self.assertTrue(mac["direct"])
        self.assertEqual(mac["detail"], "Sur batterie")

        # Accessory from pmset (Magic Mouse)
        mouse = devices[1]
        self.assertEqual(mouse["nom"], "Magic Mouse")
        self.assertEqual(mouse["type"], "souris")
        self.assertEqual(mouse["niveau"], 70)
        self.assertFalse(mouse["charge"])
        self.assertTrue(mouse["connecte"])
        self.assertTrue(mouse["direct"])

        # Accessory from ioreg (Magic Keyboard)
        keyboard = devices[2]
        self.assertEqual(keyboard["nom"], "Magic Keyboard")
        self.assertEqual(keyboard["type"], "clavier")
        self.assertEqual(keyboard["niveau"], 60)
        self.assertTrue(keyboard["connecte"])
        self.assertTrue(keyboard["direct"])

        # Verify JSON is stable (will fail if any key order or value changes)
        expected = (
            '[{"nom": "Test Mac", "type": "mac", "niveau": 85, "charge": false, '
            '"secteur": false, "connecte": true, "direct": true, "detail": "Sur batterie"}, '
            '{"nom": "Magic Mouse", "type": "souris", "connecte": true, '
            '"direct": true, "detail": "Connecté", "niveau": 70, "charge": false}, '
            '{"nom": "Magic Keyboard", "type": "clavier", "connecte": true, '
            '"direct": true, "detail": "En charge", "niveau": 60, "charge": true}]'
        )
        self.assertEqual(json_output, expected)


if __name__ == "__main__":
    unittest.main()
