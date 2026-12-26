#!/usr/bin/env python3
"""Sessions planned on top of the programme: the state, its Google event, and what the build makes of it.

`core/workout_planning.py` is reached through its facade, `collectors/weekly_workouts.py`, as the API does.

python3 -I tests/test_workout_planning.py
"""

from __future__ import annotations

import datetime
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_weekly_workouts import FakeCalendar  # noqa: E402

from build.health import planned_sessions as P  # noqa: E402
from build.health.training_models import RecordedStrengthSession  # noqa: E402
from collectors import weekly_workouts as S  # noqa: E402
from core.weekly_workouts import added_categories, week_key  # noqa: E402

MONDAY = datetime.date(2026, 11, 23)
WEDNESDAY = datetime.date(2026, 11, 25)
WEEK = week_key(MONDAY)
PLAN = {0: "Séance Tempo", 2: "Full body", 5: "Séance EF"}
CHOICES = {"Séance Tempo": "cardio", "Full body": "muscu", "Séance EF": "cardio", "Push": "muscu", "Football": "cardio"}


class PlanSessionTest(unittest.TestCase):
    """Planning, undoing and syncing an added session on a fake Google Calendar."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="dashboard-planning-")
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        saved = (S.STATE_FILE, S.PLAN_FILE, S.ROOT)
        S.STATE_FILE, S.PLAN_FILE, S.ROOT = folder / "e.json", folder / "p.json", folder
        self.addCleanup(lambda: [setattr(S, k, v) for k, v in zip(("STATE_FILE", "PLAN_FILE", "ROOT"), saved)])
        self.record()
        self.calendar = FakeCalendar()

    def record(self, plan: dict[int, str] | None = None, recorded: set[tuple[str, str]] | None = None) -> None:
        S.record_plan(MONDAY, plan or PLAN, recorded=recorded, choices=CHOICES)

    def plan(self, name: str, day: int) -> str:
        target = MONDAY + datetime.timedelta(days=day)
        return S.plan_session(name, target.isoformat(), WEDNESDAY, self.calendar)

    def days(self) -> dict[int, str]:
        return S.apply_moves(dict(PLAN), MONDAY)

    def test_a_programme_session_out_of_the_week_is_added_with_its_event(self) -> None:
        self.assertEqual(self.plan("Push", 4), "Push")
        self.assertEqual(self.days(), {**PLAN, 4: "Push"})
        self.assertEqual(self.calendar.by_title("Push")["start"], {"date": "2026-11-27"})
        self.assertEqual(added_categories(S.read_state()), {"push": "muscu"})

    def test_a_session_already_in_the_week_is_repeated_under_a_number(self) -> None:
        self.assertEqual(self.plan("Full body", 4), "Full body 2")
        self.assertEqual(self.plan("Full body", 6), "Full body 3")
        self.assertEqual(self.days(), {**PLAN, 4: "Full body 2", 6: "Full body 3"})

    def test_a_missed_session_is_moved_not_doubled(self) -> None:
        self.assertEqual(self.plan("Séance Tempo", 4), "Séance Tempo")
        self.assertEqual(self.days(), {2: "Full body", 4: "Séance Tempo", 5: "Séance EF"})

    def test_a_done_session_is_repeated(self) -> None:
        self.record(recorded={("2026-11-23", "cardio")})
        self.assertEqual(self.plan("Séance Tempo", 4), "Séance Tempo 2")

    def test_refusals(self) -> None:
        for name, day, message in (("Push", 5, "déjà"), ("Push", 1, "à venir"), ("Push", 7, "à venir")):
            with self.assertRaisesRegex(ValueError, message):
                self.plan(name, day)
        with self.assertRaisesRegex(ValueError, "inconnue"):
            self.plan("Natation", 4)
        self.assertEqual(self.calendar.events, {})

    def test_the_sync_keeps_a_session_the_build_has_not_seen_yet(self) -> None:
        self.plan("Push", 4)
        S.sync(WEDNESDAY, self.calendar)
        self.assertEqual(self.calendar.by_title("Push")["start"], {"date": "2026-11-27"})
        self.assertEqual(self.days()[4], "Push")

    def test_a_session_planned_with_google_down_gets_its_event_later(self) -> None:
        self.calendar.failure = OSError("panne")
        self.plan("Push", 4)
        self.calendar.failure = None
        S.sync(WEDNESDAY, self.calendar)
        self.assertEqual(self.calendar.by_title("Push")["start"], {"date": "2026-11-27"})

    def test_removing_is_undone_by_moving_back_even_after_a_rebuild(self) -> None:
        for name, day in (("Push", 4), ("Full body", 2)):
            with self.subTest(name=name):
                if name == "Push":
                    self.plan(name, day)
                S.remove_session(name, WEDNESDAY, self.calendar)
                self.assertNotIn(name, self.days().values())
                self.record(self.days())
                S.sync(WEDNESDAY, self.calendar)
                S.move_session(name, (MONDAY + datetime.timedelta(days=day)).isoformat(), WEDNESDAY, self.calendar)
                self.assertEqual(self.days()[day], name)
                self.assertTrue(self.calendar.by_title(name))
        self.assertEqual(added_categories(S.read_state()), {"push": "muscu"})

    def test_done_on_another_day_it_stays_an_added_session(self) -> None:
        self.plan("Football", 4)
        S.record_plan(MONDAY, self.days(), done_elsewhere={"Football": WEDNESDAY}, choices=CHOICES)
        S.remove_session("Full body", WEDNESDAY, self.calendar)
        S.sync(WEDNESDAY, self.calendar)
        self.assertEqual(self.calendar.by_title("Football")["start"], {"date": "2026-11-25"})
        self.assertIn("football", added_categories(S.read_state()))


class PlannableSessionsTest(unittest.TestCase):
    """What the page offers, and how an added session enters the programme."""

    PROGRAM = [{"nom": "Full body", "cat": "muscu", "exercices": [{"nom": "Squats"}]}]

    def test_programme_first_then_past_activities_once_latest_first(self) -> None:
        activities: list[dict[str, Any]] = [
            {"date": "2026-10-01", "type": "Vélo", "nom": "Tour"},
            {"date": "2026-11-01", "type": "Football", "nom": "Five"},
            {"date": "2026-11-02", "type": "Musculation", "nom": "Back Workout"},
            {"date": "2026-11-03", "type": "Musculation", "nom": "Full Body Workout"},
            {"date": "2026-11-04", "type": "Vélo", "nom": "Tour"},
            {"date": "2026-11-05", "type": "Yoga", "nom": "Yoga"},
            {"date": "2026-11-05", "type": "AlpineSki", "nom": "Ski"},
        ]
        names = [choice.name for choice in P.plannable_sessions(self.PROGRAM, activities, [])]
        self.assertEqual(names, ["Full body", "Vélo", "Dos", "Football"])

    def test_the_strength_history_is_offered_in_the_shape_the_build_gives_it(self) -> None:
        recorded = RecordedStrengthSession(
            session_id=1,
            date="2026-12-17",
            start="10:00",
            name="Dos",
            minutes=40,
            kcal=None,
            average_hr=None,
            exercises=[],
            from_garmin=True,
        ).to_dict()
        choices = P.plannable_sessions(self.PROGRAM, [], [recorded])
        self.assertEqual([(choice.name, choice.category) for choice in choices[1:]], [("Dos", "muscu")])

    def test_a_repeat_copies_its_exercises_and_an_activity_has_none(self) -> None:
        week: dict[str, Any] = {
            "Full body 2": {"ajoutee": True, "cat": "muscu", "base": "Full body", "jour": 4},
            "Football": {"ajoutee": True, "cat": "cardio", "jour": 5},
            "Full body": {"jour": 3},
        }
        repeat, activity = P.added_definitions(self.PROGRAM, week)
        self.assertEqual((repeat["nom"], repeat["exercices"]), ("Full body 2", [{"nom": "Squats"}]))
        self.assertEqual((activity["nom"], activity["cat"], activity["exercices"]), ("Football", "cardio", []))

    def test_a_planned_football_is_not_read_back_as_his_own_soccer(self) -> None:
        days = [
            {"date": "2026-11-27", "evenements": [{"titre": "Football"}, {"titre": "Five"}]},
            {"date": "2026-12-04", "evenements": [{"titre": "Football"}]},
        ]
        state: dict[str, Any] = {WEEK: {"Football": {"ajoutee": True, "cat": "cardio", "jour": 4}}}
        kept = P.without_added(days, state, MONDAY)
        self.assertEqual([len(day["evenements"]) for day in kept], [1, 1])
        self.assertEqual(kept[0]["evenements"], [{"titre": "Five"}])


if __name__ == "__main__":
    unittest.main()
