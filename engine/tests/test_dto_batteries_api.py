#!/usr/bin/env python3
"""Characterization test for the RemoteBattery dataclass in batteries.py.

Freezes clocks and file content so the JSON output is deterministic. The test
passes on the original dict-based code and continues to pass after converting
to the RemoteBattery dataclass.

python3 -I tests/test_dto_batteries_api.py
"""

from __future__ import annotations

import datetime
import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402,F401

from api.home import batteries as home_batteries  # noqa: E402
from api.home import car as home_car  # noqa: E402
from core.paths import store_path  # noqa: E402

# Fixed instant for all tests: 2026-06-15 14:30 UTC.
# We compute the expected stamp using astimezone() with no tz arg (local tz),
# so the test passes on both the dev machine (Paris) and CI (UTC).
_FIX_DATE = datetime.datetime(2026, 6, 15, 14, 30, 0, tzinfo=datetime.UTC)
_FIX_STAMP = _FIX_DATE.astimezone().isoformat()
_FIX_TIME = _FIX_DATE.timestamp()


# ---------------------------------------------------------------------------
# Fixed-clock helper: avoids datetime.now() / time.time() flakiness.
# ---------------------------------------------------------------------------


class _FixedNow(datetime.datetime):
    """A datetime subclass that returns a fixed instant for now()/utcnow()."""

    _FROZEN: datetime.datetime = _FIX_DATE

    @classmethod
    def now(cls, tz=None) -> datetime.datetime:
        if tz is None:
            return cls._FROZEN
        return cls._FROZEN.astimezone(tz)

    @classmethod
    def utcnow(cls) -> datetime.datetime:
        return cls._FROZEN


def _patch_datetime() -> mock._patch:
    """Patch home_batteries.datetime.datetime so now() returns _FIX_DATE (UTC)."""
    return mock.patch.object(home_batteries.datetime, "datetime", _FixedNow)


def _patch_time() -> mock._patch:
    """Patch home_batteries.time.time() to return a fixed timestamp."""
    return mock.patch.object(home_batteries.time, "time", return_value=_FIX_TIME)


def _write_ble(devices: list[dict[str, Any]]) -> mock._patch:
    path = api_fakes.SANDBOX / "dashboard-batteries-ble.json"
    path.write_text(json.dumps({"lu_a": _FIX_STAMP, "appareils": devices}), encoding="utf-8")
    return mock.patch.object(home_batteries, "BATTERIES_BLE_FILE", path)


def _write_adb(devices: list[dict[str, Any]]) -> mock._patch:
    path = api_fakes.SANDBOX / "dashboard-batteries-adb.json"
    path.write_text(json.dumps({"lu_a": _FIX_STAMP, "lu": True, "appareils": devices}), encoding="utf-8")
    return mock.patch.object(home_batteries, "BATTERIES_ADB_FILE", path)


# ---------------------------------------------------------------------------
# Tests: each reader returns the same JSON text before and after conversion.
# ---------------------------------------------------------------------------


