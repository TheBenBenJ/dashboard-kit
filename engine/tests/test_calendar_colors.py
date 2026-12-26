#!/usr/bin/env python3
"""Offline behavior tests for Google Calendar color synchronization (new events and backfill)."""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from collectors import calendar_colors as colors  # noqa: E402
from collectors.calendar_workouts import Settings  # noqa: E402

START = datetime.datetime(2026, 12, 16, 10, tzinfo=datetime.UTC)


class FakeCalendar:
    """One writable Google calendar: lists events, applies color patches, can fail or refuse some patches."""

    def __init__(self, events: list[dict[str, Any]]) -> None:
        self.events = {event["id"]: event for event in events}
        self.patches: list[tuple[str, str]] = []
        self.backfill_queries: list[dict[str, Any]] = []
        self.offline = False
        self.refused: set[str] = set()

    def __call__(self, url: str, method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
        if url.endswith("calendarList"):
            return {"items": [{"id": "mine", "accessRole": "owner"}, {"id": "shared", "accessRole": "reader"}]}
        if method == "PATCH":
            return self.patch(url.rsplit("/", 1)[-1], body["colorId"])
        if "timeMin" in params:
            self.backfill_queries.append(params)
        return {"items": [dict(event) for event in self.events.values()]}

    def patch(self, event_id: str, color: str) -> dict[str, Any]:
        if self.offline:
            raise OSError("offline")
        if event_id in self.refused:
            raise urllib.error.HTTPError("url", 400, "Bad Request", {}, None)  # type: ignore[arg-type]
        self.patches.append((event_id, color))
        self.events[event_id]["colorId"] = color
        return {}


def run(calendar: FakeCalendar, state: Path, now: datetime.datetime = START) -> colors.PassResult:
    """One refresh pass against the fake calendar, with the default sport rules."""
    with (
        patch.object(colors.google_api, "call", side_effect=calendar),
        patch.object(colors, "read_settings", return_value=Settings()),
    ):
        return colors.sync(state, now)


class CategoryColorTests(unittest.TestCase):
    """Every kind of event gets its own color; workouts keep Tangerine."""

    def test_titles_map_to_their_category_color(self) -> None:
        expected = {
            "6": ("Sport", "Séance de sport", "Entraînement", "Musculation", "Séance Tempo", "Tennis"),
            "3": ("Match de foot", "📺 Football", "Grand Prix de Monaco"),
            "4": ("Dentiste", "Kiné dos", "Prise de sang"),
            "8": ("Réunion client", "Call avec Paul"),
            "9": ("Vol Paris - Lisbonne", "Train pour Lyon"),
            "10": ("Anniversaire de Léa", "Dîner chez maman"),
            "5": ("Rendez-vous notaire", "Contrôle technique"),
            "7": ("Divers", ""),
        }
        for color, titles in expected.items():
            for title in titles:
                self.assertEqual(colors.desired_color({"summary": title}, Settings()), color, title)


class NewEventTests(unittest.TestCase):
    """The first pass starts a boundary; retries and later edits remain safe."""

    def test_new_events_are_colored_once_and_manual_changes_survive(self) -> None:
        calendar = FakeCalendar(
            [
                {"id": "training", "created": "2026-12-16T10:01:00Z", "summary": "Séance Tempo"},
                {"id": "doctor", "created": "2026-12-16T10:02:00Z", "summary": "Dentiste"},
                {"id": "tv", "created": "2026-12-16T10:03:00Z", "summary": "📺 Football"},
            ]
        )
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "state.json"
            self.assertEqual(run(calendar, state).changes, 3)
            self.assertEqual(calendar.patches, [("training", "6"), ("doctor", "4"), ("tv", "3")])
            calendar.patches.clear()
            calendar.events["doctor"]["colorId"] = "11"  # The owner picks another color by hand
            self.assertEqual(run(calendar, state, START + datetime.timedelta(minutes=10)).changes, 0)
            self.assertEqual(calendar.patches, [])

    def test_failed_patch_is_retried_without_advancing_checkpoint(self) -> None:
        calendar = FakeCalendar([{"id": "workout", "created": "2026-12-16T10:01:00Z", "summary": "Musculation"}])
        calendar.offline = True
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder) / "state.json"
            with self.assertRaises(RuntimeError):
                run(calendar, state)
            calendar.offline = False
            self.assertEqual(run(calendar, state, START + datetime.timedelta(minutes=10)).changes, 1)
            self.assertEqual(calendar.patches, [("workout", "6")])


