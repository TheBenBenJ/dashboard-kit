#!/usr/bin/env python3
"""Offline tests for core/message_calendar.py (Google Calendar event creation and deduplication).

python3 -I tests/test_message_calendar.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from core import message_calendar as cal  # noqa: E402
from core.message_calendar import CalendarEventSpec  # noqa: E402

TODAY = datetime.date(2026, 12, 20)
MONDAY = datetime.date(2026, 12, 21)


def make_spec(**overrides: Any) -> CalendarEventSpec:
    """A timed lunch event on a Monday at 13:30."""
    values: dict[str, Any] = {
        "key": "whatsapp:33612345678@s.whatsapp.net",
        "source_app": "WhatsApp",
        "conversation_name": "Julie",
        "date": MONDAY,
        "title": "Manger ensemble",
        "start_time": "13:30",
        "end_time": "",
        "location": "Rennes centre",
        "action": "Rien à faire.",
        "detail": "Déjeuner prévu lundi à 13 h 30.",
    }
    values.update(overrides)
    return CalendarEventSpec(**values)


def http_error(code: int) -> urllib.error.HTTPError:
    """Build an HTTPError without any network call."""
    return urllib.error.HTTPError("https://calendar.test/events", code, "err", {}, None)  # type: ignore[arg-type]


class EventPayloadTests(unittest.TestCase):
    """Time parsing, timed vs all-day payloads, description and location."""

    def test_parse_clock_time_accepts_only_valid_24h_times(self) -> None:
        self.assertEqual(cal.parse_clock_time("13:30"), datetime.time(13, 30))
        self.assertEqual(cal.parse_clock_time("00:05"), datetime.time(0, 5))
        for bad in ("", "24:00", "13:60", "13h30", "9:00", "midi"):
            with self.subTest(bad=bad):
                self.assertIsNone(cal.parse_clock_time(bad))

    def test_timed_event_defaults_to_one_hour_in_paris(self) -> None:
        start, end = cal.build_event_times(MONDAY, "13:30", "")
        self.assertEqual(start, {"dateTime": "2026-12-21T13:30:00", "timeZone": "Europe/Paris"})
        self.assertEqual(end, {"dateTime": "2026-12-21T14:30:00", "timeZone": "Europe/Paris"})

    def test_timed_event_uses_explicit_end_when_later(self) -> None:
        _, end = cal.build_event_times(MONDAY, "13:30", "15:00")
        self.assertEqual(end, {"dateTime": "2026-12-21T15:00:00", "timeZone": "Europe/Paris"})
        _, fallback = cal.build_event_times(MONDAY, "13:30", "13:00")
        self.assertEqual(fallback, {"dateTime": "2026-12-21T14:30:00", "timeZone": "Europe/Paris"})

    def test_dateless_time_creates_all_day_event(self) -> None:
        start, end = cal.build_event_times(MONDAY, "", "")
        self.assertEqual(start, {"date": "2026-12-21"})
        self.assertEqual(end, {"date": "2026-12-22"})

    def test_body_keeps_summary_metadata_and_omits_no_action_line(self) -> None:
        body = make_spec().body()
        self.assertEqual(body["summary"], "Manger ensemble")
        self.assertEqual(body["location"], "Rennes centre")
        self.assertEqual(body["extendedProperties"], {"private": {cal.EVENT_PROPERTY: make_spec().key}})
        self.assertNotIn("Rien à faire.", body["description"])
        self.assertIn("Repéré dans WhatsApp (Julie).", body["description"])
        self.assertIn("Déjeuner prévu lundi à 13 h 30.", body["description"])

        with_task = make_spec(action="Apporter le dessert.", location="").body()
        self.assertNotIn("location", with_task)
        self.assertIn("Apporter le dessert.", with_task["description"])


class MatchingTests(unittest.TestCase):
    """Finding an already-existing event to avoid duplicates."""

    def test_matches_our_marker_first(self) -> None:
        existing = {
            "id": "ev-marked",
            "summary": "Déjeuner modifié",
            "start": {"dateTime": "2026-12-21T12:00:00+01:00"},
            "extendedProperties": {"private": {cal.EVENT_PROPERTY: make_spec().key}},
        }
        self.assertEqual(cal.find_matching_event([existing], make_spec()), existing)

    def test_matches_manual_event_with_same_title_and_close_time(self) -> None:
        close = {"id": "ev-1", "summary": "manger ensemble", "start": {"dateTime": "2026-12-21T13:15:00+01:00"}}
        self.assertEqual(cal.find_matching_event([close], make_spec()), close)
        utc_close = {"id": "ev-utc", "summary": "Manger ensemble", "start": {"dateTime": "2026-12-21T12:30:00Z"}}
        self.assertEqual(cal.find_matching_event([utc_close], make_spec()), utc_close)
        far = {"id": "ev-2", "summary": "Manger ensemble", "start": {"dateTime": "2026-12-21T20:00:00+01:00"}}
        self.assertIsNone(cal.find_matching_event([far], make_spec()))
        cancelled = {
            "id": "ev-3",
            "status": "cancelled",
            "summary": "Manger ensemble",
            "start": {"dateTime": "2026-12-21T13:30:00+01:00"},
        }
        self.assertIsNone(cal.find_matching_event([cancelled], make_spec()))


class SyncEventTests(unittest.TestCase):
    """Idempotent create, skip, update, adopt and manual deletion handling."""

    def test_create_then_unchanged_makes_no_extra_calls(self) -> None:
        calls: list[tuple[str, str, Any]] = []

        def fake_call(path: str = "", method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
            calls.append((method, path, body))
            return {"items": []} if method == "GET" else {"id": "g-1"}

        state: dict[str, dict[str, Any]] = {}
        self.assertEqual(cal.sync_event(make_spec(), state, today=TODAY, call=fake_call), "created")
        self.assertEqual([c[0] for c in calls], ["GET", "POST"])
        self.assertEqual(state[make_spec().key]["uid"], "g-1")

        calls.clear()
        self.assertEqual(cal.sync_event(make_spec(), state, today=TODAY, call=fake_call), "unchanged")
        self.assertEqual(calls, [])

    def test_adopts_existing_event_without_posting_duplicate(self) -> None:
        calls: list[str] = []

        def fake_call(path: str = "", method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
            calls.append(method)
            return {
                "items": [
                    {"id": "manual-1", "summary": "Manger ensemble", "start": {"dateTime": "2026-12-21T13:30:00+01:00"}}
                ]
            }

        state: dict[str, dict[str, Any]] = {}
        self.assertEqual(cal.sync_event(make_spec(), state, today=TODAY, call=fake_call), "adopted")
        self.assertEqual(calls, ["GET"])
        self.assertEqual(state[make_spec().key]["uid"], "manual-1")

    def test_reschedule_patches_existing_event(self) -> None:
        calls: list[tuple[str, str, Any]] = []

        def fake_call(path: str = "", method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
            calls.append((method, path, body))
            return {"items": []} if method == "GET" else {"id": "g-1"}

        state: dict[str, dict[str, Any]] = {}
        cal.sync_event(make_spec(), state, today=TODAY, call=fake_call)
        calls.clear()

        moved = make_spec(start_time="14:00")
        self.assertEqual(cal.sync_event(moved, state, today=TODAY, call=fake_call), "updated")
        self.assertEqual(calls[0][0], "PATCH")
        self.assertEqual(calls[0][1], "/g-1")
        self.assertEqual(calls[0][2]["start"]["dateTime"], "2026-12-21T14:00:00")

    def test_an_entry_follows_its_event_to_another_day(self) -> None:
        def entry(day: str, title: str) -> dict[str, Any]:
            return {"uid": title, "date": day, "heure": "", "titre": title, "empreinte": "x"}

        state = {"w:1#2026-12-21": entry("2026-12-21", "Dîner"), "w:2#2026-12-21": entry("2026-12-21", "Déjeuner")}
        cal.follow_moved_events("w:1", {"w:1#2026-12-22": "diner", "w:1#2026-12-23": "Déjeuner"}, state, today=TODAY)
        self.assertEqual(sorted(state), ["w:1#2026-12-22", "w:2#2026-12-21"])
        self.assertEqual(state["w:1#2026-12-22"]["uid"], "Dîner")

    def test_a_past_entry_never_follows(self) -> None:
        past = {"uid": "g", "date": "2026-12-19", "heure": "", "titre": "Dîner", "empreinte": "x"}
        state = {"w:1#2026-12-19": past}
        cal.follow_moved_events("w:1", {"w:1#2026-12-26": "Dîner"}, state, today=TODAY)
        self.assertEqual(list(state), ["w:1#2026-12-19"])

    def test_deleted_event_is_not_recreated(self) -> None:
        def fake_call(path: str = "", method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
            if method == "PATCH":
                raise http_error(404)
            return {"items": []} if method == "GET" else {"id": "g-1"}

        state: dict[str, dict[str, Any]] = {}
        cal.sync_event(make_spec(), state, today=TODAY, call=fake_call)
        self.assertEqual(
            cal.sync_event(make_spec(start_time="14:00"), state, today=TODAY, call=fake_call), "skipped_deleted"
        )
        self.assertTrue(state[make_spec().key]["supprime"])
        self.assertEqual(
            cal.sync_event(make_spec(start_time="15:00"), state, today=TODAY, call=fake_call), "skipped_deleted"
        )

    def test_past_entry_starts_a_new_event(self) -> None:
        calls: list[str] = []

        def fake_call(path: str = "", method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
            calls.append(method)
            return {"items": []} if method == "GET" else {"id": "g-new"}

        state = {
            make_spec().key: {
                "uid": "g-old",
                "date": "2026-11-10",
                "heure": "12:00",
                "titre": "Ancien",
                "empreinte": "x",
            }
        }
        self.assertEqual(cal.sync_event(make_spec(), state, today=TODAY, call=fake_call), "created")
        self.assertEqual(calls, ["GET", "POST"])
        self.assertEqual(state[make_spec().key]["uid"], "g-new")

    def test_save_state_prunes_old_entries(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "messages-agenda.json"
            state = {
                "old": {"uid": "1", "date": "2026-10-01"},
                "recent": {"uid": "2", "date": "2026-12-19"},
            }
            cal.save_state(state, TODAY, path)
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(list(loaded.keys()), ["recent"])


class HomeTilesExclusionTests(unittest.TestCase):
    """Events already added to Google Calendar must not appear in « Rappels » tiles."""

    def test_dans_agenda_item_is_excluded_from_action_tiles(self) -> None:
        from unittest import mock

        from build_pipeline import inbox as inbox_mod

        inbox = {
            "blocs": [
                {
                    "type": "items",
                    "items": [
                        {
                            "id": "ml-01",
                            "titre": "Manger ensemble",
                            "action": "Ajouté à l'agenda.",
                            "priorite": "haute",
                            "dans_agenda": True,
                        },
                        {
                            "id": "ml-02",
                            "titre": "Payer l'envoi de l'oreillette",
                            "action": "Payer l'envoi.",
                            "priorite": "haute",
                        },
                    ],
                }
            ]
        }
        fake_day: dict[str, Any] = {"tuiles": []}
        with mock.patch.dict(inbox_mod.DAY_DATA, fake_day, clear=True):
            inbox_mod.create_action_tiles(inbox)
            self.assertEqual([t["ref"] for t in fake_day["tuiles"]], ["ml-02"])


if __name__ == "__main__":
    unittest.main()
