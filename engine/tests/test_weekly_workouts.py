#!/usr/bin/env python3
"""Characterization test of collectors/weekly_workouts.py: week sessions moved or removed, mirrored in Google Calendar.

A fake Google Calendar (a dict of events) replaces the HTTP calls, the state files live in a temp dir and the dates
are fixed (Monday 2026-11-23): moving, removing, syncing in both directions, the failure fallbacks (incident logged,
page keeps the move) and the printed summary line (parsed by refresh.py) are frozen before the readability
refactoring and must not change.

python3 -I tests/test_weekly_workouts.py
"""

from __future__ import annotations

import datetime
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import warnings
from contextlib import redirect_stdout
from email.message import Message
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")
from collectors import weekly_workouts as S  # noqa: E402

# The HTTPError of the fake calendar is dropped by the collector, as a real one is: nothing to report.
warnings.filterwarnings("ignore", category=ResourceWarning)

TODAY = datetime.date(2026, 11, 23)  # a Monday
MONDAY = TODAY
PLAN = {0: "Séance Tempo", 2: "Full body", 5: "Séance EF"}


class FakeCalendar:
    """The few Google Calendar calls the collector makes, on an in-memory dict of events."""

    def __init__(self) -> None:
        self.events: dict[str, dict[str, Any]] = {}
        self.count = 0
        self.failure: Exception | None = None

    def __call__(self, path: str = "", method: str = "GET", body: dict | None = None, **params: Any) -> dict:
        if self.failure:
            raise self.failure
        if not path:
            if method == "POST":
                self.count += 1
                self.events[f"e{self.count}"] = {"id": f"e{self.count}", **body}
                return {"id": f"e{self.count}"}
            return {"items": list(self.events.values())}
        event_id = path[1:]
        if event_id not in self.events:
            raise urllib.error.HTTPError("u", 404, "x", Message(), io.BytesIO())
        if method == "DELETE":
            del self.events[event_id]
            return {}
        if method == "PATCH":
            self.events[event_id].update(body)
            return {}
        return self.events[event_id]

    def by_title(self, title: str) -> dict[str, Any]:
        return next(event for event in self.events.values() if event["summary"] == title)