class BackfillTests(unittest.TestCase):
    """Past and upcoming events get the color code once, without touching colors chosen by hand."""

    def test_backfill_colors_old_events_and_respects_manual_colors(self) -> None:
        calendar = FakeCalendar(
            [
                {"id": "plain", "created": "2026-09-01T10:00:00Z", "summary": "Dentiste"},
                {"id": "manual", "created": "2026-09-02T10:00:00Z", "summary": "Réunion", "colorId": "11"},
                {"id": "series", "created": "2026-09-03T10:00:00Z", "summary": "Kiné", "recurrence": ["RRULE"]},
                {"id": "birthday", "created": "2026-09-04T10:00:00Z", "summary": "Léa", "eventType": "birthday"},
                {"id": "gone", "created": "2026-09-05T10:00:00Z", "summary": "Vol", "status": "cancelled"},
            ]
        )
        with tempfile.TemporaryDirectory() as folder:
            state_file = Path(folder) / "state.json"
            result = run(calendar, state_file)
            self.assertEqual(sorted(calendar.patches), [("plain", "4"), ("series", "4")])
            self.assertEqual(result.counts, {"Santé": 2})
            query = calendar.backfill_queries[0]
            self.assertEqual(query["singleEvents"], "false")
            self.assertEqual(query["timeMin"][:10], "2026-06-16")
            self.assertEqual(query["timeMax"][:10], "2027-12-17")
            state = json.loads(state_file.read_text(encoding="utf-8"))
            self.assertEqual(state["backfill"], {"version": colors.RULES_VERSION, "done": ["mine"]})
            calendar.patches.clear()
            run(calendar, state_file, START + datetime.timedelta(minutes=10))
            self.assertEqual(calendar.patches, [])
            self.assertEqual(len(calendar.backfill_queries), 1)

    def test_new_rules_version_recolors_only_automatic_colors(self) -> None:
        calendar = FakeCalendar(
            [
                {"id": "legacy", "created": "2026-12-16T10:01:00Z", "summary": "Dentiste", "colorId": "7"},
                {"id": "ours", "created": "2026-09-01T10:00:00Z", "summary": "Dentiste", "colorId": "9"},
                {"id": "manual", "created": "2026-09-02T10:00:00Z", "summary": "Dentiste", "colorId": "7"},
            ]
        )
        with tempfile.TemporaryDirectory() as folder:
            state_file = Path(folder) / "state.json"
            previous = {
                "activated": "2026-12-16T09:00:00+00:00",
                "backfill": {"version": 0, "done": ["mine"]},
                "calendars": {
                    "mine": {"checkpoint": START.isoformat(), "seen": ["legacy"], "colors": {"ours": "9"}},
                },
            }
            state_file.write_text(json.dumps(previous), encoding="utf-8")
            run(calendar, state_file)
            self.assertEqual(sorted(calendar.patches), [("legacy", "4"), ("ours", "4")])

    def test_backfill_is_capped_and_resumes_next_pass(self) -> None:
        events = [
            {"id": f"e{index:03}", "created": "2026-09-01T10:00:00Z", "summary": "Dentiste"}
            for index in range(colors.MAX_BACKFILL_PATCHES + 5)
        ]
        calendar = FakeCalendar(events)
        with tempfile.TemporaryDirectory() as folder:
            state_file = Path(folder) / "state.json"
            result = run(calendar, state_file)
            self.assertEqual((result.changes, result.pending), (colors.MAX_BACKFILL_PATCHES, 5))
            self.assertIn("5 à reprendre", colors.summary(result))
            result = run(calendar, state_file, START + datetime.timedelta(minutes=10))
            self.assertEqual((result.changes, result.pending), (5, 0))
            self.assertEqual(len(calendar.patches), colors.MAX_BACKFILL_PATCHES + 5)

    def test_refused_event_is_skipped_for_good(self) -> None:
        calendar = FakeCalendar([{"id": "odd", "created": "2026-09-01T10:00:00Z", "summary": "Dentiste"}])
        calendar.refused.add("odd")
        with tempfile.TemporaryDirectory() as folder:
            state_file = Path(folder) / "state.json"
            result = run(calendar, state_file)
            self.assertEqual((result.changes, result.failures, result.pending), (0, 0, 0))
            state = json.loads(state_file.read_text(encoding="utf-8"))
            self.assertEqual(state["calendars"]["mine"]["refused"], ["odd"])
            self.assertEqual(state["backfill"]["done"], ["mine"])


if __name__ == "__main__":
    unittest.main()
