#!/usr/bin/env python3
"""Characterization of the VIN lookup paths of api/home/car.py (car_state and car_command).

Offline: the bridge HTTP call, the hosting probe and the caches are replaced by fakes.

python3 -I tests/test_api_home_car_state.py
"""

from __future__ import annotations

import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.home import car as home_car  # noqa: E402


def _reset_state() -> None:
    """Forget the VIN, the last state and the caches between tests."""
    home_car.CAR_STATE.update(vin=None, last_summary=None, sent_at={}, caches={}, remembered=None)


class CarStateVinTests(unittest.TestCase):
    """VIN lookup of `car_state` and `car_command`: fetched once, cached, missing, or refused on an expired session."""

    def setUp(self) -> None:
        _reset_state()
        self.addCleanup(_reset_state)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bridge_dir = Path(folder.name)
        (self.bridge_dir / "config.json").write_text("{}", encoding="utf-8")

    def _patches(self, car_call: Any) -> list[Any]:
        """Patches isolating `car_state`/`car_command` from the bridge except for `car_call`."""
        return [
            mock.patch.object(home_car, "CAR_BRIDGE_DIR", self.bridge_dir),
            mock.patch.object(home_car, "car_hosting", return_value=None),
            mock.patch.object(home_car, "car_extras", return_value={}),
            mock.patch.object(home_car, "car_cached", return_value=None),
            mock.patch.object(home_car, "car_summary", side_effect=lambda status: {"summary": status}),
            mock.patch.object(home_car, "car_remember"),
            mock.patch.object(home_car, "car_call", side_effect=car_call),
        ]

    def _run(self, car_call: Any, func: Any, *args: Any) -> Any:
        """Start the patches for the test, then call `func(*args)`."""
        patches = self._patches(car_call)
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        return func(*args)

    def test_state_fetches_vin_once_then_reads_cached_status(self) -> None:
        calls: list[str] = []

        def car_call(path: str, timeout: int = 0) -> Any:
            calls.append(path)
            return [{"vin": "VIN1"}] if path == "/get_vehicles" else {"km": 12}

        payload = self._run(car_call, home_car.car_state)
        self.assertEqual(calls, ["/get_vehicles", "/get_vehicleinfo/VIN1?from_cache=1"])
        self.assertEqual(home_car.CAR_STATE["vin"], "VIN1")
        self.assertEqual(payload["connexion"], "ok")
        self.assertEqual(payload["etat"], {"summary": {"km": 12}})
        calls.clear()
        home_car.car_state()
        self.assertEqual(calls, ["/get_vehicleinfo/VIN1?from_cache=1"])

    def test_state_without_vehicle_keeps_vin_empty(self) -> None:
        calls: list[str] = []

        def car_call(path: str, timeout: int = 0) -> Any:
            calls.append(path)
            return [] if path == "/get_vehicles" else {}

        payload = self._run(car_call, home_car.car_state)
        self.assertIsNone(home_car.CAR_STATE["vin"])
        # Current behaviour, kept as is: the status call still goes out with the "None" VIN and the state stays "ok".
        self.assertEqual(calls, ["/get_vehicles", "/get_vehicleinfo/None?from_cache=1"])
        self.assertEqual(payload["connexion"], "ok")

    def test_state_reports_expired_session_on_http_error(self) -> None:
        def car_call(path: str, timeout: int = 0) -> Any:
            raise urllib.error.HTTPError(path, 401, "unauthorized", None, None)  # type: ignore[arg-type]  # fake headers

        payload = self._run(car_call, home_car.car_state)
        self.assertEqual(payload["connexion"], "expiree")

    def test_command_fetches_vin_and_formats_the_path(self) -> None:
        calls: list[str] = []

        def car_call(path: str, timeout: int = 0) -> Any:
            calls.append(path)
            return [{"vin": "VIN2"}] if path == "/get_vehicles" else {"ok": True}

        self.assertTrue(self._run(car_call, home_car.car_command, {"action": "verrouiller"}))
        self.assertEqual(calls, ["/get_vehicles", "/lock_door/VIN2/1"])

    def test_command_without_vin_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            self._run(lambda path, timeout=0: [{}], home_car.car_command, {"action": "verrouiller"})


if __name__ == "__main__":
    unittest.main()