class WeeklyWorkoutsTest(unittest.TestCase):
    """Weekly sessions moved, removed and mirrored in Google Calendar."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="dashboard-weekly-")
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.folder = folder
        self.saved = (S.STATE_FILE, S.PLAN_FILE, S.ROOT)
        S.STATE_FILE, S.PLAN_FILE, S.ROOT = folder / "e.json", folder / "p.json", folder
        S.record_plan(MONDAY, PLAN)
        self.calendar = FakeCalendar()

    def tearDown(self) -> None:
        S.STATE_FILE, S.PLAN_FILE, S.ROOT = self.saved

    def incidents(self) -> list[dict[str, str]]:
        """The incidents logged so far."""
        path = self.folder / "data" / "logs" / "incidents.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []

    def test_former_french_names_stay_available_for_other_modules(self) -> None:
        self.assertIs(S.deplacer, S.move_session)
        self.assertIs(S.retirer, S.remove_session)

    def test_week_key_and_monday(self) -> None:
        """The ISO week key of a Monday, and the Monday of a date."""
        self.assertEqual(S.week_key(MONDAY), "2026-W48")
        self.assertEqual(S.monday_of(datetime.date(2026, 11, 29)), MONDAY)

    def test_plan_is_written_once(self) -> None:
        stored = json.loads(S.PLAN_FILE.read_text(encoding="utf-8"))
        self.assertEqual(
            stored, {"semaine": "2026-W48", "plan": {"0": "Séance Tempo", "2": "Full body", "5": "Séance EF"}}
        )
        mtime = S.PLAN_FILE.stat().st_mtime_ns
        S.record_plan(MONDAY, PLAN)
        self.assertEqual(S.PLAN_FILE.stat().st_mtime_ns, mtime)

    def test_sync_creates_events_then_is_idempotent(self) -> None:
        self.assertEqual(S.sync(TODAY, self.calendar), 3)
        self.assertEqual(len(self.calendar.events), 3)
        event = self.calendar.by_title("Séance EF")
        self.assertEqual(event["start"]["date"], "2026-11-28")
        self.assertEqual(event["extendedProperties"]["private"], {"dashboardSeance": "2026-W48|Séance EF"})
        self.assertEqual(S.sync(TODAY, self.calendar), 0)

    def test_sync_adopts_an_existing_event_of_the_same_name(self) -> None:
        self.calendar.events["x1"] = {
            "id": "x1",
            "summary": "séance  EF",
            "start": {"date": "2026-11-28"},
            "end": {"date": "2026-11-29"},
        }
        self.assertEqual(S.sync(TODAY, self.calendar), 3)
        self.assertEqual(len(self.calendar.events), 3)
        self.assertEqual(S.read_state()["2026-W48"]["Séance EF"]["uid"], "x1")

    def test_failed_removal_retries_the_tracked_personal_event(self) -> None:
        self.calendar.events["personal"] = {
            "id": "personal",
            "summary": "Séance EF",
            "start": {"date": "2026-11-28"},
            "end": {"date": "2026-11-29"},
        }
        S.sync(TODAY, self.calendar)
        self.calendar.failure = urllib.error.URLError("offline")
        S.remove_session("Séance EF", TODAY, self.calendar)
        self.assertEqual(S.read_state()["2026-W48"]["Séance EF"]["uid"], "personal")
        self.calendar.failure = None
        S.sync(TODAY, self.calendar)
        self.assertNotIn("personal", self.calendar.events)
        self.assertEqual(S.read_state()["2026-W48"]["Séance EF"], {"retiree": True})

    def test_sync_ignores_a_plan_of_another_week(self) -> None:
        self.assertEqual(S.sync(TODAY + datetime.timedelta(days=7), self.calendar), 0)
        self.assertEqual(self.calendar.events, {})

    def test_past_days_get_no_event(self) -> None:
        self.assertEqual(S.sync(datetime.date(2026, 11, 26), self.calendar), 1)
        self.assertEqual([event["summary"] for event in self.calendar.events.values()], ["Séance EF"])

    def test_move_from_the_page_updates_the_event(self) -> None:
        S.sync(TODAY, self.calendar)
        moved = S.move_session("Séance EF", "2026-11-27", TODAY, self.calendar)
        self.assertEqual(moved["jour"], 4)
        self.assertEqual(self.calendar.by_title("Séance EF")["start"]["date"], "2026-11-27")
        self.assertEqual(S.apply_moves(dict(PLAN), MONDAY), {0: "Séance Tempo", 2: "Full body", 4: "Séance EF"})

    def test_move_refuses_bad_targets(self) -> None:
        wednesday = datetime.date(2026, 11, 25)
        cases = (
            ("Séance EF", "2026-11-30", TODAY, "un jour à venir de cette semaine"),
            ("Séance EF", "2026-11-22", TODAY, "un jour à venir de cette semaine"),
            ("Séance EF", "2026-11-24", wednesday, "un jour à venir de cette semaine"),
            ("Séance EF", "2026-11-25", TODAY, "ce jour a déjà une séance"),
            ("Inconnue", "2026-11-27", TODAY, "séance absente de cette semaine"),
        )
        for title, target, today, reason in cases:
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, reason):
                S.move_session(title, target, today, self.calendar)

    def test_move_without_google_keeps_the_page_and_logs_an_incident(self) -> None:
        self.calendar.failure = urllib.error.URLError("offline")
        moved = S.move_session("Séance EF", "2026-11-27", TODAY, self.calendar)
        self.assertEqual(moved, {"jour": 4})
        incidents = self.incidents()
        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]["rubrique"], "agenda")
        self.assertEqual(
            incidents[0]["texte"], "séance « Séance EF » déplacée sans l'agenda Google : <urlopen error offline>"
        )

    def test_remove_from_the_page_deletes_the_event(self) -> None:
        S.sync(TODAY, self.calendar)
        S.remove_session("Full body", TODAY, self.calendar)
        self.assertEqual(len(self.calendar.events), 2)
        self.assertNotIn(2, S.apply_moves({0: "Séance Tempo", 2: "Full body"}, MONDAY))

    def test_remove_tolerates_an_event_already_gone_and_logs_other_failures(self) -> None:
        S.sync(TODAY, self.calendar)
        del self.calendar.events[S.read_state()["2026-W48"]["Full body"]["uid"]]
        S.remove_session("Full body", TODAY, self.calendar)
        self.assertEqual(self.incidents(), [])
        self.calendar.failure = urllib.error.URLError("offline")
        S.remove_session("Séance EF", TODAY, self.calendar)
        self.assertEqual(len(self.incidents()), 1)
        self.assertEqual(S.read_state()["2026-W48"]["Séance EF"], {"retiree": True, "uid": "e3"})

    def test_google_changes_flow_back_to_the_page(self) -> None:
        S.sync(TODAY, self.calendar)
        self.calendar.by_title("Séance Tempo")["start"]["date"] = "2026-11-24"
        self.assertEqual(S.sync(TODAY, self.calendar), 1)
        self.assertEqual(S.apply_moves(dict(PLAN), MONDAY), {1: "Séance Tempo", 2: "Full body", 5: "Séance EF"})
        self.calendar.by_title("Full body")["start"]["date"] = "2026-12-05"
        self.assertEqual(S.sync(TODAY, self.calendar), 1)
        self.assertEqual(S.read_state()["2026-W48"]["Full body"], {"retiree": True})
        del self.calendar.events[S.read_state()["2026-W48"]["Séance EF"]["uid"]]
        self.assertEqual(S.sync(TODAY, self.calendar), 1)
        self.assertEqual(S.sync(TODAY, self.calendar), 0)
        self.assertEqual(S.apply_moves(dict(PLAN), MONDAY), {1: "Séance Tempo"})

    def tagged(self, title: str, day: str, week: str = "2026-W48") -> str:
        """Add an event the Dashboard created (marked) for `title` on `day`, as a twin left by an older pass."""
        self.calendar.count += 1
        uid = f"e{self.calendar.count}"
        self.calendar.events[uid] = {
            "id": uid,
            "summary": title,
            "start": {"date": day},
            "end": {"date": day},
            "extendedProperties": {"private": {"dashboardSeance": f"{week}|{title}"}},
        }
        return uid

    def write_strava(self, fetched_on: str, sessions: list[dict[str, Any]], since: str = "2026-07-01") -> None:
        """Write `seances-strava.json` in the test root's data/stores/."""
        path = self.folder / "data" / "stores" / "seances-strava.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"depuis": since, "releve_le": fetched_on, "seances": sessions}
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def titles_by_day(self) -> list[tuple[str, str]]:
        """The calendar as sorted (day, title) pairs."""
        return sorted((event["start"]["date"], event["summary"]) for event in self.calendar.events.values())

    def test_twins_left_by_the_dashboard_are_deleted_but_never_the_owners_events(self) -> None:
        S.sync(TODAY, self.calendar)
        self.tagged("Séance EF", "2026-11-28")
        self.tagged("Full body", "2026-11-27")
        self.calendar.events["own"] = {"id": "own", "summary": "Séance EF", "start": {"date": "2026-11-26"}}
        self.assertEqual(S.sync(TODAY, self.calendar), 2)
        self.assertEqual(
            self.titles_by_day(),
            [
                ("2026-11-23", "Séance Tempo"),
                ("2026-11-25", "Full body"),
                ("2026-11-26", "Séance EF"),
                ("2026-11-28", "Séance EF"),
            ],
        )
        self.assertIn("own", self.calendar.events)
        self.assertEqual(S.sync(TODAY, self.calendar), 0)

    def test_a_failed_move_does_not_leave_a_twin(self) -> None:
        S.sync(TODAY, self.calendar)
        self.calendar.failure = urllib.error.URLError("offline")
        S.move_session("Séance EF", "2026-11-27", TODAY, self.calendar)
        self.calendar.failure = None
        S.sync(TODAY, self.calendar)
        self.assertEqual(
            self.titles_by_day(),
            [("2026-11-23", "Séance Tempo"), ("2026-11-25", "Full body"), ("2026-11-27", "Séance EF")],
        )
        self.assertEqual(S.sync(TODAY, self.calendar), 0)

    def test_a_lost_state_adopts_the_dashboard_events_instead_of_creating_new_ones(self) -> None:
        S.sync(TODAY, self.calendar)
        S.STATE_FILE.unlink()
        self.assertEqual(S.sync(TODAY, self.calendar), 3)
        self.assertEqual(len(self.calendar.events), 3)

    def test_deleting_one_of_two_copies_keeps_the_session(self) -> None:
        S.sync(TODAY, self.calendar)
        twin = self.tagged("Séance EF", "2026-11-28")
        del self.calendar.events[S.read_state()["2026-W48"]["Séance EF"]["uid"]]
        S.sync(TODAY, self.calendar)
        self.assertEqual(S.read_state()["2026-W48"]["Séance EF"], {"uid": twin})
        self.assertEqual(S.apply_moves(dict(PLAN), MONDAY), PLAN)

    def test_events_of_sessions_left_out_of_the_plan_are_deleted_from_today_on(self) -> None:
        S.sync(TODAY, self.calendar)
        wednesday = datetime.date(2026, 11, 25)
        S.record_plan(MONDAY, {0: "Push", 2: "Pull", 5: "Séance EF"})
        S.sync(wednesday, self.calendar)
        self.assertEqual(
            self.titles_by_day(),
            [
                ("2026-11-23", "Séance Tempo"),
                ("2026-11-25", "Pull"),
                ("2026-11-28", "Séance EF"),
            ],
        )

    def test_soccer_replacement_deletes_past_tagged_event_but_keeps_personal_events(self) -> None:
        S.sync(TODAY, self.calendar)
        self.calendar.events["personal"] = {
            "id": "personal",
            "summary": "Séance Tempo",
            "start": {"date": "2026-11-23"},
            "end": {"date": "2026-11-24"},
        }
        S.record_plan(MONDAY, PLAN, replaced={"Séance Tempo"})
        S.sync(TODAY + datetime.timedelta(days=2), self.calendar)
        self.assertIn("personal", self.calendar.events)
        self.assertEqual(
            [e["id"] for e in self.calendar.events.values() if e["summary"] == "Séance Tempo"], ["personal"]
        )
        S.sync(TODAY + datetime.timedelta(days=2), self.calendar)
        self.assertEqual(
            [e["id"] for e in self.calendar.events.values() if e["summary"] == "Séance Tempo"], ["personal"]
        )
        self.assertNotIn("uid", S.read_state()["2026-W48"].get("Séance Tempo", {}))

    def test_a_session_done_on_another_day_moves_its_event_there(self) -> None:
        S.sync(TODAY, self.calendar)
        thursday = datetime.date(2026, 11, 26)
        S.record_plan(MONDAY, PLAN, done_elsewhere={"Séance EF": thursday})
        S.sync(thursday, self.calendar)
        self.assertEqual(self.calendar.by_title("Séance EF")["start"]["date"], "2026-11-26")
        self.assertEqual(len(self.calendar.events), 3)
        self.assertEqual(S.apply_moves(dict(PLAN), MONDAY), {0: "Séance Tempo", 2: "Full body", 3: "Séance EF"})
        self.assertEqual(S.sync(thursday, self.calendar), 0)

    def test_a_session_done_on_the_day_of_the_owners_own_event_keeps_only_his(self) -> None:
        S.sync(TODAY, self.calendar)
        thursday = datetime.date(2026, 11, 26)
        self.calendar.events["own"] = {
            "id": "own",
            "summary": "Séance EF",
            "start": {"dateTime": "2026-11-26T18:00:00"},
        }
        S.record_plan(MONDAY, PLAN, done_elsewhere={"Séance EF": thursday})
        S.sync(thursday, self.calendar)
        self.assertEqual(sorted(self.calendar.events), ["e1", "e2", "own"])  # the Saturday copy is gone
        self.assertEqual(S.read_state()["2026-W48"]["Séance EF"], {"jour": 3, "uid": "own"})
        self.assertEqual(S.sync(thursday, self.calendar), 0)

    def test_a_session_done_on_a_day_holding_another_one_drops_its_coming_event(self) -> None:
        S.sync(TODAY, self.calendar)
        wednesday = datetime.date(2026, 11, 25)
        S.record_plan(MONDAY, PLAN, done_elsewhere={"Séance EF": wednesday})
        S.sync(wednesday, self.calendar)
        self.assertEqual(self.titles_by_day(), [("2026-11-23", "Séance Tempo"), ("2026-11-25", "Full body")])
        self.assertEqual(S.read_state()["2026-W48"]["Séance EF"], {"retiree": True})

    def test_past_dashboard_sessions_not_found_by_strava_are_deleted(self) -> None:
        S.sync(TODAY, self.calendar)
        thursday = datetime.date(2026, 11, 26)
        # Monday's cardio was not done; Wednesday's strength was recorded on Strava.
        self.write_strava("2026-11-26", [{"date": "2026-11-25", "type": "Musculation"}])
        self.assertEqual(S.sync(thursday, self.calendar), 1)
        self.assertEqual(self.titles_by_day(), [("2026-11-25", "Full body"), ("2026-11-28", "Séance EF")])
        # Deleting the missed event drops its uid without marking the session retired, and stays idempotent.
        self.assertNotIn("Séance Tempo", S.read_state()["2026-W48"])
        self.assertEqual(S.apply_moves(dict(PLAN), MONDAY), PLAN)
        self.assertEqual(S.sync(thursday, self.calendar), 0)

    def test_past_cleanup_checks_category_and_keeps_today_and_the_owners_own_events(self) -> None:
        S.sync(TODAY, self.calendar)
        wednesday = datetime.date(2026, 11, 25)
        self.calendar.events["own"] = {"id": "own", "summary": "Séance EF", "start": {"date": "2026-11-24"}}
        # Strength on Monday does not match cardio 'Séance Tempo'; Wednesday (today) is never deleted.
        self.write_strava("2026-11-25", [{"date": "2026-11-23", "type": "Musculation"}])
        self.assertEqual(S.sync(wednesday, self.calendar), 1)
        self.assertEqual(
            self.titles_by_day(),
            [("2026-11-24", "Séance EF"), ("2026-11-25", "Full body"), ("2026-11-28", "Séance EF")],
        )
        self.assertIn("own", self.calendar.events)

    def test_past_weeks_unmatched_dashboard_events_are_deleted_when_covered_by_strava(self) -> None:
        S.sync(TODAY, self.calendar)
        self.tagged("Séance EF", "2026-11-22", week="2026-W47")  # Sunday of previous week, missed
        self.tagged("Full body", "2026-11-18", week="2026-W47")  # Wednesday of previous week, done
        self.tagged("Séance Tempo", "2026-11-02", week="2026-W45")  # before Strava's `depuis`
        self.calendar.events["own_past"] = {"id": "own_past", "summary": "Séance EF", "start": {"date": "2026-11-21"}}
        self.write_strava("2026-11-23", [{"date": "2026-11-18", "type": "Musculation"}], since="2026-11-10")
        self.assertEqual(S.sync(TODAY, self.calendar), 1)
        self.assertEqual(
            self.titles_by_day(),
            [
                ("2026-11-02", "Séance Tempo"),
                ("2026-11-18", "Full body"),
                ("2026-11-21", "Séance EF"),
                ("2026-11-23", "Séance Tempo"),
                ("2026-11-25", "Full body"),
                ("2026-11-28", "Séance EF"),
            ],
        )
        self.assertEqual(S.sync(TODAY, self.calendar), 0)

    def test_a_past_followed_personal_event_without_activity_is_deleted(self) -> None:
        """An event of the owner that the Dashboard adopted as its session goes too, unless they renamed it since."""
        self.calendar.events["own"] = {"id": "own", "summary": "Full body", "start": {"date": "2026-11-25"}}
        self.calendar.events["renamed"] = {"id": "renamed", "summary": "Séance Tempo", "start": {"date": "2026-11-23"}}
        S.sync(TODAY, self.calendar)
        self.calendar.events["renamed"]["summary"] = "Dentiste"
        self.write_strava("2026-11-26", [])
        S.sync(datetime.date(2026, 11, 26), self.calendar)
        self.assertNotIn("own", self.calendar.events)
        self.assertIn("renamed", self.calendar.events)
        self.assertNotIn("Full body", S.read_state()["2026-W48"])

    def test_a_past_session_known_to_the_watch_alone_keeps_its_event(self) -> None:
        S.sync(TODAY, self.calendar)
        S.record_plan(MONDAY, PLAN, recorded={("2026-11-25", "muscu"), ("2026-01-02", "cardio")})
        stored = json.loads(S.PLAN_FILE.read_text(encoding="utf-8"))
        self.assertEqual(stored["enregistrees"], [["2026-11-25", "muscu"]])
        self.write_strava("2026-11-26", [])
        S.sync(datetime.date(2026, 11, 26), self.calendar)
        self.assertEqual(self.titles_by_day(), [("2026-11-25", "Full body"), ("2026-11-28", "Séance EF")])

    def test_stale_strava_fetch_does_not_delete_unverified_days(self) -> None:
        S.sync(TODAY, self.calendar)
        wednesday = datetime.date(2026, 11, 25)
        # Strava was last fetched on Monday: Monday was not yet over, so it must stay untouched.
        self.write_strava("2026-11-23", [])
        self.assertEqual(S.sync(wednesday, self.calendar), 0)
        self.assertEqual(len(self.calendar.events), 3)

    def test_caught_up_session_moves_instead_of_being_deleted_on_catch_up_day(self) -> None:
        S.sync(TODAY, self.calendar)
        tuesday = datetime.date(2026, 11, 24)
        self.write_strava("2026-11-24", [{"date": "2026-11-24", "type": "Course"}])
        S.record_plan(MONDAY, PLAN, done_elsewhere={"Séance Tempo": tuesday})
        S.sync(tuesday, self.calendar)
        self.assertEqual(self.calendar.by_title("Séance Tempo")["start"]["date"], "2026-11-24")
        # Next day, Strava confirms Tuesday's run so the moved event stays.
        wednesday = datetime.date(2026, 11, 25)
        self.write_strava("2026-11-25", [{"date": "2026-11-24", "type": "Course"}])
        S.record_plan(MONDAY, PLAN)
        self.assertEqual(S.sync(wednesday, self.calendar), 0)
        self.assertEqual(self.calendar.by_title("Séance Tempo")["start"]["date"], "2026-11-24")

    def test_old_weeks_are_dropped_on_write(self) -> None:
        S.STATE_FILE.write_text(json.dumps({"2026-W01": {"x": {"retiree": True}}, "2026-W47": {}}), encoding="utf-8")
        S.write_state(S.read_state(), MONDAY)
        self.assertEqual(list(S.read_state()), ["2026-W47"])

    def test_a_corrupt_state_file_reads_as_empty(self) -> None:
        S.STATE_FILE.write_text("[1, 2]", encoding="utf-8")
        self.assertEqual(S.read_state(), {})
        S.STATE_FILE.write_text("{broken", encoding="utf-8")
        self.assertEqual(S.read_state(), {})

    def test_same_incident_is_logged_once_a_day(self) -> None:
        S.log_incident("x")
        S.log_incident("x")
        S.log_incident("y")
        self.assertEqual([incident["texte"] for incident in self.incidents()], ["x", "y"])

    def test_main_prints_the_summary_line_parsed_by_refresh(self) -> None:
        saved = S.sync
        try:
            S.sync = lambda: 2
            out = io.StringIO()
            with redirect_stdout(out):
                code = S.main()
            self.assertEqual((code, out.getvalue()), (0, "séances de la semaine : 2 changement(s)\n"))

            def unreachable() -> int:
                raise urllib.error.URLError("offline")

            S.sync = unreachable
            out = io.StringIO()
            with redirect_stdout(out):
                code = S.main()
            self.assertEqual((code, out.getvalue()), (0, "séances de la semaine : agenda Google injoignable\n"))
            self.assertEqual(
                self.incidents()[0]["texte"],
                "séances de la semaine non synchronisées avec l'agenda Google : <urlopen error offline>",
            )
        finally:
            S.sync = saved


if __name__ == "__main__":
    unittest.main(warnings="ignore")