class TestCarBatteriesJson(unittest.TestCase):
    """Car batteries: traction + 12 V, with and without a date."""

    def test_car_batteries_json(self) -> None:
        """Car with a valid date produces the expected JSON key order."""
        state = {
            "etat": {
                "batterie": 71.4,
                "charge": "InProgress",
                "autonomie_elec": 180.6,
                "releve": _FIX_STAMP,
                "batterie_12v": 12.4,
            }
        }
        with _patch_datetime(), _patch_time():
            with mock.patch.object(home_car, "car_state", return_value=state):
                result = home_batteries.read_car_batteries()

        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 2)
        # Freeze the exact JSON text (ensure_ascii=True keeps the NBSP and accented chars escaped).
        self.assertEqual(
            json.dumps(result, ensure_ascii=True),
            '[{"nom": "Peugeot 208", "type": "voiture", "court": "208", '
            '"niveau": 71, "charge": true, "connecte": true, "sans_alerte": true, '
            '"releve": "' + _FIX_STAMP + '", "detail_date": true, '
            '"detail": "En charge \\u00b7 181 km \\u00b7 relev\\u00e9 \\u00e0 16\\u00a0h\\u00a030"}, '
            '{"nom": "Peugeot 208, batterie 12 V", "type": "rk-eclair", "court": "208 12 V", '
            '"niveau": 12, "charge": false, "connecte": true, "seuil": 50, '
            '"critique": 30, "releve": "' + _FIX_STAMP + '", "detail_date": true, '
            '"detail": "Relev\\u00e9 \\u00e0 16\\u00a0h\\u00a030"}]',
        )

    def test_car_no_date(self) -> None:
        """Car without a date: releve is None (written as null), sans_alerte still present."""
        undated = {"etat": {"batterie": 10, "branchee": True}}
        with _patch_datetime(), _patch_time():
            with mock.patch.object(home_car, "car_state", return_value=undated):
                result = home_batteries.read_car_batteries()

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["nom"], "Peugeot 208")
        self.assertIsNone(result[0]["releve"])
        self.assertTrue(result[0]["sans_alerte"])
        self.assertNotIn("seuil", result[0])
        self.assertNotIn("critique", result[0])
        # Freeze the JSON text.
        self.assertEqual(
            json.dumps(result, ensure_ascii=True),
            '[{"nom": "Peugeot 208", "type": "voiture", "court": "208", '
            '"niveau": 10, "charge": false, "connecte": true, "sans_alerte": true, '
            '"releve": null, "detail_date": true, "detail": "Branch\\u00e9e"}]',
        )


class TestBleBatteriesJson(unittest.TestCase):
    """BLE batteries: iPhone + empty name filtering."""

    def test_ble_batteries_json(self) -> None:
        """BLE reader keeps named devices and sets ble=True, connecte via time."""
        devices = [{"nom": "iPhone", "niveau": 55, "connecte": True}, {"nom": "", "niveau": 1}, {"nom": "X"}]
        with _patch_datetime(), _patch_time():
            with _write_ble(devices):
                result = home_batteries.read_ble_batteries()

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["nom"], "iPhone")
        self.assertEqual(result[0]["type"], "telephone")
        self.assertTrue(result[0]["ble"])
        self.assertTrue(result[0]["connecte"])
        # Freeze the JSON text.
        self.assertEqual(
            json.dumps(result, ensure_ascii=True),
            '[{"nom": "iPhone", "type": "telephone", "niveau": 55, '
            '"charge": false, "connecte": true, "ble": true, '
            '"releve": "' + _FIX_STAMP + '", "detail_date": true, '
            '"detail": "Relev\\u00e9 \\u00e0 16\\u00a0h\\u00a030"}]',
        )


class TestChromecastBatteriesJson(unittest.TestCase):
    """Chromecast batteries: remote control with freshness."""

    def test_chromecast_batteries_json(self) -> None:
        """Chromecast reader sets frais_h and connects when lu=True."""
        with _patch_datetime(), _patch_time():
            with _write_adb([{"nom": "Télécommande", "niveau": 40}]):
                result = home_batteries.read_chromecast_batteries()

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["type"], "telecommande")
        self.assertEqual(result[0]["frais_h"], 720)
        self.assertTrue(result[0]["connecte"])
        # Freeze the JSON text.
        self.assertEqual(
            json.dumps(result, ensure_ascii=True),
            '[{"nom": "T\\u00e9l\\u00e9commande", "type": "telecommande", '
            '"niveau": 40, "charge": false, "connecte": true, '
            '"releve": "' + _FIX_STAMP + '", "frais_h": 720, '
            '"detail_date": true, "detail": "Relev\\u00e9 \\u00e0 16\\u00a0h\\u00a030"}]',
        )


