#!/usr/bin/env python3
"""Characterization tests for collectors/garmin.py (Garmin Connect collector, run by refresh.py as a script).

Everything is offline: the `garminconnect` library is replaced by a deterministic fake, files go to a temporary
directory (HOME and DASHBOARD_DATA), the clock and the time zone are fixed. The scenarios freeze what the collector
prints, writes and asks the library (the order of the calls included), so a readability refactoring can be checked
byte for byte. Set GARMIN_COLLECTOR_PATH to run the same scenarios on another copy of the module (old vs new).

python3 -I tests/test_collector_garmin.py
"""

from __future__ import annotations

import contextlib
import datetime as real_datetime
import hashlib
import importlib.util
import io
import json
import os
import runpy
import struct
import sys
import tempfile
import time
import types
import unittest
import zipfile
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

MODULE_PATH = Path(os.environ.get("GARMIN_COLLECTOR_PATH") or ROOT / "collectors/garmin.py")
FIXED_TODAY = real_datetime.date(2026, 11, 24)
FIXED_NOW = real_datetime.datetime(2026, 11, 24, 18, 30, 15)
os.environ["TZ"] = "Europe/Paris"
time.tzset()


class FixedDate(real_datetime.date):
    """`date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> real_datetime.date:
        return FIXED_TODAY


class FixedDateTime(real_datetime.datetime):
    """`datetime` whose `now()` returns the frozen test moment."""

    @classmethod
    def now(cls, tz: Any = None) -> real_datetime.datetime:
        return FIXED_NOW


FIXED_DATETIME_MODULE = types.SimpleNamespace(
    date=FixedDate, datetime=FixedDateTime, timedelta=real_datetime.timedelta, UTC=real_datetime.UTC
)


def epoch_ms(day: str, hour: int, minute: int = 0) -> int:
    """Epoch milliseconds (UTC) of a day (YYYY-MM-DD) and a time."""
    year, month, number = (int(part) for part in day.split("-"))
    moment = real_datetime.datetime(year, month, number, hour, minute, tzinfo=real_datetime.UTC)
    return int(moment.timestamp() * 1000)


def fit_file(level: int, timestamp: int) -> bytes:
    """A minimal FIT file: one definition and one message 104 (253 timestamp, 2 percentage)."""
    definition = bytes([0x40, 0, 0]) + struct.pack("<H", 104) + bytes([2, 253, 4, 0x86, 2, 1, 2])
    data = bytes([0x00]) + struct.pack("<I", timestamp) + bytes([level])
    body = definition + data
    return bytes([12, 0x20, 0, 0]) + struct.pack("<I", len(body)) + b".FIT" + body


def zipped(content: bytes) -> bytes:
    """A ZIP archive holding `content` as `activity.fit`."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("activity.fit", content)
    return buffer.getvalue()


class GarminConnectConnectionError(Exception):
    """Stand-in for the connection error of the `garminconnect` library."""

    pass


