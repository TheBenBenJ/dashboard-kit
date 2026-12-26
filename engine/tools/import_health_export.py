#!/usr/bin/env python3
"""Import a full export of the Health app (export.zip) and write sante-historique.json.

Usage: python3 tools/import_health_export.py ~/Downloads/export.zip
Only activity, sleep, resting heart rate, weight and workouts are read; the clinical records are never opened.
Several devices count the same steps: for each day the device that counted the most is kept, never added up.

The JSON keys (`pas`, `fc_repos`, `sommeil_h`, `appareil_pas`...) are a French contract read by the builders and by
collectors/health.py: they are not renamed here.
"""

from __future__ import annotations

import collections
import datetime
import json
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.paths import store_path  # noqa: E402

QUANTITY_PREFIX = "HKQuantityTypeIdentifier"
SLEEP_TYPE = "HKCategoryTypeIdentifierSleepAnalysis"
SLEEP_VALUE_PREFIX = "HKCategoryValueSleepAnalysis"
WORKOUT_TYPE_PREFIX = "HKWorkoutActivityType"
RECENT_HEART_RATE_DAYS = 21  # heart-rate samples are kept for these last days only
NIGHT_CUTOFF_HOUR = 15  # sleep ending at or after this hour belongs to the next day's night
MIN_SLEEP_HOURS = 2  # a night with less sleep is not recorded
SECONDS_PER_HOUR = 3600
MINUTES_PER_HOUR = 60
TIMESTAMP_CHARS = 19  # YYYY-MM-DD HH:MM:SS
ISO_DATE_CHARS = 10  # YYYY-MM-DD
CLOCK_START = 11  # HH:MM inside a YYYY-MM-DD HH:MM:SS timestamp
CLOCK_END = 16
# Health quantity types that add up over the day -> the key of the day's row.
SUMMED_TYPES = {
    "StepCount": "pas",
    "DistanceWalkingRunning": "distance_km",
    "ActiveEnergyBurned": "energie_kcal",
    "FlightsClimbed": "etages",
}
# Single-value types (the last record of the day wins) -> the key of the day's row.
SINGLE_VALUE_TYPES = {"RestingHeartRate": "fc_repos", "BodyMass": "poids_kg", "VO2Max": "vo2max"}
WORKOUT_TYPES = {
    "Running": "Course",
    "TraditionalStrengthTraining": "Musculation",
    "MixedCardio": "Cardio",
    "Walking": "Marche",
    "Cycling": "Vélo",
}


def _nested_float_dict() -> Any:
    return collections.defaultdict(lambda: collections.defaultdict(float))


@dataclass(slots=True)
class _Export:
    """What the export's records add up to, before the days are assembled."""

    totals: Any = field(default_factory=lambda: collections.defaultdict(_nested_float_dict))  # day->key->source->sum
    singles: dict[str, dict[str, float]] = field(default_factory=lambda: collections.defaultdict(dict))
    sleep: Any = field(default_factory=lambda: collections.defaultdict(_nested_float_dict))  # night->source->stage->h
    sessions: list[dict[str, Any]] = field(default_factory=list)
    heart_rate: dict[str, list[list[Any]]] = field(default_factory=lambda: collections.defaultdict(list))


def instant(text: str) -> datetime.datetime:
    """The "YYYY-MM-DD HH:MM:SS" start of a Health timestamp."""
    return datetime.datetime.strptime(text[:TIMESTAMP_CHARS], "%Y-%m-%d %H:%M:%S")


def _add_sleep(export: _Export, attrs: dict[str, str]) -> None:
    end = instant(attrs["endDate"])
    night = (end.date() if end.hour < NIGHT_CUTOFF_HOUR else end.date() + datetime.timedelta(days=1)).isoformat()
    stage = attrs["value"].replace(SLEEP_VALUE_PREFIX, "")
    hours = (end - instant(attrs["startDate"])).total_seconds() / SECONDS_PER_HOUR
    export.sleep[night][attrs.get("sourceName")][stage] += hours