class TestWatchBatteriesJson(unittest.TestCase):
    """Watch batteries: Garmin watch from garmin.json."""

    def test_watch_batteries_json(self) -> None:
        """Watch reader reads garmin.json and formats the detail."""
        store_path("garmin.json", ensure=True).write_text(
            json.dumps({"batterie": {"nom": "Forerunner", "niveau": 60, "releve": "2026-05-05T08:00:00"}}),
            encoding="utf-8",
        )
        with _patch_datetime(), _patch_time():
            result = home_batteries.read_watch_batteries()

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["nom"], "Forerunner")
        self.assertEqual(result[0]["frais_h"], 48)
        self.assertFalse(result[0]["connecte"])
        # Freeze the JSON text.
        self.assertEqual(
            json.dumps(result, ensure_ascii=True),
            '[{"nom": "Forerunner", "type": "montre", "niveau": 60, '
            '"charge": false, "connecte": false, '
            '"releve": "2026-05-05T08:00:00", "frais_h": 48, '
            '"detail_date": true, '
            '"detail": "\\u00c0 la fin de la s\\u00e9ance du mar.\\u00a05\\u00a0mai"}]',
        )


class TestRemoteBatteryDataclass(unittest.TestCase):
    """Verify the RemoteBattery dataclass exists and serializes correctly."""

    def test_remote_battery_exists(self) -> None:
        """RemoteBattery dataclass must exist with the expected fields."""
        self.assertTrue(hasattr(home_batteries, "RemoteBattery"))
        cls = getattr(home_batteries, "RemoteBattery")
        field_names = {f.name for f in cls.__dataclass_fields__.values()}
        expected = {"name", "kind", "level", "charging", "connected", "read_at", "dated_detail", "detail"}
        self.assertTrue(expected.issubset(field_names), f"Missing fields: {expected - field_names}")

    def test_to_dict_wire_order(self) -> None:
        """to_dict() must produce keys in the wire order, respecting OMITTED."""
        cls = getattr(home_batteries, "RemoteBattery")
        obj = cls(
            name="Test Device",
            kind="telephone",
            level=75,
            charging=True,
            connected=True,
            read_at="2026-06-15T16:30:00",
            dated_detail=True,
            detail="Connecté",
        )
        result = obj.to_dict()
        keys = list(result.keys())
        # Check the exact wire key order.
        self.assertEqual(
            keys,
            ["nom", "type", "niveau", "charge", "connecte", "releve", "detail_date", "detail"],
        )
        self.assertEqual(result["nom"], "Test Device")
        self.assertEqual(result["type"], "telephone")
        self.assertEqual(result["niveau"], 75)
        self.assertTrue(result["charge"])
        self.assertTrue(result["connecte"])
        self.assertNotIn("court", result)
        self.assertNotIn("sans_alerte", result)
        self.assertNotIn("seuil", result)
        self.assertNotIn("critique", result)
        self.assertNotIn("ble", result)
        self.assertNotIn("frais_h", result)

    def test_to_dict_with_all_fields(self) -> None:
        """to_dict() with all optional fields must include them in wire order."""
        cls = getattr(home_batteries, "RemoteBattery")
        obj = cls(
            name="Full Device",
            kind="voiture",
            level=80,
            charging=False,
            connected=True,
            read_at="2026-06-15T16:30:00",
            dated_detail=False,
            detail="Test",
            short="Full",
            no_alert=True,
            warning_percent=25,
            critical_percent=15,
            ble=False,
            freshness_hours=200,
        )
        result = obj.to_dict()
        keys = list(result.keys())
        self.assertEqual(
            keys,
            [
                "nom",
                "type",
                "court",
                "niveau",
                "charge",
                "connecte",
                "sans_alerte",
                "seuil",
                "critique",
                "ble",
                "releve",
                "frais_h",
                "detail_date",
                "detail",
            ],
        )
        self.assertEqual(result["court"], "Full")
        self.assertTrue(result["sans_alerte"])
        self.assertEqual(result["seuil"], 25)
        self.assertEqual(result["critique"], 15)
        self.assertFalse(result["ble"])
        self.assertEqual(result["frais_h"], 200)

    def test_to_dict_none_releve_is_written(self) -> None:
        """When releve is None, it must be written (not omitted)."""
        cls = getattr(home_batteries, "RemoteBattery")
        obj = cls(
            name="No Date",
            kind="voiture",
            level=10,
            charging=False,
            connected=True,
            read_at=None,
            dated_detail=True,
            detail="Branché",
        )
        result = obj.to_dict()
        self.assertIsNone(result["releve"])
        self.assertIn("releve", result)


if __name__ == "__main__":
    unittest.main()