class FakeGarmin:
    """Deterministic stand-in for garminconnect.Garmin; `failures` maps a method (or (method, date)) to an error."""

    failures: dict[Any, Exception] = {}
    calls: list[tuple[Any, ...]] = []
    battery_level = 64
    ActivityDownloadFormat = types.SimpleNamespace(ORIGINAL="original")

    def _guard(self, name: str, *args: Any) -> None:
        """Record the call, then raise the failure registered for this call (or for its first argument)."""
        FakeGarmin.calls.append((name, *args))
        for key in ((name, args[0] if args else None), name):
            if key in FakeGarmin.failures:
                raise FakeGarmin.failures[key]

    def login(self, tokenstore: str) -> None:
        """Record the login with the name of the token folder (or raise its registered failure)."""
        self._guard("login", Path(tokenstore).name)

    def get_user_summary(self, day: str) -> dict[str, Any]:
        """Daily summary whose figures grow with the day of the month; the 20th answers nothing."""
        self._guard("get_user_summary", day)
        n = int(day[-2:])
        if n == 20:
            return {}
        return {
            "totalSteps": 1000 * n,
            "totalDistanceMeters": 800 * n,
            "activeKilocalories": 300 + n,
            "bmrKilocalories": 1700,
            "restingHeartRate": 50 + n % 5,
            "minHeartRate": 45,
            "maxHeartRate": 150 + n,
            "averageStressLevel": 30,
            "bodyBatteryHighestValue": 90,
            "bodyBatteryLowestValue": 20,
            "bodyBatteryMostRecentValue": 55,
            "moderateIntensityMinutes": 10,
            "vigorousIntensityMinutes": 5,
            "floorsAscended": 4,
            "intensityMinutesGoal": 150,
            "dailyStepGoal": 8000,
            "bodyBatteryChargedValue": 60 if n % 2 else None,
            "bodyBatteryDrainedValue": 55,
            "sedentarySeconds": 40000,
            "activeSeconds": 3000,
            "highlyActiveSeconds": 600,
        }

    def get_sleep_data(self, day: str) -> dict[str, Any]:
        """Sleep of the night; every seventh day of the month has no sleep data."""
        self._guard("get_sleep_data", day)
        if int(day[-2:]) % 7 == 0:
            return {"dailySleepDTO": {}}
        return {
            "dailySleepDTO": {
                "sleepTimeSeconds": 27000,
                "deepSleepSeconds": 5400,
                "remSleepSeconds": 6300,
                "lightSleepSeconds": 15000,
                "awakeSleepSeconds": 900,
                "sleepStartTimestampLocal": epoch_ms(day, 22, 30),
                "sleepEndTimestampLocal": epoch_ms(day, 6, 45),
                "sleepScores": {"overall": {"value": 81}},
                "avgSleepStress": 17,
                "awakeCount": 2,
                "avgHeartRate": 49,
                "sleepNeed": {"actual": 480},
            }
        }

    def get_heart_rates(self, day: str) -> dict[str, Any]:
        """Heart-rate samples of a run morning; 2026-11-17 has none."""
        self._guard("get_heart_rates", day)
        if day == "2026-11-17":
            return {"heartRateValues": None}
        samples = [
            [epoch_ms(day, 6, 0), 60],
            [epoch_ms(day, 6, 2), 150],
            [epoch_ms(day, 6, 4), 155],
            [epoch_ms(day, 6, 20), 160],
            [epoch_ms(day, 6, 24), None],
            [epoch_ms(day, 7, 0), 70],
            [epoch_ms(day, 7, 2), 141],
        ]
        return {"heartRateValues": samples}

    def get_hrv_data(self, day: str) -> dict[str, Any]:
        """Overnight HRV summary with its balanced baseline."""
        self._guard("get_hrv_data", day)
        return {
            "hrvSummary": {
                "lastNightAvg": 48,
                "weeklyAvg": 50,
                "baseline": {"balancedLow": 40, "balancedUpper": 60},
                "status": "BALANCED",
            }
        }

    def get_spo2_data(self, day: str) -> dict[str, Any]:
        """Canned SpO2 averages of the night."""
        self._guard("get_spo2_data", day)
        return {"averageSpO2": 95, "lowestSpO2": 90}

    def get_respiration_data(self, day: str) -> dict[str, Any]:
        """Canned sleeping and waking respiration rates."""
        self._guard("get_respiration_data", day)
        return {"avgSleepRespirationValue": 13.5, "avgWakingRespirationValue": 16.0}

    def get_body_battery(self, day: str) -> list[dict[str, Any]]:
        """Body Battery samples of the morning, one of them missing."""
        self._guard("get_body_battery", day)
        return [{"bodyBatteryValuesArray": [[epoch_ms(day, 8), 40], [epoch_ms(day, 9), None], [epoch_ms(day, 10), 70]]}]

    def get_stress_data(self, day: str) -> dict[str, Any]:
        """Stress samples of the morning, one negative and one missing."""
        self._guard("get_stress_data", day)
        values = [[epoch_ms(day, 8), 20], [epoch_ms(day, 8, 30), 40], [epoch_ms(day, 9), -1], [epoch_ms(day, 10), None]]
        return {"stressValuesArray": values}

    def get_body_composition(self, start: str, end: str) -> dict[str, Any]:
        """Weigh-ins, one of them old and one without a weight."""
        self._guard("get_body_composition", start, end)
        return {
            "dateWeightList": [
                {"calendarDate": "2026-11-24T00:00:00", "weight": 78400},
                {"calendarDate": "2026-11-20", "weight": 78950},
                {"calendarDate": "2026-01-01", "weight": 80000},
                {"calendarDate": "2026-11-21", "weight": None},
            ]
        }

    def connectapi(self, path: str) -> list[dict[str, Any]]:
        """VO2 max of the days of a run, out of order; one of them was not kept by the store."""
        self._guard("connectapi", path)
        return [
            {"generic": {"calendarDate": "2026-11-22", "vo2MaxPreciseValue": 47.3, "vo2MaxValue": 47}},
            {"generic": {"calendarDate": "2026-10-28", "vo2MaxPreciseValue": 45.9, "vo2MaxValue": 46}},
            {"generic": None},
        ]

    def get_fitnessage_data(self, day: str) -> dict[str, Any]:
        """Canned fitness age."""
        self._guard("get_fitnessage_data", day)
        return {"chronologicalAge": 38, "fitnessAge": 33.46, "achievableFitnessAge": 31.04}

    def get_race_predictions(self) -> list[dict[str, Any]]:
        """Canned race predictions."""
        self._guard("get_race_predictions")
        return [{"time5K": 1500, "time10K": 3200, "timeHalfMarathon": 7100, "timeMarathon": 15000}]

    def get_activities(self, start: int, limit: int) -> list[dict[str, Any]]:
        """Eight runs with a strength session and a ride inserted among them."""
        self._guard("get_activities", start, limit)
        activities = [self._activity(300 + i, "running", f"2026-11-{24 - i:02d}") for i in range(8)]
        activities.insert(2, self._activity(400, "strength_training", "2026-11-22"))
        activities.insert(5, self._activity(500, "cycling", "2026-11-21"))
        return activities

    def _activity(self, activity_id: int, type_key: str, day: str) -> dict[str, Any]:
        """One activity of the list, with its distance, durations, heart rate and training effect."""
        return {
            "activityId": activity_id,
            "activityType": {"typeKey": type_key},
            "activityName": f"Sortie {activity_id}",
            "startTimeLocal": f"{day} 07:15:00",
            "distance": 5230.4,
            "movingDuration": 1800.5,
            "duration": 1900,
            "averageHR": 138,
            "maxHR": 161,
            "averageRunningCadenceInStepsPerMinute": 163.4,
            "calories": 410,
            "vO2MaxValue": 47,
            "aerobicTrainingEffect": 3.1,
            "anaerobicTrainingEffect": 0.4,
            "trainingEffectLabel": "AEROBIC_BASE",
            "hrTimeInZone_1": 100.4,
            "hrTimeInZone_2": 900.6,
            "hrTimeInZone_3": 300,
            "hrTimeInZone_4": 10,
            "fastestSplit_1000": 340.1,
            "elevationGain": 41,
            "locationName": "Lyon",
            "isPR": activity_id == 300,
            "vigorousIntensityMinutes": 3,
            "moderateIntensityMinutes": 20,
        }

    def get_activity_typed_splits(self, activity_id: int) -> dict[str, Any]:
        """Typed splits of the run at fixed offsets from its start, some without heart rate."""
        self._guard("get_activity_typed_splits", activity_id)
        base = "2026-11-24T07:15:00.0"

        def split(offset: int, kind: str, meters: float, duration: float, *heart_rates: int | None) -> dict:
            moment = real_datetime.datetime.fromisoformat(base) + real_datetime.timedelta(seconds=offset)
            return {
                "startTimeGMT": moment.isoformat() + ".0Z",
                "type": kind,
                "distance": meters,
                "elapsedDuration": duration,
                "averageHR": heart_rates[0],
                "maxHR": heart_rates[1],
            }

        return {
            "splits": [
                split(0, "RWD_RUN", 1000, 330, 130, 150),
                split(340, "RWD_RUN", 500, 160, 140, 158),
                split(600, "RWD_WALK", 80, 60, 110, 120),
                split(700, "RWD_RUN", 30, 10, 100, 110),
                split(720, "RWD_RUN", 2000, 700, None, None),
                {"startTimeGMT": "not a date", "type": "RWD_RUN", "distance": 900},
            ]
        }

    def get_activity_hr_in_timezones(self, activity_id: int) -> list[dict[str, Any]]:
        """Heart-rate zones of the activity, out of order."""
        self._guard("get_activity_hr_in_timezones", activity_id)
        return [{"zoneNumber": n, "zoneLowBoundary": 90 + 10 * n} for n in (5, 3, 1, 4, 2)]

    def get_personal_record(self) -> list[dict[str, Any]]:
        """Personal records by type."""
        self._guard("get_personal_record")
        return [
            {
                "typeId": 3,
                "value": 1500.5,
                "actStartDateTimeInGMTFormatted": "2026-10-01T06:00:00.0",
                "activityName": "5k",
                "activityId": 301,
            },
            {"typeId": 9, "value": 5, "activityId": 1},
            {"typeId": 1, "value": 0, "activityId": 2},
            {"typeId": 7, "value": 21000, "activityName": "Longue", "activityId": 303},
        ]

    def download_activity(self, activity_id: int, dl_fmt: str) -> bytes:
        """Zipped FIT file carrying the battery level; activity 999 gives a broken file."""
        self._guard("download_activity", activity_id, dl_fmt)
        if activity_id == 999:
            return zipped(b"\x0c\x20\x00\x00\x00\x00\x00\x00.FIT")
        return zipped(fit_file(FakeGarmin.battery_level, 1_100_000_000))

    def get_device_last_used(self) -> dict[str, Any]:
        """Name of the watch last used."""
        self._guard("get_device_last_used")
        return {"lastUsedDeviceName": "Forerunner 165"}

    def get_activities_by_date(self, start: str, end: str) -> list[dict[str, Any]]:
        """Older strength sessions and a run, as the history import reads them."""
        self._guard("get_activities_by_date", start, end)
        return [
            self._activity(401, "strength_training", "2026-03-02"),
            self._activity(402, "running", "2026-03-03"),
            self._activity(403, "strength_training", "2026-09-09"),
        ]

    def get_activity_exercise_sets(self, activity_id: int) -> dict[str, Any]:
        """Sets of a strength session, active and rest."""
        self._guard("get_activity_exercise_sets", activity_id)
        return {
            "exerciseSets": [
                {
                    "setType": "ACTIVE",
                    "repetitionCount": 8,
                    "weight": 40000,
                    "exercises": [{"category": "BENCH_PRESS", "name": "BARBELL_BENCH_PRESS"}],
                },
                {"setType": "REST", "repetitionCount": 0, "weight": 0},
                {"setType": "ACTIVE", "repetitionCount": None, "weight": None, "exercises": []},
            ]
        }