def _add_record(export: _Export, attrs: dict[str, str], recent: str) -> None:
    kind, day = attrs["type"].replace(QUANTITY_PREFIX, ""), attrs["startDate"][:ISO_DATE_CHARS]
    if kind in SUMMED_TYPES:
        export.totals[day][SUMMED_TYPES[kind]][attrs.get("sourceName")] += float(attrs["value"])
    elif kind == "HeartRate" and day >= recent:
        export.heart_rate[day].append([attrs["startDate"][CLOCK_START:CLOCK_END], round(float(attrs["value"]))])
    elif kind in SINGLE_VALUE_TYPES:
        export.singles[day][SINGLE_VALUE_TYPES[kind]] = float(attrs["value"])
    elif kind == SLEEP_TYPE:
        _add_sleep(export, attrs)


def _workout(element: ET.Element) -> dict[str, Any]:
    attrs = element.attrib
    kind = attrs["workoutActivityType"].replace(WORKOUT_TYPE_PREFIX, "")
    unit_factor = 1 if attrs.get("durationUnit") == "min" else 1 / MINUTES_PER_HOUR
    session: dict[str, Any] = {
        "date": attrs["startDate"][:ISO_DATE_CHARS],
        "type": WORKOUT_TYPES.get(kind, kind),
        "duree_min": round(float(attrs.get("duration", 0)) * unit_factor, 1),
    }
    for stat in element.findall("WorkoutStatistics"):
        if stat.attrib["type"] == QUANTITY_PREFIX + "DistanceWalkingRunning" and float(stat.attrib.get("sum") or 0) > 0:
            session["distance_km"] = round(float(stat.attrib["sum"]), 2)
        if stat.attrib["type"] == QUANTITY_PREFIX + "ActiveEnergyBurned":
            session["energie_kcal"] = round(float(stat.attrib.get("sum") or 0))
    return session


def _read_export(archive: zipfile.ZipFile) -> _Export:
    name = next(n for n in archive.namelist() if n.endswith("export.xml") or n.endswith("exportation.xml"))
    export = _Export()
    recent = (datetime.date.today() - datetime.timedelta(days=RECENT_HEART_RATE_DAYS)).isoformat()
    for _, element in ET.iterparse(archive.open(name), events=("end",)):
        if element.tag == "Record":
            _add_record(export, element.attrib, recent)
            element.clear()
        elif element.tag == "Workout":
            export.sessions.append(_workout(element))
            element.clear()
    return export


def _day_row(day: str, export: _Export) -> dict[str, Any]:
    """One day of sante-historique.json: the best device's totals, the single values, the best night's sleep."""
    row: dict[str, Any] = {"date": day}
    if export.totals[day].get("pas"):
        device = max(export.totals[day]["pas"], key=export.totals[day]["pas"].get)
        row["appareil_pas"] = "téléphone" if "iPhone" in (device or "") else "montre"
        for key, by_source in export.totals[day].items():
            value = by_source.get(device) or max(by_source.values())
            row[key] = round(value, 2 if key == "distance_km" else 0)
    row.update(export.singles.get(day, {}))
    for stages in export.sleep.get(day, {}).values():
        asleep = sum(v for k, v in stages.items() if k.startswith("Asleep"))
        if asleep > row.get("sommeil_h", 0) and asleep >= MIN_SLEEP_HOURS:
            row["sommeil_h"] = round(asleep, 2)
            row["sommeil_profond_h"] = round(stages.get("AsleepDeep", 0), 2)
            row["sommeil_paradoxal_h"] = round(stages.get("AsleepREM", 0), 2)
    return row


def main() -> None:
    """Read the export given on the command line and write the history."""
    export = _read_export(zipfile.ZipFile(Path(sys.argv[1]).expanduser()))
    days = {day: _day_row(day, export) for day in sorted(set(export.totals) | set(export.singles) | set(export.sleep))}
    output = {
        "importe_le": datetime.date.today().isoformat(),
        "jours": list(days.values()),
        "seances": sorted(export.sessions, key=lambda s: s["date"]),
        "fc_journee": {day: sorted(values) for day, values in export.heart_rate.items()},
    }
    store_path("sante-historique.json", ensure=True).write_text(
        json.dumps(output, ensure_ascii=False), encoding="utf-8"
    )
    sys.stdout.write(f"historique : {len(days)} jours du {min(days)} au {max(days)}, {len(export.sessions)} séances\n")


if __name__ == "__main__":
    main()
