#!/usr/bin/env python3
"""Offline tests of build/calendar/workout_filter.py and of the week strip's past workouts.

A programme session on the agenda counts only when the watch recorded it, and a removed one is never shown.

python3 -I tests/test_calendar_workout_filter.py
"""

from __future__ import annotations

import datetime
import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from build import calendar as calendar_build  # noqa: E402
from build.calendar.models import WeekMarker  # noqa: E402
from build.calendar.week import _add_week_workout_markers  # noqa: E402
from build.calendar.workout_filter import (  # noqa: E402
    WorkoutEvidence,
    hide_unconfirmed_workouts,
    removed_sessions,
)

TODAY = datetime.date(2026, 12, 17)  # Thursday of week 2026-W51
LAST_WEEK_TUESDAY = "2026-12-08"
LAST_WEEK_THURSDAY = "2026-12-10"
CATEGORIES = {"push": "muscu", "seance ef": "cardio"}


def _event(title: str) -> dict[str, Any]:
    """A grid event as `_add_mac_calendar_events` files it."""
    return {"cat": "agenda", "titre": title}


def _evidence(recorded: set[tuple[str, str]] = frozenset(), removed: set[tuple[str, str]] = frozenset()) -> Any:
    """Evidence with the test programme."""
    return WorkoutEvidence(categories=CATEGORIES, recorded=frozenset(recorded), removed=frozenset(removed))


class HideUnconfirmedWorkoutsTests(unittest.TestCase):
    def test_past_session_without_watch_activity_is_hidden(self) -> None:
        by_date = {LAST_WEEK_TUESDAY: [_event("Push"), _event("Dentiste")]}
        hide_unconfirmed_workouts(by_date, TODAY, _evidence())
        self.assertEqual([e["titre"] for e in by_date[LAST_WEEK_TUESDAY]], ["Dentiste"])

    def test_past_session_with_watch_activity_of_its_category_stays(self) -> None:
        by_date = {LAST_WEEK_THURSDAY: [_event("Séance EF")]}
        hide_unconfirmed_workouts(by_date, TODAY, _evidence(recorded={(LAST_WEEK_THURSDAY, "cardio")}))
        self.assertEqual(len(by_date[LAST_WEEK_THURSDAY]), 1)

    def test_activity_of_another_category_does_not_count(self) -> None:
        by_date = {LAST_WEEK_TUESDAY: [_event("Push")]}
        hide_unconfirmed_workouts(by_date, TODAY, _evidence(recorded={(LAST_WEEK_TUESDAY, "cardio")}))
        self.assertEqual(by_date[LAST_WEEK_TUESDAY], [])

    def test_today_and_coming_sessions_stay_without_activity(self) -> None:
        by_date = {"2026-12-17": [_event("Push")], "2026-12-19": [_event("Séance EF")]}
        hide_unconfirmed_workouts(by_date, TODAY, _evidence())
        self.assertEqual(len(by_date["2026-12-17"]), 1)
        self.assertEqual(len(by_date["2026-12-19"]), 1)

    def test_removed_session_is_hidden_even_ahead_or_done(self) -> None:
        by_date = {"2026-12-19": [_event("Push")], LAST_WEEK_TUESDAY: [_event("Push")]}
        evidence = _evidence(
            recorded={(LAST_WEEK_TUESDAY, "muscu")},
            removed={("2026-W51", "push"), ("2026-W50", "push")},
        )
        hide_unconfirmed_workouts(by_date, TODAY, evidence)
        self.assertEqual(by_date, {"2026-12-19": [], LAST_WEEK_TUESDAY: []})

    def test_removal_only_applies_to_its_week(self) -> None:
        by_date = {"2026-12-19": [_event("Push")]}
        hide_unconfirmed_workouts(by_date, TODAY, _evidence(removed={("2026-W50", "push")}))
        self.assertEqual(len(by_date["2026-12-19"]), 1)

    def test_events_outside_the_programme_are_untouched(self) -> None:
        by_date = {LAST_WEEK_TUESDAY: [_event("Soccer"), _event("Anniversaire de Léa")]}
        hide_unconfirmed_workouts(by_date, TODAY, _evidence(removed={("2026-W50", "soccer")}))
        self.assertEqual(len(by_date[LAST_WEEK_TUESDAY]), 2)  # a removal mark outside the programme: ignored
        by_date = {LAST_WEEK_TUESDAY: [_event("Footing libre")]}
        hide_unconfirmed_workouts(by_date, TODAY, _evidence())
        self.assertEqual(len(by_date[LAST_WEEK_TUESDAY]), 1)


class RemovedSessionsTests(unittest.TestCase):
    def test_soccer_replacement_enters_grid_evidence(self) -> None:
        plan = {"semaine": "2026-W51", "remplacees": ["Séance EF"]}
        with (
            mock.patch.object(calendar_build, "_read_store_json", return_value=plan),
            mock.patch.object(calendar_build.core_weekly_workouts, "read_state", return_value={}),
            mock.patch.object(calendar_build.core_weekly_workouts, "session_categories", return_value=CATEGORIES),
            mock.patch("build.health.shared.watch_recorded_days", return_value=[]),
        ):
            evidence = calendar_build._workout_evidence()
        by_date = {"2026-12-19": [_event("Séance EF"), _event("Dentiste")]}
        hide_unconfirmed_workouts(by_date, TODAY, evidence)
        self.assertEqual(by_date["2026-12-19"], [_event("Dentiste")])

    def test_reads_retiree_marks_with_normalized_names(self) -> None:
        state = {
            "2026-W50": {"Séance EF": {"retiree": True}, "Push": {"jour": 3}},
            "2026-W51": {"Pull": {"uid": "abc"}},
            "broken": "not a dict",
        }
        self.assertEqual(removed_sessions(state), frozenset({("2026-W50", "seance ef")}))


class WeekStripPastWorkoutTests(unittest.TestCase):
    def _markers(self, item: dict[str, Any]) -> list[WeekMarker]:
        marked: list[WeekMarker] = []
        blocks = {"forme": [{"type": "programme", "semaine": [item]}]}
        by_date: dict[str, dict[str, Any]] = {item["date"]: {"marques": [{"cat": "agenda", "titre": "Push"}]}}
        _add_week_workout_markers(by_date, lambda _day, marker: marked.append(marker), blocks, "2026-12-17")
        self.assertEqual(by_date[item["date"]]["marques"], [], "the Google copy is always consumed")
        return marked

    def test_past_session_not_done_is_left_out(self) -> None:
        item = {"date": "2026-12-15", "seance": "Push", "cat": "muscu", "passe": True, "fait": False}
        self.assertEqual(self._markers(item), [])

    def test_past_session_done_is_shown(self) -> None:
        item = {"date": "2026-12-15", "seance": "Push", "cat": "muscu", "passe": True, "fait": True}
        [marker] = self._markers(item)
        self.assertTrue(marker.to_dict()["fait"])

    def test_coming_session_is_planned(self) -> None:
        item = {"date": "2026-12-18", "seance": "Push", "cat": "muscu", "passe": False, "fait": False}
        [marker] = self._markers(item)
        self.assertEqual(marker.to_dict()["detail"], "séance prévue")


if __name__ == "__main__":
    unittest.main()
