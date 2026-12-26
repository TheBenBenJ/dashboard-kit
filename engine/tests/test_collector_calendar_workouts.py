#!/usr/bin/env python3
"""Characterization test of collectors/calendar_workouts.py: workouts noted in the Google calendar.

The Calendar app database is a fake SQLite file, agenda.json and the previous output are written into a temporary
data directory, the clock is frozen: nothing leaves the sandbox.

python3 -I tests/test_collector_calendar_workouts.py
"""

from __future__ import annotations

import datetime
import json
import sqlite3
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_admin_tiles as harness  # noqa: E402

NOW = datetime.datetime(2026, 11, 24, 12, 0)
CORE_DATA_EPOCH = 978307200
CALENDAR_DB = harness.HOME / "Library" / "Group Containers" / "group.com.apple.calendar" / "Calendar.sqlitedb"
OUTPUT = harness.DATA / "stores" / "seances-agenda.json"
AGENDA = harness.DATA / "stores" / "agenda.json"


def core_data(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> float:
    """Core Data timestamp (seconds since 2001-01-01 UTC) of a UTC date and time."""
    moment = datetime.datetime(year, month, day, hour, minute, tzinfo=datetime.UTC)
    return moment.timestamp() - CORE_DATA_EPOCH


def build_calendar_database() -> None:
    """Create a Calendar SQLite database with the workout events of the scenarios."""
    CALENDAR_DB.parent.mkdir(parents=True, exist_ok=True)
    CALENDAR_DB.unlink(missing_ok=True)
    con = sqlite3.connect(CALENDAR_DB)
    con.execute("CREATE TABLE Calendar (ROWID INTEGER PRIMARY KEY, title TEXT)")
    con.execute(
        "CREATE TABLE CalendarItem (ROWID INTEGER PRIMARY KEY, summary TEXT, start_date REAL, end_date REAL,"
        " all_day INTEGER, has_recurrences INTEGER, calendar_id INTEGER, entity_type INTEGER)"
    )
    con.execute(
        "CREATE TABLE OccurrenceCache (event_id INTEGER, occurrence_start_date REAL, occurrence_date REAL,"
        " day REAL, occurrence_end_date REAL, calendar_id INTEGER)"
    )
    con.execute("INSERT INTO Calendar VALUES (1, 'camille@example.org'), (2, 'Autre')")
    items = [
        (1, "Footing EF", core_data(2026, 11, 20, 18, 30), core_data(2026, 11, 20, 19, 15), 0, 0, 1, 2),
        (2, "Pecs / triceps", core_data(2026, 11, 1, 9), core_data(2026, 11, 1, 10), 0, 1, 1, 2),
        (3, "Kiné", core_data(2026, 11, 21, 9), core_data(2026, 11, 21, 10), 0, 0, 1, 2),
        (4, "📺 Match foot", core_data(2026, 11, 22, 21), core_data(2026, 11, 22, 23), 0, 0, 1, 2),
        (5, "Cardio", core_data(2026, 11, 19), core_data(2026, 11, 20), 1, 0, 1, 2),
        (6, "Footing demain", core_data(2026, 11, 25, 8), core_data(2026, 11, 25, 9), 0, 0, 1, 2),
        (7, "Footing ancien", core_data(2017, 5, 1, 8), core_data(2017, 5, 1, 9), 0, 0, 1, 2),
        (8, "Footing autre calendrier", core_data(2026, 11, 18, 8), core_data(2026, 11, 18, 9), 0, 0, 2, 2),
        (9, "Yoga", core_data(2026, 11, 18, 8), core_data(2026, 11, 18, 9), 0, 0, 1, 2),
        (10, "Dos", None, None, 0, 0, 1, 2),
    ]
    con.executemany("INSERT INTO CalendarItem VALUES (?,?,?,?,?,?,?,?)", items)
    occurrences = [
        (2, core_data(2026, 11, 3, 9), None, None, core_data(2026, 11, 3, 10), 1),
        (2, None, core_data(2026, 11, 10, 9), None, None, 1),
        (2, None, None, core_data(2026, 11, 30), None, 1),
    ]
    con.executemany("INSERT INTO OccurrenceCache VALUES (?,?,?,?,?,?)", occurrences)
    con.commit()
    con.close()


def write_agenda_json() -> None:
    """Write the `agenda.json` store with recurring and one-off workout events."""
    AGENDA.parent.mkdir(parents=True, exist_ok=True)
    events = [
        {"titre": "Footing EF", "heure": "18:30", "calendrier": "camille@example.org", "recurrent": False},
        {"titre": "Muscu dos ", "heure": "08:00", "calendrier": "camille@example.org", "recurrent": True},
        {"titre": "Pull", "calendrier": "Autre"},
        {"titre": "Dentiste", "heure": "10:00", "calendrier": "camille@example.org"},
    ]
    days = [{"date": "2026-11-23", "evenements": events}, {"date": "2026-11-24", "evenements": events}]
    AGENDA.write_text(json.dumps({"jours": days}), encoding="utf-8")


def run_scenario(module: types.ModuleType, *argv: str, base: bool, previous: dict | None, agenda: bool) -> dict:
    """Reset the sandbox, apply the scenario flags and run the collector once; returns its output file."""
    harness.reset(harness.DATA)
    OUTPUT.parent.mkdir(parents=True)
    CALENDAR_DB.unlink(missing_ok=True)
    if base:
        build_calendar_database()
    if previous is not None:
        OUTPUT.write_text(json.dumps(previous), encoding="utf-8")
    if agenda:
        write_agenda_json()
    module.datetime = harness.frozen_datetime(NOW)
    module.config_path = lambda _name: harness.DATA / "no-config.json"
    ran = harness.run_main(module, *argv)
    written = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else None
    if written:
        assert written.pop("releve_le") == "2026-11-24T12:00"
    return {**ran, "output": written}


def load() -> types.ModuleType:
    """Load the calendar-workouts collector under a private module name."""
    return harness.load_module(harness.collector_file("calendar_workouts"), "calendar_workouts_under_test")


SESSION_KEYS = ("date", "heure", "titre", "cat", "duree_min", "serie")

EXPECTED_FROM_BASE = [
    ("2026-11-03", "09:00", "Pecs / triceps", "muscu", 60, True),
    ("2026-11-10", "09:00", "Pecs / triceps", "muscu", None, True),
    ("2026-11-19", "", "Cardio", "cardio", None, False),
    ("2026-11-20", "18:30", "Footing EF", "cardio", 45, False),
    ("2026-11-24", "08:00", "Muscu dos", "muscu", None, True),
    ("2026-11-24", "18:30", "Footing EF", "cardio", None, False),
]


def sessions(output: dict) -> list[tuple]:
    """The sessions of an output as tuples of their `SESSION_KEYS` values."""
    return [tuple(s[k] for k in SESSION_KEYS) for s in output["seances"]]


class CalendarWorkoutsTests(unittest.TestCase):
    """Workouts read from the calendar database and agenda.json, kept or reported on failure."""

    def test_full_run_reads_database_then_agenda_json(self) -> None:
        got = run_scenario(load(), base=True, previous=None, agenda=True)
        self.assertEqual(got["result"], 0)
        self.assertEqual(got["stdout"], "agenda : 6 séance(s) notées, de 2026-11-03 à 2026-11-24\n")
        self.assertTrue(got["output"]["base_lue"])
        self.assertEqual(
            got["output"]["source"],
            "agenda camille@example.org (base de l'app Calendrier, puis EventKit au fil de l'eau)",
        )
        self.assertEqual(sessions(got["output"]), EXPECTED_FROM_BASE)

    def test_without_database_flag_keeps_previous_history_and_stays_silent(self) -> None:
        previous = {
            "base_lue": True,
            "seances": [
                {
                    "date": "2026-11-02",
                    "heure": "07:00",
                    "titre": "Footing",
                    "cat": "cardio",
                    "duree_min": 30,
                    "serie": False,
                }
            ],
        }
        got = run_scenario(load(), "--sans-base", base=True, previous=previous, agenda=True)
        self.assertEqual(got["stdout"], "agenda : 3 séance(s) notées, de 2026-11-02 à 2026-11-24 (base non relue)\n")
        self.assertTrue(got["output"]["base_lue"])
        self.assertEqual(
            sessions(got["output"]),
            [
                ("2026-11-02", "07:00", "Footing", "cardio", 30, False),
                ("2026-11-24", "08:00", "Muscu dos", "muscu", None, True),
                ("2026-11-24", "18:30", "Footing EF", "cardio", None, False),
            ],
        )

    def test_unreadable_database_reports_and_keeps_history(self) -> None:
        got = run_scenario(load(), base=False, previous=None, agenda=False)
        self.assertEqual(
            got["stdout"],
            "agenda : base de Calendrier illisible (OperationalError), historique gardé\n"
            "agenda : 0 séance(s) notées, de - à - (base non relue)\n",
        )
        self.assertFalse(got["output"]["base_lue"])
        self.assertEqual(got["output"]["seances"], [])

    def test_classification_rules(self) -> None:
        """Calendar titles are classified as cardio, strength or nothing by the settings' keywords."""
        module = load()
        settings = module.read_settings()
        classify = module.classify_title
        self.assertEqual(classify("Footing EF", settings), "cardio")
        self.assertEqual(classify("Séance 3 pecs", settings), "muscu")
        self.assertEqual(classify("Kiné pecs", settings), None)
        self.assertEqual(classify("📺 Footing", settings), None)
        self.assertEqual(classify("Cardio", settings), "cardio")
        self.assertEqual(classify("Dentiste", settings), None)
        self.assertEqual(classify(None, settings), None)


if __name__ == "__main__":
    unittest.main()
