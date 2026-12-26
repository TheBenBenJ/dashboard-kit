#!/usr/bin/env python3
"""A program session leaves the Dashboard when it was removed, or is past without a Strava or watch activity.

python3 -I tests/test_unrecorded_workouts.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from build.health import health_window, shared, workouts  # noqa: E402

CALENDAR = "camille@example.org"
PROGRAM = {
    "source": "Agenda",
    "plan_depuis": "2026-01-01",
    "seances": [
        {"nom": "Fractionné", "cat": "cardio", "texte": "6 × 800 m", "exercices": []},
        {"nom": "Full body", "cat": "muscu", "exercices": [{"nom": "Squats"}]},
        {"nom": "Footing", "cat": "cardio", "texte": "50 min", "exercices": []},
    ],
}
WEEK_PLAN = {0: "Fractionné", 2: "Full body", 3: "Footing"}  # Monday 14 to Thursday 17 December 2026


def calendar_day(date: str, title: str) -> dict[str, Any]:
    """One day of the calendar grid holding one event."""
    return {"date": date, "evenements": [{"calendrier": CALENDAR, "titre": title}]}


class UnrecordedWorkoutsTest(unittest.TestCase):
    """A week seen on its Thursday."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def week(
        self,
        *,
        grid: list[dict[str, Any]],
        removed: tuple[str, ...] = (),
        recorded: set[tuple[str, str]] = frozenset(),
        sessions: tuple[dict[str, Any], ...] = (),
    ) -> dict[str, Any]:
        """The program block built from a calendar grid, the removed sessions and what the watch recorded."""
        program, calendar = self.folder / "program.json", self.folder / "grid.json"
        program.write_text(json.dumps(PROGRAM), encoding="utf-8")
        calendar.write_text(json.dumps({"jours": grid}), encoding="utf-8")
        plan = {day: name for day, name in WEEK_PLAN.items() if name not in removed}
        cards = [{"nom": session["nom"], "cat": session["cat"]} for session in PROGRAM["seances"]]
        state = {"2026-W51": {name: {"retiree": True} for name in removed}}
        with (
            mock.patch.dict(workouts.DAY_DATA, {"date": "2026-12-17"}),
            mock.patch.object(workouts, "_sport_calendars", return_value=[CALENDAR]),
            mock.patch("core.training_program.config_path", return_value=program),
            mock.patch.object(workouts, "store_path", return_value=calendar),
            mock.patch.object(workouts, "with_run_plan", side_effect=lambda prog, _today: prog),
            mock.patch.object(workouts, "weekly_run_plan", return_value=plan),
            mock.patch.object(workouts, "fixed_plan", return_value=WEEK_PLAN),
            mock.patch.object(workouts, "watch_recorded_days", return_value=set(recorded)),
            mock.patch.object(workouts, "session_sheets", return_value=(cards, [])),
            mock.patch.object(workouts.weekly_workouts, "apply_moves", side_effect=lambda week, _monday: week),
            mock.patch.object(workouts.weekly_workouts, "read_state", return_value=state),
            mock.patch.object(workouts.weekly_workouts, "record_plan"),
            mock.patch.object(workouts.health_recovery, "RECOVERY_DAY", None),
        ):
            block, _ = workouts.sport_program(list(sessions), health_window._workout_category)
        assert block is not None
        return block

    def planned(self, block: dict[str, Any]) -> list[str | None]:
        """Session of each weekday."""
        return [day["seance"] for day in block["semaine"]]

    def test_past_sessions_without_activity_leave_the_week_and_their_cards(self) -> None:
        grid = [calendar_day("2026-12-14", "Fractionné"), calendar_day("2026-12-16", "Full body")]
        block = self.week(grid=grid)
        self.assertEqual(self.planned(block), [None, None, None, "Footing", None, None, None])
        self.assertEqual([card["nom"] for card in block["seances"]], ["Footing"])

    def test_a_frozen_calendar_copy_does_not_bring_a_removed_session_back(self) -> None:
        grid = [calendar_day("2026-12-17", "Footing"), calendar_day("2026-12-19", "Footing")]
        self.assertEqual(self.planned(self.week(grid=grid, removed=("Footing",))), [None] * 7)

    def test_a_session_replaced_by_soccer_does_not_come_back(self) -> None:
        grid = [calendar_day("2026-12-18", "Soccer"), calendar_day("2026-12-17", "Footing")]
        block = self.week(grid=grid)
        self.assertEqual(self.planned(block), [None, None, None, None, "Soccer", None, None])

    def test_a_session_on_the_watch_or_strava_stays_and_is_done(self) -> None:
        strava = {"date": "2026-12-14", "type": "Course", "nom": "Matin", "distance_km": 5, "duree_min": 30}
        block = self.week(grid=[], recorded={("2026-12-16", "muscu")}, sessions=(strava,))
        self.assertEqual(self.planned(block)[:3], ["Fractionné", None, "Full body"])
        self.assertEqual([block["semaine"][day]["fait"] for day in (0, 2)], [True, True])

    def test_program_copies_are_not_workouts_noted_in_the_calendar(self) -> None:
        """« Tes séances » keeps what was noted before the program and the owner's soccer, never the copies."""
        noted = [
            {"date": "2025-07-01", "titre": "Full body", "cat": "muscu"},
            {"date": "2026-12-14", "titre": "Fractionné", "cat": "cardio"},
            {"date": "2026-12-15", "titre": "Soccer", "cat": "cardio"},
            {"date": "2026-12-16", "titre": "Full body", "cat": "muscu"},
        ]
        store = self.folder / "noted.json"
        store.write_text(json.dumps({"seances": noted}), encoding="utf-8")
        with (
            mock.patch.dict(shared.DAY_DATA, {"date": "2026-12-17"}),
            mock.patch.object(shared, "store_path", return_value=store),
            mock.patch.object(shared, "_recorded_categories", return_value=set()),
            mock.patch("build.health.strength.strength_sessions", return_value=[]),
        ):
            self.assertEqual(list(shared.calendar_only_sessions([])), ["2025-07-01", "2026-12-15"])


if __name__ == "__main__":
    unittest.main()
