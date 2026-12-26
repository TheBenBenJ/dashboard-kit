#!/usr/bin/env python3
"""Characterization test of the Health export importer (tools/import_health_export.py).

A small made-up export.zip (steps from two devices, distance, energy, floors, heart rate, resting heart rate, weight,
VO2 max, sleep stages from two sources, workouts) is imported into a temporary store with a fixed date. What the
importer prints and writes (sante-historique.json) is frozen by a hash taken before the importer's readability
refactoring, plus direct checks of the rules (the device that counted most steps wins, sleep under two hours is
dropped, heart-rate samples only for the last 21 days).

python3 -I tests/test_import_health_export.py
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import sys
import tempfile
import types
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
import import_health_export as importer  # noqa: E402


class FixedDate(datetime.date):
    """`date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> FixedDate:
        return cls(2026, 11, 24)


FAKE_DATETIME = types.SimpleNamespace(
    date=FixedDate, datetime=datetime.datetime, timedelta=datetime.timedelta, time=datetime.time
)


def record(
    kind: str, day: str, value: float, source: str = "Apple Watch", start: str = "07:00:00", end: str | None = None
) -> str:
    """One Apple Health `Record` XML line."""
    end_date = f"{day} {end}" if end else f"{day} {start}"
    return (
        f'<Record type="{kind}" sourceName="{source}" startDate="{day} {start} +0100" endDate="{end_date} +0100" '
        f'value="{value}"/>'
    )


def sleep(night_day: str, stage: str, start: str, end: str, source: str = "Apple Watch") -> str:
    """One Apple Health sleep-analysis record of a night."""
    return (
        f'<Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="{source}" '
        f'startDate="{night_day} {start} +0100" endDate="{night_day} {end} +0100" '
        f'value="HKCategoryValueSleepAnalysis{stage}"/>'
    )


def export_xml() -> str:
    """A small Apple Health export document covering steps, heart rate, energy and sleep."""
    q = "HKQuantityTypeIdentifier"
    records = [
        record(q + "StepCount", "2026-11-10", 4000, "Apple Watch"),
        record(q + "StepCount", "2026-11-10", 6500, "iPhone de Camille"),
        record(q + "StepCount", "2026-11-11", 8000, "Apple Watch"),
        record(q + "DistanceWalkingRunning", "2026-11-10", 3.25, "Apple Watch"),
        record(q + "DistanceWalkingRunning", "2026-11-10", 4.8, "iPhone de Camille"),
        record(q + "ActiveEnergyBurned", "2026-11-10", 310.4, "Apple Watch"),
        record(q + "FlightsClimbed", "2026-11-10", 7, "iPhone de Camille"),
        record(q + "HeartRate", "2026-11-10", 61.4, start="08:15:00"),
        record(q + "HeartRate", "2026-10-01", 59, start="08:15:00"),
        record(q + "RestingHeartRate", "2026-11-10", 52),
        record(q + "BodyMass", "2026-11-11", 80.4),
        record(q + "VO2Max", "2026-11-11", 47.2),
        sleep("2026-11-11", "AsleepCore", "00:30:00", "03:30:00"),
        sleep("2026-11-11", "AsleepDeep", "03:30:00", "05:00:00"),
        sleep("2026-11-11", "AsleepREM", "05:00:00", "06:15:00"),
        sleep("2026-11-11", "Awake", "06:15:00", "06:30:00"),
        sleep("2026-11-12", "AsleepCore", "01:00:00", "02:00:00", "iPhone de Camille"),
        sleep("2026-11-12", "AsleepCore", "22:00:00", "23:55:00", "iPhone de Camille"),
    ]
    workouts = [
        '<Workout workoutActivityType="HKWorkoutActivityTypeRunning" startDate="2026-11-10 18:00:00 +0100" '
        'duration="31.5" durationUnit="min">'
        '<WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" sum="5.321"/>'
        '<WorkoutStatistics type="HKQuantityTypeIdentifierActiveEnergyBurned" sum="402.6"/></Workout>',
        '<Workout workoutActivityType="HKWorkoutActivityTypeTraditionalStrengthTraining" '
        'startDate="2026-11-11 12:00:00 +0100" duration="3600" durationUnit="s">'
        '<WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" sum="0"/></Workout>',
        '<Workout workoutActivityType="HKWorkoutActivityTypeSurfingSports" '
        'startDate="2026-11-09 09:00:00 +0100" duration="1800"/>',
    ]
    return '<?xml version="1.0"?><HealthData>' + "".join(records + workouts) + "</HealthData>"


class ImporterTests(unittest.TestCase):
    """The Health export importer: summary line and frozen output, rules, instant parser."""

    def run_import(self) -> tuple[str, dict, str]:
        """Import a zipped synthetic export; return what it printed, the history written and its raw text."""
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            archive = folder / "export.zip"
            with zipfile.ZipFile(archive, "w") as bundle:
                bundle.writestr("apple_health_export/export.xml", export_xml())
            store = folder / "stores"
            store.mkdir()
            with (
                mock.patch.object(importer, "store_path", lambda name, ensure=False: store / name),
                mock.patch.object(importer, "datetime", FAKE_DATETIME),
                mock.patch.object(sys, "argv", ["import_health_export.py", str(archive)]),
                redirect_stdout(out),
            ):
                importer.main()
            text = (store / "sante-historique.json").read_text(encoding="utf-8")
        return out.getvalue(), json.loads(text), text

    def test_the_summary_line_and_the_frozen_output(self) -> None:
        printed, _, text = self.run_import()
        self.assertEqual(printed, "historique : 4 jours du 2026-11-10 au 2026-11-13, 3 séances\n")
        self.assertEqual(hashlib.sha256((printed + text).encode("utf-8")).hexdigest()[:16], "00b5fb0784774a32")

    def test_the_rules(self) -> None:
        """The import rules: preferred step device, resting heart rate, floors, sleep and daytime heart rate per day."""
        _, data, _ = self.run_import()
        days = {d["date"]: d for d in data["jours"]}
        first = days["2026-11-10"]
        self.assertEqual((first["pas"], first["appareil_pas"], first["distance_km"]), (6500, "téléphone", 4.8))
        self.assertEqual((first["fc_repos"], first["etages"]), (52.0, 7))
        self.assertEqual(days["2026-11-11"]["appareil_pas"], "montre")
        self.assertEqual(days["2026-11-11"]["sommeil_h"], 5.75)
        self.assertNotIn("sommeil_h", days["2026-11-12"])
        self.assertEqual(data["fc_journee"], {"2026-11-10": [["08:15", 61]]})
        self.assertEqual([s["type"] for s in data["seances"]], ["SurfingSports", "Course", "Musculation"])
        run = data["seances"][1]
        self.assertEqual((run["duree_min"], run["distance_km"], run["energie_kcal"]), (31.5, 5.32, 403))
        self.assertEqual(data["importe_le"], "2026-11-24")

    def test_the_instant_parser(self) -> None:
        """Export instants become naive local datetimes."""
        self.assertEqual(importer.instant("2026-11-10 08:15:00 +0100"), datetime.datetime(2026, 11, 10, 8, 15))


if __name__ == "__main__":
    unittest.main()
