#!/usr/bin/env python3
"""Characterization test of the refresh pass (refresh.py): which steps run, in which order, with which options.

The collectors are replaced by a recorder (nothing is launched), the stores and logs by temporary folders, the clock by
a fixed time, the platform by darwin. Four situations are replayed (nothing known yet, the same with `--tout`, every
store fresh, Strava newer than the map tiles) and what the pass launches, writes in actualiser.log and logs as activity
events is frozen by hashes taken before the script's readability refactoring: the order of the steps and their
conditions decide what the page shows and how much the pass costs.

python3 -I tests/test_refresh_script.py
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from typing import Self
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

import refresh  # noqa: E402

FIXED_NOW = 1_800_000_000.0


class FixedDateTime(datetime.datetime):
    """`datetime` whose `now()` returns the frozen test moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> Self:
        return cls(2026, 11, 24, 10, 0, 0)


FAKE_DATETIME = types.SimpleNamespace(datetime=FixedDateTime, date=datetime.date, timedelta=datetime.timedelta)


class FakeRun:
    """Fake refresh run recording the scripts it was asked to start."""

    instances: list[FakeRun] = []

    def __init__(self, origin: str, plan: list[str] | tuple[str, ...]) -> None:
        self.origin, self.plan, self.calls, self.closed = origin, tuple(plan), [], False
        FakeRun.instances.append(self)

    def run_script(
        self, script: str, timeout: float, *options: str, python: str | None = None
    ) -> tuple[bool, str, float, str]:
        """Record the script, its time limit and options; the lineups collector fails."""
        self.calls.append(
            [script, timeout, list(options), "default" if python == sys.executable else Path(python).name]
        )
        failed = script == "collectors/lineups.py"
        return (not failed), f"{Path(script).stem} done", 1.5, ("boom\nlast line" if failed else "")

    def close(self) -> None:
        self.closed = True


