#!/usr/bin/env python3
"""Offline unit tests for core/weekly_workouts.py.

python3 -I tests/test_core_weekly_workouts.py
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from core import weekly_workouts as ww  # noqa: E402

MONDAY = datetime.date(2026, 11, 23)


class CoreWeeklyWorkoutsTests(unittest.TestCase):
    """Weekly workouts: no side effect at import, pure helpers, moves, removals and sync in a temporary root."""

    def test_import_has_no_store_directory_creation_side_effect(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "DASHBOARD_DATA": folder}
            proc = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-c",
                    f"import sys; sys.path.insert(0, {str(ROOT)!r}); import core.weekly_workouts",
                ],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertFalse((Path(folder) / "stores").exists())

    def test_pure_helpers_and_state_roundtrip_with_pruning(self) -> None:
        """Week keys, Mondays and titles, and a state written then read back with old weeks pruned."""
        self.assertEqual(ww.week_key(MONDAY), "2026-W48")
        self.assertEqual(ww.monday_of(datetime.date(2026, 11, 29)), MONDAY)
        self.assertEqual(ww.normalize_title("  Séance   EF! "), "seance ef")

        with tempfile.TemporaryDirectory() as folder:
            state_file = Path(folder) / "state.json"
            self.assertEqual(ww.read_state(state_file=state_file), {})
            ww.write_state(
                {"2026-W01": {"Old": {"retiree": True}}, "2026-W48": {"EF": {"jour": 4}}}, MONDAY, state_file
            )
            loaded = ww.read_state(state_file=state_file)
            self.assertEqual(list(loaded), ["2026-W48"])

            plan = {0: "Tempo", 5: "EF"}
            moved = ww.apply_moves(plan, MONDAY, state_file=state_file)
            self.assertEqual(moved, {0: "Tempo", 4: "EF"})

    def test_sessions_done_elsewhere_match_a_missed_session_first_then_the_next_one(self) -> None:
        """An activity on a day without its own session stands for the latest missed one, else the next one."""
        plan = {0: "Tempo", 2: "Full body", 3: "Soccer", 5: "EF"}
        categories = {"Tempo": "cardio", "Full body": "muscu", "Soccer": "cardio", "EF": "cardio"}
        tracked = {"Tempo", "Full body", "EF"}

        def done(by_day: dict[int, set[str]]) -> dict[str, datetime.date]:
            return ww.sessions_done_elsewhere(
                plan, categories=categories, done_by_day=by_day, tracked=tracked, monday=MONDAY
            )

        tuesday, thursday = datetime.date(2026, 11, 24), datetime.date(2026, 11, 26)
        self.assertEqual(done({1: {"cardio"}}), {"Tempo": tuesday})
        self.assertEqual(done({0: {"cardio"}, 1: {"cardio"}}), {"EF": tuesday})
        self.assertEqual(done({0: {"cardio"}, 3: {"cardio"}}), {})  # the soccer day claims its own run
        self.assertEqual(done({0: {"cardio"}, 4: {"cardio"}}), {"EF": datetime.date(2026, 11, 27)})
        self.assertEqual(done({0: {"muscu"}}), {"Full body": MONDAY})
        self.assertEqual(done({1: {"cardio", "muscu"}}), {"Tempo": tuesday, "Full body": tuesday})
        self.assertEqual(done({3: {"muscu"}, 4: {"muscu"}}), {"Full body": thursday})

    def test_record_plan_writes_done_elsewhere_only_when_there_is_some(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            plan_file = Path(folder) / "plan.json"
            ww.record_plan(MONDAY, {0: "Tempo"}, plan_file=plan_file)
            self.assertNotIn("faites", json.loads(plan_file.read_text(encoding="utf-8")))
            ww.record_plan(
                MONDAY, {0: "Tempo"}, plan_file=plan_file, done_elsewhere={"Tempo": datetime.date(2026, 11, 24)}
            )
            self.assertEqual(json.loads(plan_file.read_text(encoding="utf-8"))["faites"], {"Tempo": "2026-11-24"})

    def test_strava_coverage_bounds_and_category_matching(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            strava_file = Path(folder) / "seances-strava.json"
            self.assertIsNone(ww._load_strava_coverage(strava_file))
            strava_file.write_text("{broken", encoding="utf-8")
            self.assertIsNone(ww._load_strava_coverage(strava_file))
            strava_file.write_text(
                json.dumps(
                    {
                        "depuis": "2026-11-10",
                        "releve_le": "2026-11-25",
                        "seances": [
                            {"date": "2026-11-23", "type": "Course"},
                            {"date": "2026-11-24", "type": "Musculation"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            coverage = ww._load_strava_coverage(strava_file)
            assert coverage is not None
            today = datetime.date(2026, 11, 26)
            self.assertFalse(coverage.covers(datetime.date(2026, 11, 9), today))
            self.assertTrue(coverage.covers(datetime.date(2026, 11, 24), today))
            self.assertFalse(coverage.covers(datetime.date(2026, 11, 25), today))
            self.assertTrue(coverage.found(datetime.date(2026, 11, 23), "cardio"))
            self.assertFalse(coverage.found(datetime.date(2026, 11, 23), "muscu"))
            self.assertTrue(coverage.found(datetime.date(2026, 11, 24), "muscu"))
            self.assertTrue(coverage.found(datetime.date(2026, 11, 24), None))
            self.assertFalse(coverage.found(datetime.date(2026, 11, 22), None))
            categories = ww.session_categories()
            self.assertEqual(categories["full body"], "muscu")
            self.assertEqual(categories["seance ef"], "cardio")
            self.assertEqual(categories["fractionne"], "cardio")

    def test_move_remove_sync_and_incident_in_temp_root(self) -> None:
        events: dict[str, dict] = {}
        counter = 0

        def fake_call(path: str = "", method: str = "GET", body: dict | None = None, **_params: object) -> dict:
            nonlocal counter
            if not path:
                if method == "POST":
                    counter += 1
                    eid = f"ev{counter}"
                    events[eid] = {"id": eid, **(body or {})}
                    return {"id": eid}
                return {"items": list(events.values())}
            eid = path[1:]
            if method == "PATCH":
                events[eid].update(body or {})
                return {}
            if method == "DELETE":
                events.pop(eid, None)
                return {}
            return events[eid]

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state_file = root / "state.json"
            plan_file = root / "plan.json"
            ww.record_plan(MONDAY, {0: "Tempo", 5: "EF"}, plan_file=plan_file)
            self.assertEqual(
                ww.sync(MONDAY, fake_call, state_file=state_file, plan_file=plan_file, root=root),
                2,
            )
            moved = ww.move_session(
                "EF", "2026-11-27", MONDAY, fake_call, state_file=state_file, plan_file=plan_file, root=root
            )
            self.assertEqual(moved["jour"], 4)

            def failing_call(*_args: object, **_kwargs: object) -> dict:
                raise urllib.error.URLError("offline")

            ww.remove_session("EF", MONDAY, failing_call, state_file=state_file, plan_file=plan_file, root=root)
            incidents_file = root / "data" / "logs" / "incidents.json"
            incidents = json.loads(incidents_file.read_text(encoding="utf-8"))
            self.assertEqual(len(incidents), 1)
            self.assertEqual(incidents[0]["rubrique"], "agenda")


if __name__ == "__main__":
    unittest.main()