def fake_garminconnect_module() -> types.ModuleType:
    """Fake `garminconnect` module exposing the fake client and its connection error."""
    module = types.ModuleType("garminconnect")
    module.Garmin = FakeGarmin
    module.GarminConnectConnectionError = GarminConnectConnectionError
    return module


class Scenario:
    """A temporary HOME and data folder, a freshly loaded collector module and its captured effects."""

    def __init__(self, *, with_tokens: bool = True) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name) / "home"
        self.data = Path(self.temp.name) / "data"
        self.stores = self.data / "stores"
        self.stores.mkdir(parents=True)
        self.home.mkdir()
        if with_tokens:
            tokens = self.home / ".config/dashboard/garmin"
            tokens.mkdir(parents=True)
            (tokens / "oauth1_token.json").write_text("{}", encoding="utf-8")
        self.config = Path(self.temp.name) / "routine-config.json"
        self._saved_env = {key: os.environ.get(key) for key in ("HOME", "DASHBOARD_DATA")}
        os.environ["HOME"] = str(self.home)
        os.environ["DASHBOARD_DATA"] = str(self.data)
        FakeGarmin.failures = {}
        FakeGarmin.calls = []
        FakeGarmin.battery_level = 64
        sys.modules["garminconnect"] = fake_garminconnect_module()
        spec = importlib.util.spec_from_file_location("garmin_collector_under_test", MODULE_PATH)
        self.module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.module  # a dataclass looks its module up
        spec.loader.exec_module(self.module)
        self.module.datetime = FIXED_DATETIME_MODULE
        self.module.config_path = lambda name: self.config

    def close(self) -> None:
        """Forget the fake module, restore the environment and delete the scratch folder."""
        sys.modules.pop("garminconnect", None)
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.temp.cleanup()

    def write_store(self, name: str, content: Any) -> None:
        """Write a store of the sandbox as JSON."""
        (self.stores / name).write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")

    def read_store(self, name: str) -> Any:
        """Read a store of the sandbox back."""
        return json.loads((self.stores / name).read_text(encoding="utf-8"))

    def run_main(self) -> tuple[Any, str]:
        """Run the collector's `main()`; return its exit value and what it printed."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.module.main()
        return code, out.getvalue()

    def fingerprint(self, stdout: str) -> str:
        """Hash of everything observable: printed text, both written files and the library calls in order."""
        parts = [stdout.replace(self.temp.name, "<tmp>")]
        for name in ("garmin.json", "garmin-historique.json"):
            path = self.stores / name
            parts.append(path.read_text(encoding="utf-8") if path.is_file() else "<absent>")
        parts.append(json.dumps(FakeGarmin.calls, default=str))
        return hashlib.sha256("\n--\n".join(parts).encode("utf-8")).hexdigest()


def previous_state() -> dict[str, Any]:
    """garmin.json of an earlier run: some known days (one without the new metrics), activities with blocks."""
    days = {
        "2026-11-23": {"date": "2026-11-23", "pas": 1, "bb_courbe": [["08:00", 10]], "stress_heures": [["08:00", 5]]},
        "2026-11-15": {"date": "2026-11-15", "pas": 2, "bb_recharge": 50, "plafond": 140, "energie_kcal": 200},
        "2026-11-12": {"date": "2026-11-12", "pas": 3, "bb_recharge": 50, "plafond": 110},
        "2026-11-10": {"date": "2026-11-10", "pas": 4},
        "2026-09-01": {"date": "2026-09-01", "pas": 5, "bb_recharge": 1},
    }
    activities = [
        {"id": 300, "type": "running", "blocs": [[0, 10, 100, None, None]]},
        {"id": 301, "type": "running", "blocs": []},
    ]
    return {
        "jours": days,
        "forme": {
            "vo2max": 46,
            "releve": "2026-11-23",
            "zones_le": "2026-11-23",
            "zones_fc": [100, 110, 120, 130, 140],
        },
        "activites": activities,
        "records": [{"type": "old"}],
        "batterie": {"nom": "Montre", "niveau": 80, "activite_id": 299, "releve": "2026-11-01T00:00:00+01:00"},
    }


class GarminScenarioTests(unittest.TestCase):
    """Whole runs of the Garmin collector on a fake Garmin Connect client."""

    def scenario(self, **options: Any) -> Scenario:
        """A scenario closed at the end of the test."""
        scenario = Scenario(**options)
        self.addCleanup(scenario.close)
        return scenario

    def test_not_configured_prints_the_hint_and_exits_zero(self) -> None:
        scenario = self.scenario(with_tokens=False)
        code, stdout = scenario.run_main()
        self.assertEqual(code, 0)
        self.assertEqual(stdout, "garmin non configuré (.venv-garmin/bin/python connexion-garmin.py)\n")
        self.assertEqual(FakeGarmin.calls, [])

    def test_first_run_writes_the_store_and_the_history(self) -> None:
        scenario = self.scenario()
        code, stdout = scenario.run_main()
        self.assertEqual(code, 0)
        self.assertEqual(stdout, "garmin : 13 jours, aujourd'hui 24000 pas, FC repos 54, sommeil 7.5 h\n")
        output = scenario.read_store("garmin.json")
        self.assertEqual(output["releve_a"], "2026-11-24T18:30")
        self.assertEqual(output["source"], "Garmin Connect")
        today = output["jours"]["2026-11-24"]
        self.assertEqual((today["plafond"], today["min_plafond"]), (140, 14))
        self.assertEqual(today["fc_heures"], [["07:00", 131], ["08:00", 106]])
        self.assertEqual(today["bb_courbe"], [["09:00", 40], ["11:00", 70]])
        self.assertEqual(today["stress_heures"], [["09:00", 30]])
        self.assertEqual(today["poids_kg"], 78.4)
        self.assertEqual(output["forme"]["vo2max"], 47.3)
        self.assertEqual(output["jours"]["2026-11-22"]["vo2max"], 47.3)
        self.assertNotIn("vo2max", today)
        self.assertNotIn("2026-10-28", output["jours"])
        self.assertEqual(output["forme"]["age_physique"], 33.5)
        self.assertEqual(output["activites"][0]["blocs"], [[0, 500, 1500, 133, 158], [720, 1420, 2000, None, None]])
        self.assertEqual(sum(1 for a in output["activites"] if a.get("blocs")), 6)
        self.assertEqual(output["batterie"]["niveau"], 64)
        self.assertEqual(output["records"][1]["type"], "Plus longue sortie")
        history = scenario.read_store("garmin-historique.json")
        self.assertEqual(history["muscu_rattrape"], "2026-11-24")
        self.assertIn("series", history["activites"]["400"])
        self.assertEqual(
            scenario.fingerprint(stdout), "fd48338d7c22a3965848208e45e19f7d6b3449e31dc5da72788e87eeb21c50c5"
        )

    def test_second_run_keeps_known_blocks_and_zones(self) -> None:
        scenario = self.scenario()
        scenario.write_store("garmin.json", previous_state())
        scenario.write_store(
            "garmin-historique.json",
            {
                "muscu_rattrape": "2026-11-01",
                "jours": {"2026-11-01": {"pas": 1}},
                "activites": {"400": {"type": "strength_training", "debut": "x"}},
            },
        )
        scenario.config.write_text(json.dumps({"pacing": {"plafond_fc": 130}}), encoding="utf-8")
        _, stdout = scenario.run_main()
        output = scenario.read_store("garmin.json")
        self.assertEqual(output["activites"][0]["blocs"], [[0, 10, 100, None, None]])
        self.assertEqual(output["activites"][1]["blocs"], [])
        self.assertEqual(output["forme"]["zones_fc"], [100, 110, 120, 130, 140])
        self.assertNotIn("2026-09-01", output["jours"])
        self.assertEqual(output["jours"]["2026-11-23"]["bb_courbe"], [["09:00", 40], ["11:00", 70]])
        self.assertEqual(output["jours"]["2026-11-12"]["plafond"], 130)
        self.assertNotIn(("get_activities_by_date", "2025-01-01", "2026-11-24"), FakeGarmin.calls)
        self.assertEqual(
            scenario.fingerprint(stdout), "3c80f34e85fb68c886f14a7d29b1cc5f252662a0227ba339480824c6ad9e5491"
        )

    def test_a_session_after_the_first_run_of_the_day_updates_the_fitness(self) -> None:
        """The value of a run stayed out of the page for good: read once a day, before it, and for that day only."""
        scenario = self.scenario()
        state = previous_state()
        state["forme"]["releve"] = "2026-11-24"
        scenario.write_store("garmin.json", state)
        scenario.run_main()
        fitness = scenario.read_store("garmin.json")["forme"]
        self.assertEqual((fitness["vo2max"], fitness["age_physique"], fitness["pred_5k_s"]), (47.3, 33.5, 1500))
        self.assertIn(("connectapi", "/metrics-service/metrics/maxmet/daily/2026-10-27/2026-11-24"), FakeGarmin.calls)

    def test_no_recent_value_keeps_the_last_known(self) -> None:
        scenario = self.scenario()
        scenario.write_store("garmin.json", previous_state())
        with mock.patch.object(FakeGarmin, "connectapi", lambda self, path: []):
            scenario.run_main()
        self.assertEqual(scenario.read_store("garmin.json")["forme"]["vo2max"], 46)

    def test_every_source_failing_degrades_without_stopping(self) -> None:
        scenario = self.scenario()
        scenario.write_store("garmin.json", previous_state())
        scenario.config.write_text("not json", encoding="utf-8")
        boom = GarminConnectConnectionError("boom " + "x" * 200)
        for name in (
            "get_user_summary",
            "get_sleep_data",
            "get_heart_rates",
            "get_hrv_data",
            "get_spo2_data",
            "get_respiration_data",
            "get_body_battery",
            "get_stress_data",
            "get_body_composition",
            "connectapi",
            "get_fitnessage_data",
            "get_race_predictions",
            "get_activities",
            "get_activity_typed_splits",
            "get_activity_hr_in_timezones",
            "get_personal_record",
            "get_device_last_used",
        ):
            FakeGarmin.failures[name] = boom
        # A history path that is a directory: reading it fails, which must be reported and not stop the run.
        (scenario.stores / "garmin-historique.json").mkdir()
        FakeGarmin.battery_level = 10
        code, stdout = scenario.run_main()
        self.assertEqual(code, 0)
        self.assertIn("garmin : activités non relevées (boom", stdout)
        self.assertIn("garmin : records non relevés (boom", stdout)
        self.assertIn("garmin : batterie de la montre non relevée (boom", stdout)
        self.assertIn("garmin : historique non écrit (", stdout)
        output = scenario.read_store("garmin.json")
        self.assertEqual(len(output["jours"]["2026-11-24"]["erreur_resume"]), 120)
        self.assertEqual(output["records"], [{"type": "old"}])
        self.assertEqual(
            scenario.fingerprint(stdout), "59f0d3bce7dbf53cb33873f6c709e614be5977869d74765e183ed93a0bd18479"
        )
        incidents = json.loads((scenario.data / "logs" / "incidents.json").read_text(encoding="utf-8"))
        recorded = {(entry["rubrique"], entry["texte"].split(" : ")[0]) for entry in incidents}
        for step in ("weigh-ins", "VO2max", "fitness age", "race predictions"):
            self.assertIn(("garmin", step), recorded)
        for measure in ("_hrv_fields", "_spo2_fields", "_respiration_fields", "_body_battery_curve", "_stress_hours"):
            self.assertIn(("garmin", f"optional day measure {measure}"), recorded)
        self.assertTrue(all(entry["texte"].endswith("boom " + "x" * 155) for entry in incidents))

    def test_battery_without_new_reading_keeps_the_previous_level(self) -> None:
        scenario = self.scenario()
        state = previous_state()
        state["activites"] = []
        scenario.write_store("garmin.json", state)
        FakeGarmin.failures["get_activities"] = RuntimeError("down")
        _, stdout = scenario.run_main()
        self.assertIn("garmin : activités non relevées (down)", stdout)
        self.assertEqual(scenario.read_store("garmin.json")["batterie"]["niveau"], 80)

    def test_a_failing_split_request_is_reported_per_run_and_never_counted(self) -> None:
        scenario = self.scenario()
        FakeGarmin.failures["get_activity_typed_splits"] = RuntimeError("x" * 100)
        _, stdout = scenario.run_main()
        self.assertEqual(stdout.count("garmin : morceaux de la sortie "), 8)
        self.assertIn("garmin : morceaux de la sortie 300 non relevés (" + "x" * 80 + ")\n", stdout)
        self.assertEqual(
            scenario.fingerprint(stdout), "822e5cda1998304e3dd3135d30bd6c3be8f57366e769e68a88dacdb0dbdcfacb"
        )

    def test_login_failure_prints_the_failure_line_and_exits_one(self) -> None:
        scenario = self.scenario()
        FakeGarmin.failures["login"] = GarminConnectConnectionError("Login refused " + "y" * 300)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as raised:
            runpy.run_path(str(MODULE_PATH), run_name="__main__")
        self.assertEqual(raised.exception.code, 1)
        expected = "garmin : échec GarminConnectConnectionError Login refused " + "y" * (160 - len("Login refused "))
        self.assertEqual(out.getvalue(), expected + "\n")
        self.assertFalse((scenario.stores / "garmin.json").exists())


class PureFunctionTests(unittest.TestCase):
    """The helpers of the refactored module (skipped when GARMIN_COLLECTOR_PATH points to an older copy)."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.scenario = Scenario()
        cls.module = cls.scenario.module
        if not hasattr(cls.module, "seconds_to_hours"):
            raise unittest.SkipTest("older module without the English helpers")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.scenario.close()

    def test_seconds_to_hours(self) -> None:
        """Seconds become hours, None becomes zero."""
        self.assertEqual(self.module.seconds_to_hours(5400), 1.5)
        self.assertEqual(self.module.seconds_to_hours(None), 0.0)

    def test_local_clock_time(self) -> None:
        """Epoch milliseconds become a local clock time; zero or out-of-range values give None."""
        self.assertEqual(self.module.local_clock_time(epoch_ms("2026-11-24", 22, 30)), "22:30")
        self.assertIsNone(self.module.local_clock_time(0))
        self.assertIsNone(self.module.local_clock_time(10**30))

    def test_ceiling_load_counts_minutes_above_the_ceiling(self) -> None:
        points = [(0, 150), (120_000, 150), (1_000_000, 100), (2_000_000, 150), (2_100_000, None)]
        self.assertEqual(self.module.ceiling_load(points, 140), {"min_plafond": 9, "plafond": 140})

    def test_summarize_activity_reduces_the_garmin_payload(self) -> None:
        summary = self.module.summarize_activity({"activityId": 7, "startTimeLocal": "2026-11-24 07:15:00"})
        self.assertEqual(summary["debut"], "2026-11-24T07:15")
        self.assertEqual(summary["zones_fc_s"], [0, 0, 0, 0, 0])
        self.assertFalse(summary["pr"])
        self.assertIsNone(summary["cadence"])

    def test_store_dataclasses_keep_the_wire_key_order(self) -> None:
        if not hasattr(self.module, "ActivitySummary"):
            self.skipTest("older module without the store dataclasses")
        activity = self.module.summarize_activity({"activityId": 7, "startTimeLocal": "2026-11-24 07:15:00"})
        self.assertEqual(
            list(activity)[:6], ["id", "type", "nom", "debut", "date", "distance_km"], "activity keys in store order"
        )
        self.assertEqual(list(activity)[-3:], ["minutes_vigoureuses", "minutes_moderees", "steps"])
        totals = self.module.DailyTotals.from_garmin({"vigorousIntensityMinutes": 5, "moderateIntensityMinutes": 10})
        self.assertEqual(totals.intensity_minutes, 20)
        self.assertEqual(list(totals.to_dict())[0], "pas")
        sleep = self.module.NightSleep.from_garmin({"sleepTimeSeconds": 27000}).to_dict()
        self.assertEqual((list(sleep)[0], sleep["sommeil_h"]), ("sommeil_h", 7.5))
        self.assertEqual(self.module.Respiration(asleep=13, awake=16).to_dict(), {"resp_sommeil": 13, "resp_eveil": 16})
        self.assertEqual(self.module.BloodOxygen(average=95, lowest=90).to_dict(), {"spo2_moy": 95, "spo2_min": 90})
        battery = self.module.WatchBattery(device_name="Montre", level=64, activity_id=1, read_at="x").to_dict()
        self.assertEqual(list(battery), ["nom", "niveau", "activite_id", "releve"])

    def test_fit_last_battery_reads_the_last_valid_message(self) -> None:
        self.assertEqual(self.module.fit_last_battery(fit_file(64, 1_100_000_000)), (1_100_000_000, 64))
        self.assertEqual(self.module.fit_last_battery(fit_file(200, 5)), (None, None))


if __name__ == "__main__":
    unittest.main()