class RefreshCase(unittest.TestCase):
    """Sandbox of refresh.py: stores, logs, frozen clock and a fake `RefreshRun`."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "stores").mkdir()
        (self.folder / "logs").mkdir()
        for script in refresh.PLAN:
            path = self.folder / script
            path.parent.mkdir(exist_ok=True)
            path.write_text("", encoding="utf-8")
        self.events: list[tuple] = []
        old_tz = os.environ.get("TZ")
        os.environ["TZ"] = "Europe/Paris"
        time.tzset()
        self.addCleanup(self.restore_tz, old_tz)
        FakeRun.instances.clear()
        # The pass is pinned with travel on; its disabled state has its own test.
        enabled = mock.patch.object(refresh.trips_store, "TRIPS_ENABLED", True)
        enabled.start()
        self.addCleanup(enabled.stop)

    @staticmethod
    def restore_tz(old_tz: str | None) -> None:
        """Put the TZ variable back as it was before the test."""
        if old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old_tz
        time.tzset()

    def touch(self, name: str, age_minutes: float, content: str = "{}") -> Path:
        """Write a store file aged `age_minutes` minutes; return its path."""
        path = self.folder / "stores" / name
        path.write_text(content, encoding="utf-8")
        stamp = FIXED_NOW - age_minutes * 60
        os.utime(path, (stamp, stamp))
        return path

    def replay(self, argv: list[str], venv: bool = True) -> str:
        """Run refresh.py with `argv` in the sandbox and return the steps, journal and events as sorted JSON."""
        if venv:
            (self.folder / ".venv-garmin" / "bin").mkdir(parents=True, exist_ok=True)
            (self.folder / ".venv-garmin" / "bin" / "python").write_text("", encoding="utf-8")
        journal_file = self.folder / "logs" / "actualiser.log"
        with (
            mock.patch.object(refresh, "ROOT", self.folder),
            mock.patch.object(refresh, "JOURNAL", journal_file),
            mock.patch.object(refresh, "migrate_legacy_layout", lambda: None),
            mock.patch.object(refresh, "store_path", lambda name, ensure=False: self.folder / "stores" / name),
            mock.patch.object(refresh, "log_path", lambda name, ensure=False: self.folder / "logs" / name),
            mock.patch.object(refresh.journal, "RefreshRun", FakeRun),
            mock.patch.object(
                refresh.activity, "log_event", lambda *a, **k: self.events.append((a[1:], sorted(k.items())))
            ),
            mock.patch.object(refresh, "datetime", FAKE_DATETIME),
            mock.patch.object(refresh.time, "time", lambda: FIXED_NOW),
            mock.patch.object(sys, "argv", ["refresh.py", *argv]),
            mock.patch.object(sys, "platform", "darwin"),
        ):
            refresh.main()
        run = FakeRun.instances[-1]
        written = journal_file.read_text(encoding="utf-8")
        payload = {
            "origin": run.origin,
            "calls": run.calls,
            "closed": run.closed,
            "journal": written,
            "events": self.events,
        }
        return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)

    def digest(self, text: str) -> str:
        """Short SHA-256 of a text."""
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

    def scripts(self, payload: str) -> list[str]:
        """The scripts run, in order, from a replay payload."""
        return [call[0] for call in json.loads(payload)["calls"]]


class PassTests(RefreshCase):
    """Which steps a pass runs, in which order, with which options and time limits."""

    def test_calendar_colors_runs_on_server_only(self) -> None:
        with mock.patch.object(sys, "platform", "linux"):
            step = next(s for s in refresh._feed_steps(False) if s.script == "collectors/calendar_colors.py")
            self.assertTrue(step.due())
        with mock.patch.object(sys, "platform", "darwin"):
            self.assertFalse(step.due())

    def test_nothing_known_runs_every_step_in_plan_order_but_the_map(self) -> None:
        payload = self.replay([])
        mac_skipped = {"collectors/maps.py", "collectors/calendar_colors.py"}
        self.assertEqual(self.scripts(payload), [s for s in refresh.PLAN if s not in mac_skipped])
        self.assertEqual(self.digest(payload), "c5fc6b2c0cf00af7")

    def test_a_collector_that_is_not_installed_is_not_run(self) -> None:
        """The public version of the program leaves some collectors out (tools/export_engine.py)."""
        (self.folder / "collectors" / "betting.py").unlink()
        with mock.patch.object(refresh, "added_script", return_value=None):
            scripts = self.scripts(self.replay(["--tout"]))
        self.assertNotIn("collectors/betting.py", scripts)
        self.assertIn("collectors/freelance.py", scripts)
        self.assertNotIn("collectors/betting.py", FakeRun.instances[-1].plan)

    @needs("addons/betting")
    def test_a_collector_an_added_module_brings_is_run(self) -> None:
        """The same program with the module beside it (`addons/betting/steps.py`)."""
        (self.folder / "collectors" / "betting.py").unlink()
        self.assertIn("collectors/betting.py", self.scripts(self.replay(["--tout"])))

    def test_disabled_travel_is_not_collected_even_when_forced(self) -> None:
        with mock.patch.object(refresh.trips_store, "TRIPS_ENABLED", False):
            self.assertNotIn("collectors/trips.py", self.scripts(self.replay(["--tout"])))

    def test_force_adds_the_force_options(self) -> None:
        payload = self.replay(["--tout"])
        calls = {c[0]: c for c in json.loads(payload)["calls"]}
        self.assertEqual(calls["collectors/betting.py"][2], ["--force"])
        self.assertEqual(calls["write_brief.py"][2], ["--forcer"])
        self.assertEqual(calls["build_site.py"][2], ["--forcer"])
        self.assertEqual(calls["collectors/garmin.py"][3], "python")
        self.assertEqual(json.loads(payload)["origin"], "demande")
        self.assertEqual(self.digest(payload), "9d11d56af04babca")

    def test_fresh_stores_skip_the_due_steps(self) -> None:
        for name, age in (
            ("garmin.json", 5),
            ("mails-direct.json", 1),
            ("seances-strava.json", 5),
            ("cartes.json", 1),
            ("missions.json", 10),
            ("courses-suivi.json", 5),
            ("deplacements-releve.json", 5),
            ("agenda.json", 3),
            ("seances-agenda.json", 10),
            ("exercices.json", 60),
            ("notes-etat.json", 60),
            ("freelance.json", 10),
        ):
            self.touch(name, age)
        self.touch("savoir.json", 60, json.dumps({"date": time.strftime("%Y-%m-%d")}))
        payload = self.replay([])
        self.assertEqual(
            self.scripts(payload),
            [
                "collectors/web.py",
                "collectors/health.py",
                "collectors/batteries.py",
                "collectors/weekly_workouts.py",
                "collectors/football.py",
                "collectors/lineups.py",
                "collectors/betting.py",
                "write_brief.py",
                "build_site.py",
                "collectors/daily_recap.py",
            ],
        )
        self.assertEqual(self.digest(payload), "73e2797331b85116")

    def test_the_map_is_redone_when_strava_is_newer_and_a_failure_is_logged(self) -> None:
        for name, age in (("seances-strava.json", 5), ("cartes.json", 30), ("freelance.json", 10)):
            self.touch(name, age)
        self.touch("freelance-sheet.json", 1)
        payload = self.replay([], venv=False)
        scripts = self.scripts(payload)
        self.assertIn("collectors/maps.py", scripts)
        self.assertIn("collectors/freelance.py", scripts)
        self.assertNotIn("collectors/garmin.py", scripts)
        self.assertTrue(any(event[0][0] == "échec" for event in self.events))
        self.assertEqual(self.digest(payload), "f638760fa6b31b8f")

    def test_freelance_is_read_again_at_the_first_pass_of_a_new_day(self) -> None:
        """A reading of the previous evening, under an hour old after midnight, is redone: the page only takes
        today's."""
        midnight = time.mktime(datetime.date.fromtimestamp(FIXED_NOW).timetuple())
        path = self.folder / "stores" / "freelance.json"
        path.write_text("{}", encoding="utf-8")
        with (
            mock.patch.object(refresh, "store_path", lambda name, ensure=False: self.folder / "stores" / name),
            mock.patch.object(refresh.time, "time", lambda: midnight + 5 * 60),
        ):
            for read_at, due in ((midnight - 30 * 60, True), (midnight + 60, False)):
                with self.subTest(minutes_from_midnight=(read_at - midnight) / 60):
                    os.utime(path, (read_at, read_at))
                    self.assertEqual(refresh.freelance_due(False), due)

    def test_each_store_has_its_own_age_limit(self) -> None:
        """A store a minute under its limit keeps its step away; a minute over brings it back."""
        limits_minutes = {
            "garmin.json": ("collectors/garmin.py", 20),
            "mails-direct.json": ("collectors/gmail.py", 10),
            "seances-strava.json": ("collectors/strava.py", 20),
            "missions.json": ("collectors/missions.py", 120),
            "courses-suivi.json": ("collectors/groceries.py", 30),
            "deplacements-releve.json": ("collectors/trips.py", 30),
            "agenda.json": ("collectors/agenda.py", 15),
            "seances-agenda.json": ("collectors/calendar_workouts.py", 60),
            "exercices.json": ("collectors/exercises.py", 24 * 60),
        }
        for store, (script, limit) in limits_minutes.items():
            for age, runs in ((limit - 1, False), (limit + 1, True)):
                with self.subTest(store=store, age=age):
                    self.setUp()
                    self.touch(store, age)
                    self.assertEqual(script in self.scripts(self.replay([])), runs)

    def test_each_step_keeps_its_time_limit(self) -> None:
        calls = {c[0]: c[1] for c in json.loads(self.replay(["--tout"]))["calls"]}
        self.assertEqual(
            calls,
            {
                "collectors/web.py": 120,
                "collectors/garmin.py": 120,
                "collectors/health.py": 60,
                "collectors/batteries.py": 120,
                "collectors/gmail.py": 90,
                "collectors/strava.py": 90,
                "collectors/missions.py": 60,
                "collectors/groceries.py": 90,
                "collectors/trips.py": 300,
                "collectors/agenda.py": 180,
                "collectors/calendar_workouts.py": 60,
                "collectors/weekly_workouts.py": 60,
                "collectors/football.py": 90,
                "collectors/knowledge.py": 120,
                "collectors/exercises.py": 120,
                "collectors/keep.py": 200,
                "collectors/lineups.py": 60,
                "collectors/betting.py": 240,
                "collectors/freelance.py": 60,
                "write_brief.py": 330,
                "build_site.py": 120,
                "collectors/daily_recap.py": 30,
            },
        )


if __name__ == "__main__":
    unittest.main()
