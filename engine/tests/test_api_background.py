#!/usr/bin/env python3
"""Characterization of api/background.py and api/state.py (offline, no sockets).

Freezes the debounce/sync/rerun workers and the
static tables of api/state.py, so a readability refactoring cannot change any of them.

python3 -I tests/test_api_background.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
import urllib.error
from collections.abc import Callable
from pathlib import Path
from typing import Never
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402

from api import background, state  # noqa: E402


class TestBackground(unittest.TestCase):
    """Background jobs: debounced rebuild, Google Tasks sync, rerun after a context change, batteries loop."""

    def setUp(self) -> None:
        state.REBUILD_STATE.update(t=None, origins=[])

    def test_schedule_rebuild_debounces_and_merges_origins(self) -> None:
        timers = []

        class FakeTimer:
            """`threading.Timer` stand-in that records its delay, target and whether it was started or cancelled."""

            def __init__(self, delay: float, target: Callable[[], None]) -> None:
                self.delay, self.target, self.daemon, self.started, self.cancelled = delay, target, False, False, False
                timers.append(self)

            def start(self) -> None:
                self.started = True

            def cancel(self) -> None:
                self.cancelled = True

        with mock.patch.object(background.threading, "Timer", FakeTimer):
            background.schedule_rebuild()
            background.schedule_rebuild("Coche")
            background.schedule_rebuild("Coche")
        self.assertEqual(state.REBUILD_STATE["origins"], ["Changement depuis la page", "Coche"])
        self.assertEqual([t.delay for t in timers], [3.0, 3.0, 3.0])
        self.assertEqual([t.cancelled for t in timers], [True, True, False])
        self.assertTrue(all(t.daemon and t.started for t in timers))
        self.assertIs(timers[-1].target, background._run_rebuild)

    def test_run_rebuild_joins_origins_once(self) -> None:
        state.REBUILD_STATE["origins"] = ["A", "B"]
        with mock.patch.object(background.journal, "rebuild_page") as rebuild:
            background._run_rebuild()
            background._run_rebuild()
        rebuild.assert_called_once_with("A · B")
        self.assertEqual(state.REBUILD_STATE["origins"], [])

    def test_sync_tasks(self) -> None:
        with (
            mock.patch.object(background.google_tasks, "sync_pass", return_value={"dashboard": True, "etat": "ok"}),
            mock.patch.object(background, "schedule_rebuild") as schedule,
        ):
            self.assertEqual(background.sync_tasks(), "ok")
        schedule.assert_called_once_with("Google Tasks")
        with (
            mock.patch.object(background.google_tasks, "sync_pass", return_value={"dashboard": False, "etat": "idle"}),
            mock.patch.object(background, "schedule_rebuild") as schedule,
        ):
            self.assertEqual(background.sync_tasks(), "idle")
        schedule.assert_not_called()

    def test_sync_tasks_failures_return_the_failure_state(self) -> None:
        """Any failure of the Google Tasks sync makes `sync_tasks` return "echec"."""
        errors = [OSError("o"), RuntimeError("r"), urllib.error.URLError("u"), KeyError("k"), ZeroDivisionError()]
        for error in errors:
            with mock.patch.object(background.google_tasks, "sync_pass", side_effect=error):
                self.assertEqual(background.sync_tasks(), "echec", repr(error))

    def test_rerun_after_context_runs_scripts_then_site_build_and_survives_failures(self) -> None:
        calls = []

        class FakeRun:
            """`RefreshRun` stand-in that records the scripts run and fails on the first collector."""

            def __init__(self, origin: str, steps: list[str]) -> None:
                calls.append(("init", origin, list(steps)))

            def run_script(self, script: str, timeout: float, **extra: object) -> None:
                calls.append(("run", script, timeout, extra))
                if script == "collectors/a.py":
                    raise RuntimeError("collector failed")

            def close(self) -> None:
                calls.append(("close",))

        class InlineThread:
            """`threading.Thread` stand-in that runs its target inline when started."""

            def __init__(self, target: Callable[[], None], daemon: bool) -> None:
                self.target, self.daemon = target, daemon

            def start(self) -> None:
                self.target()

        lock = api_fakes.SANDBOX / "lock"
        with (
            mock.patch.object(background.journal, "RefreshRun", FakeRun),
            mock.patch.object(background.threading, "Thread", InlineThread),
            mock.patch.object(background, "log_path", return_value=lock),
        ):
            background.rerun_after_context(["collectors/a.py", "collectors/b.py"], "Réglage")
        self.assertEqual(
            calls,
            [
                ("init", "Réglage", ["collectors/a.py", "collectors/b.py", "build_site.py"]),
                ("run", "collectors/a.py", 180, {}),
                ("run", "collectors/b.py", 180, {}),
                ("run", "build_site.py", 180, {}),
                ("close",),
            ],
        )
        self.assertFalse(state.CONTEXT_STATE["en_cours"])

    def test_batteries_loop_survives_a_failing_poll(self) -> None:
        class StopLoop(BaseException):
            """Raised by the fake sleep to leave the endless batteries loop."""

            pass

        polls = []

        def fake_state() -> Never:
            polls.append(1)
            raise OSError("adb gone")

        sleeps = []

        def fake_sleep(seconds: float) -> None:
            sleeps.append(seconds)
            if len(sleeps) == 2:
                raise StopLoop

        from api import home

        with (
            mock.patch.object(home, "batteries_state", fake_state),
            mock.patch.object(background.time, "sleep", fake_sleep),
            self.assertRaises(StopLoop),
        ):
            background.batteries_loop()
        self.assertEqual((len(polls), sleeps), (2, [300, 300]))


class TestState(unittest.TestCase):
    """Shared state of the API: frozen context schemas, route whitelists, sandboxed paths."""

    def test_context_schemas_are_frozen(self) -> None:
        dump = json.dumps(state.CONTEXT_SCHEMAS, sort_keys=True, ensure_ascii=False)
        self.assertEqual(hashlib.sha256(dump.encode()).hexdigest(), CONTEXT_SCHEMAS_SHA256)

    def test_whitelists(self) -> None:
        """The POST whitelists hold no duplicate and the expected paths, scopes and symptoms."""
        self.assertEqual(len(state.ALLOWED_POST_PATHS), len(set(state.ALLOWED_POST_PATHS)))
        self.assertEqual(len(state.ALLOWED_POST_PATHS), 29)
        self.assertIn("/section-chat", state.ALLOWED_POST_PATHS)
        self.assertIn("/expense-refund", state.ALLOWED_POST_PATHS)
        self.assertEqual(
            sorted(state.REFRESH_SCOPES), sorted(["sante", "forme", "missions", "courses", "deplacements", "freelance"])
        )
        self.assertEqual(state.SYMPTOMS, ("fatigue", "brouillard", "tete", "dos", "digestion", "sommeil"))

    def test_paths_live_under_the_sandbox(self) -> None:
        self.assertTrue(str(state.SHARED_TICKS_FILE).startswith(str(api_fakes.SANDBOX)))
        self.assertEqual(state.SHARED_TICKS_FILE.name, "coches-partagees.json")
        self.assertEqual(state.PACING_JOURNAL_FILE.name, "pacing-journal.json")
        self.assertEqual(state.PAGE.name, "brief.html")
        self.assertEqual(state.GAME_MODE_RESPONSE, Path("/run/home-server/game-mode.json"))


CONTEXT_SCHEMAS_SHA256 = "d031de17341a89304be66ae5d48ef651001a619539683b199577002397e25530"

if __name__ == "__main__":
    unittest.main()
