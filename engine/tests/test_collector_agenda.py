#!/usr/bin/env python3
"""Characterization test of the agenda collector (collectors/agenda.py).

Recurrence unfolding, distance, event building and filing, the Google reader (fake API), the AppleScript fallback
(fake `osascript` output), the trip estimate (fake geocoder and router) and the whole pass `main` (readers replaced,
fallbacks, last-reading error) are replayed with a fixed date, the Paris time zone and temporary stores. What is
computed, written and printed is frozen by hashes taken before the collector's readability refactoring: the page's
agenda reads agenda.json and agenda-calendrier.json and the refresh journal shows the printed line.

python3 -I tests/test_collector_agenda.py
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import os
import sys
import tempfile
import time
import types
import unittest
import urllib.request
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, Never, Self
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from collectors import agenda  # noqa: E402


class FixedDate(datetime.date):
    """`date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> Self:
        return cls(2026, 11, 24)


class FixedDateTime(datetime.datetime):
    """`datetime` whose `now()` returns the frozen test moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> Self:
        return cls(2026, 11, 24, 10, 30, 0)


FAKE_DATETIME = types.SimpleNamespace(
    date=FixedDate, datetime=FixedDateTime, time=datetime.time, timedelta=datetime.timedelta
)

SETTINGS = {
    "horizon_jours": 6,
    "horizon_grille_jours": 10,
    "historique_grille_jours": 30,
    "calendriers_exclus": ["Jours fériés", "Anniversaires"],
    "calendriers_grille": ["Jours fériés"],
    "titres_exclus": ["Titre exclu"],
    "mots_sport": ["running", "muscu", "foot"],
    "trajets": {
        "actif": True,
        "domicile": {"latitude": 48.11, "longitude": -1.68},
        "adresses_ignorees": ["maison"],
        "rayon_max_km": 150,
        "distance_min_km": 0.3,
        "marge_min": 5,
        "horizon_jours": 2,
        "mode": "driving",
    },
}


def digest(value: object) -> str:
    """Short SHA-256 of a JSON-serializable value, keys sorted (dates as text)."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


class AgendaCase(unittest.TestCase):
    """Sandbox of the agenda tests: Paris time zone, frozen clock and redirected files."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        old_tz = os.environ.get("TZ")
        os.environ["TZ"] = "Europe/Paris"
        time.tzset()
        self.addCleanup(self.restore, old_tz)
        patches = [
            mock.patch.object(agenda, "CFG", json.loads(json.dumps(SETTINGS))),
            mock.patch.object(agenda, "datetime", FAKE_DATETIME),
            mock.patch.object(agenda, "store_path", lambda name, ensure=False: self.folder / name),
            mock.patch.object(agenda, "GRID_FILE", self.folder / "agenda-calendrier.json"),
            mock.patch.object(agenda, "TRIP_CACHE", self.folder / "trajets-cache.json"),
            mock.patch.object(agenda.time, "sleep", lambda s: None),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def restore(old_tz: str | None) -> None:
        """Put the TZ variable back as it was before the test."""
        if old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old_tz
        time.tzset()


D = datetime.date


class PureFunctionTests(AgendaCase):
    """Pure helpers: recurrence rules, distances, event building and exclusions."""

    def test_recurrence_rules(self) -> None:
        """Every supported recurrence rule gives its occurrences inside the window."""
        start, end = D(2026, 11, 1), D(2026, 12, 31)
        rules = {
            "none": ("", D(2026, 11, 10)),
            "daily": ("FREQ=DAILY;INTERVAL=3", D(2026, 11, 2)),
            "daily until": ("FREQ=DAILY;UNTIL=20261115T000000Z", D(2026, 11, 10)),
            "weekly": ("FREQ=WEEKLY;BYDAY=MO,WE", D(2026, 11, 2)),
            "weekly default day": ("FREQ=WEEKLY;INTERVAL=2", D(2026, 11, 4)),
            "weekly ordinal": ("FREQ=WEEKLY;BYDAY=1MO,-1FR", D(2026, 11, 2)),
            "monthly": ("FREQ=MONTHLY", D(2026, 8, 31)),
            "monthly step": ("FREQ=MONTHLY;INTERVAL=2", D(2026, 9, 15)),
            "yearly": ("FREQ=YEARLY", D(2024, 12, 5)),
            "unknown": ("FREQ=SECONDLY", D(2026, 11, 3)),
            "no equals": ("garbage", D(2026, 11, 3)),
        }
        result = {
            name: [d.isoformat() for d in agenda.occurrences(first_date, rule, start, end)]
            for name, (rule, first_date) in rules.items()
        }
        self.assertEqual(result["none"], ["2026-11-10"])
        self.assertEqual(result["daily"][:3], ["2026-11-02", "2026-11-05", "2026-11-08"])
        self.assertEqual(result["daily until"][-1], "2026-11-15")
        self.assertEqual(result["weekly"][:3], ["2026-11-02", "2026-11-04", "2026-11-09"])
        self.assertEqual(agenda.occurrences(D(2026, 11, 20), "", start, D(2026, 11, 19)), [])
        self.assertEqual(digest(result), "5663ca57ae8c5a30")

    def test_distance(self) -> None:
        """Distances between two points in kilometres, zero for the same point."""
        self.assertAlmostEqual(agenda.distance_km(48.11, -1.68, 48.86, 2.35), 308.6, delta=1)
        self.assertEqual(agenda.distance_km(1, 1, 1, 1), 0)

    def test_event_building_and_filing(self) -> None:
        """Events are built with cleaned fields and filed on the days they cover within the window."""
        item = agenda.build_event(
            "Sport", " Running  ", "Parc\n Lyon", ("08:00", "09:00"), True, "<b>Bonne</b>   séance " + "x" * 400
        )
        self.assertEqual(
            (item["titre"], item["lieu"], item["adresse"], item["sport"]), ("Running", "Parc", "Parc, Lyon", True)
        )
        self.assertEqual(len(item["description"]), 280)
        self.assertNotIn("description", agenda.build_event("A", "B", "", ("", ""), False))
        by_day: dict = {}
        base = {"calendrier": "Perso", "titre": "Foot", "lieu": "Stade", "journee": False, "recurrent": False}
        agenda.file_event(
            by_day,
            base,
            datetime.datetime(2026, 11, 25, 20, 0),
            datetime.datetime(2026, 11, 25, 22, 0),
            D(2026, 11, 24),
            D(2026, 12, 5),
        )
        agenda.file_event(
            by_day,
            {**base, "titre": "Trip", "journee": True},
            datetime.datetime(2026, 11, 26),
            datetime.datetime(2026, 11, 29),
            D(2026, 11, 24),
            D(2026, 11, 28),
        )
        agenda.file_event(
            by_day,
            {**base, "titre": "Night"},
            datetime.datetime(2026, 11, 27, 22, 0),
            datetime.datetime(2026, 11, 28, 6, 0),
            D(2026, 11, 24),
            D(2026, 12, 5),
        )
        self.assertEqual(sorted(d.isoformat() for d in by_day), ["2026-11-25", "2026-11-26", "2026-11-27"])
        self.assertEqual((by_day[D(2026, 11, 25)][0]["heure"], by_day[D(2026, 11, 25)][0]["fin"]), ("20:00", "22:00"))
        self.assertEqual(digest({d.isoformat(): v for d, v in by_day.items()}), "fc94ca1ebbdcb2f2")

    def test_exclusions_and_links(self) -> None:
        """Excluded calendars and titles, holidays kept on the grid only, and route links for real addresses."""
        self.assertTrue(agenda.excluded("Perso", "Titre exclu"))
        self.assertTrue(agenda.excluded("Anniversaires", "x"))
        self.assertFalse(agenda.excluded("Jours fériés", "x", grid=True))
        self.assertTrue(agenda.excluded("Jours fériés", "x"))
        event = {"adresse": "10 rue de la Paix, Paris"}
        self.assertTrue(agenda.maps_link(event))
        self.assertTrue(event["itineraire"].startswith("https://maps.apple.com/?daddr=10%20rue"))
        self.assertFalse(agenda.maps_link({"adresse": "Maison"}))
        self.assertFalse(agenda.maps_link({}))


class ReaderTests(AgendaCase):
    """The Google, EventKit and Calendar-app readers."""

    def test_the_google_reader_skips_excluded_calendars_and_pages_through_events(self) -> None:
        calls = []

        def call(url: str, **params: str) -> dict[str, Any]:
            calls.append((url, sorted(params)))
            if url.endswith("calendarList"):
                return {
                    "items": [
                        {"id": "primary", "summary": "Perso"},
                        {"id": "x", "summary": "Z", "summaryOverride": "Jours fériés"},
                        {"id": "b", "summary": "Anniversaires"},
                    ]
                }
            if "pageToken" not in params and "primary" in url:
                return {
                    "items": [
                        {
                            "summary": "Dentiste",
                            "location": "Cabinet",
                            "start": {"dateTime": "2026-11-25T09:00:00+01:00"},
                            "end": {"dateTime": "2026-11-25T10:00:00+01:00"},
                        },
                        {
                            "summary": "Titre exclu",
                            "start": {"dateTime": "2026-11-25T11:00:00+01:00"},
                            "end": {"dateTime": "2026-11-25T12:00:00+01:00"},
                        },
                        {
                            "summary": "Annulé",
                            "status": "cancelled",
                            "start": {"date": "2026-11-26"},
                            "end": {"date": "2026-11-27"},
                        },
                    ],
                    "nextPageToken": "p2",
                }
            if "primary" in url:
                return {
                    "items": [
                        {
                            "summary": "Congé",
                            "recurringEventId": "r",
                            "start": {"date": "2026-11-27"},
                            "end": {"date": "2026-11-29"},
                        }
                    ]
                }
            return {"items": [{"summary": "Férié", "start": {"date": "2026-11-30"}, "end": {"date": "2026-12-01"}}]}

        import core

        fake = types.SimpleNamespace(call=call)
        with (
            mock.patch.dict(sys.modules, {"core.google_api": fake}),
            mock.patch.object(core, "google_api", fake, create=True),
        ):
            found = agenda.read_google(D(2026, 11, 24), D(2026, 12, 4))
        self.assertEqual(sorted(d.isoformat() for d in found), ["2026-11-25", "2026-11-27", "2026-11-28", "2026-11-30"])
        self.assertEqual(len(calls), 4)
        self.assertEqual(digest({d.isoformat(): v for d, v in found.items()}), "d20f9621b4a498d4")

    def test_the_applescript_fallback(self) -> None:
        """The Calendar-app fallback parses the AppleScript lines, recurrences and all-day events."""
        output = "\n".join(
            [
                "Perso\tRendez-vous\t2026-11-25\t540\t600\tfalse\tCabinet\t",
                "Perso\tHebdo\t2026-11-02\t480\t540\tfalse\t\tFREQ=WEEKLY;BYDAY=TU",
                "Perso\tJournée\t2026-11-26\t0\t0\ttrue\t\t",
                "Anniversaires\tCake\t2026-11-27\t0\t0\ttrue\t\t",
                "short\tline",
            ]
        )
        runs = []

        def run(cmd: list[str], **kwargs: object) -> types.SimpleNamespace:
            runs.append(cmd[0])
            return types.SimpleNamespace(returncode=0 if cmd[0] != "pgrep" else 1, stdout=output, stderr="")

        with mock.patch.object(agenda.subprocess, "run", run):
            found = agenda.read_calendar_app(D(2026, 11, 24), D(2026, 12, 4))
        self.assertEqual(runs, ["pgrep", "open", "osascript", "osascript"])
        self.assertEqual(digest({d.isoformat(): v for d, v in found.items()}), "5c96751f832d75c9")

    def test_a_failing_applescript_raises_its_error(self) -> None:
        def run(cmd: list[str], **kwargs: object) -> types.SimpleNamespace:
            return types.SimpleNamespace(
                returncode=1 if cmd[0] == "osascript" and "-e" not in cmd else 0, stdout="", stderr=" boom "
            )

        with mock.patch.object(agenda.subprocess, "run", run), self.assertRaisesRegex(RuntimeError, "boom"):
            agenda.read_calendar_app(D(2026, 11, 24), D(2026, 12, 4))


class TripTests(AgendaCase):
    """Travel time estimates to the events."""

    def test_trip_estimate(self) -> None:
        """A trip is estimated once from geocoding and routing, then cached."""
        routes = []

        class Response:
            """`urlopen` response stand-in answering a JSON body."""

            def __init__(self, body: object) -> None:
                self.body = json.dumps(body).encode()

            def read(self) -> bytes:
                return self.body

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> bool:
                return False

        def fake_urlopen(request: urllib.request.Request, timeout: float | None = None) -> Response:
            url = request.full_url
            routes.append(url.split("?")[0])
            if "nominatim" in url:
                return Response([{"lat": "48.86", "lon": "2.35", "display_name": "Louvre, Paris"}])
            return Response({"routes": [{"duration": 3600, "distance": 350000}]})

        agenda.CFG["trajets"]["rayon_max_km"] = 500
        event = {"heure": "14:00", "adresse": "Musée du Louvre, Paris", "titre": "Visite"}
        with mock.patch.object(agenda.urllib.request, "urlopen", fake_urlopen):
            agenda.trip(event)
            agenda.trip(dict(event))
        self.assertEqual(event["trajet_min"], 60)
        self.assertEqual(event["depart"], "12:55")
        self.assertEqual(len(routes), 2)  # geocoding once and route once, both then cached
        self.assertEqual(digest(event), "d4aebc306d15dfb7")

    def test_a_failing_route_request_gives_nothing_and_leaves_an_incident(self) -> None:
        def broken_urlopen(request: urllib.request.Request, timeout: float | None = None) -> Never:
            raise OSError("osrm down")

        point = {"longitude": 2.35, "latitude": 48.86}
        with (
            mock.patch.object(agenda.urllib.request, "urlopen", broken_urlopen),
            mock.patch("collectors.shared.incident_log.record_incident") as record_incident,
        ):
            self.assertIsNone(agenda.route(point, point, "driving"))
        record_incident.assert_called_once_with("agenda", "OSRM route : OSError osrm down")

    def test_no_trip_for_an_event_without_time_or_when_disabled(self) -> None:
        event = {"adresse": "Paris", "heure": ""}
        agenda.trip(event)
        self.assertNotIn("trajet_min", event)
        agenda.CFG["trajets"]["actif"] = False
        event = {"adresse": "Paris", "heure": "10:00"}
        agenda.trip(event)
        self.assertEqual(event, {"adresse": "Paris", "heure": "10:00"})


class MainTests(AgendaCase):
    """The whole collector run: reader chosen per platform, fallbacks, grid and history."""

    def sample(self, first_day: datetime.date, last_day: datetime.date) -> dict[datetime.date, list[dict[str, Any]]]:
        """Events the readers return: today, an excluded calendar and title, tomorrow, later and beyond the horizon."""
        e = lambda title, hour, cal="Perso": agenda.build_event(cal, title, "Lyon", (hour, ""), False)  # noqa: E731
        return {
            D(2026, 11, 24): [
                e("Aujourd'hui", "09:00"),
                e("Exclu", "10:00", "Anniversaires"),
                e("Titre exclu", "11:00"),
            ],
            D(2026, 11, 25): [e("Demain", "08:00")],
            D(2026, 11, 28): [e("Plus tard", "")],
            D(2026, 12, 3): [e("Hors horizon", "10:00")],
        }

    def run_main(
        self,
        platform: str,
        eventkit: Callable[[datetime.date, datetime.date], object],
        calendar: Callable[[datetime.date, datetime.date], object] | None,
        argv: tuple[str, ...] = ("agenda.py",),
    ) -> tuple[str, dict[str, str], int | str]:
        """Run the collector on `platform` with these readers; return its output, the files written, the exit code."""
        out = io.StringIO()
        code = 0
        with (
            mock.patch.object(agenda.sys, "platform", platform),
            mock.patch.object(agenda, "read_eventkit", eventkit),
            mock.patch.object(agenda, "read_google", eventkit),
            mock.patch.object(agenda, "read_calendar_app", calendar),
            mock.patch.object(agenda, "trip", lambda e: None),
            mock.patch.object(agenda.sys, "argv", list(argv)),
            redirect_stdout(out),
        ):
            try:
                agenda.main()
            except SystemExit as exit_:
                code = str(exit_.code)
        files = {p.name: p.read_text(encoding="utf-8") for p in sorted(self.folder.iterdir())}
        return out.getvalue(), files, code

    def test_the_server_reads_google(self) -> None:
        printed, files, code = self.run_main("linux", self.sample, None)
        self.assertEqual(code, 0)
        today = json.loads(files["agenda.json"])
        self.assertEqual(today["source"], "google")
        self.assertEqual(
            [j["libelle"] for j in today["jours"]],
            ["Aujourd'hui, mardi 24 novembre", "Demain, mercredi 25 novembre", "Samedi 28 novembre"],
        )
        self.assertEqual(len(today["jours"][0]["evenements"]), 1)
        self.assertEqual(printed, "agenda : 3 événement(s) sur 3 jour(s), lu par l'API Google Agenda\n")
        self.assertEqual(digest([printed, files]), "3a5097292441509e")

    def test_the_mac_falls_back_to_the_calendar_app(self) -> None:
        def broken(first_day: datetime.date, last_day: datetime.date) -> Never:
            raise RuntimeError("EventKit en panne")

        printed, files, code = self.run_main("darwin", broken, self.sample)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(files["agenda.json"])["source"], "calendrier")
        self.assertIn("(EventKit : EventKit en panne)", printed)
        self.assertEqual(digest([printed, files]), "67dd12e315a8fd70")

    def test_when_every_reader_fails_the_last_reading_keeps_the_error(self) -> None:
        (self.folder / "agenda.json").write_text(json.dumps({"jours": [], "source": "eventkit"}), encoding="utf-8")

        def broken(first_day: datetime.date, last_day: datetime.date) -> Never:
            raise RuntimeError("down")

        _, files, code = self.run_main("darwin", broken, broken)
        self.assertEqual(code, "Agenda illisible. EventKit : down. App Calendrier : down")
        self.assertEqual(json.loads(files["agenda.json"])["erreur"], "down")
        _, files, code = self.run_main("linux", broken, broken)
        self.assertIn("pas d'app Calendrier hors du Mac", code)

    def test_the_grid_keeps_the_past_and_replaces_the_days_read(self) -> None:
        self.run_main("linux", self.sample, None)
        grid = json.loads((self.folder / "agenda-calendrier.json").read_text(encoding="utf-8"))
        self.assertEqual(grid["genere_a"], "2026-11-24T10:30")
        old = {
            "genere_a": "x",
            "jours": [
                {"date": "2026-11-20", "evenements": [{"titre": "past", "heure": ""}]},
                {"date": "2026-11-26", "evenements": [{"titre": "stale", "heure": ""}]},
                {"date": "2025-01-01", "evenements": []},
            ],
        }
        (self.folder / "agenda-calendrier.json").write_text(json.dumps(old), encoding="utf-8")
        self.run_main("linux", self.sample, None)
        grid = json.loads((self.folder / "agenda-calendrier.json").read_text(encoding="utf-8"))
        days = [j["date"] for j in grid["jours"]]
        self.assertIn("2026-11-20", days)
        self.assertNotIn("2026-11-26", days)
        self.assertNotIn("2025-01-01", days)
        self.assertEqual(digest(grid), "66b39ef49cb70cd2")

    def test_the_history_import(self) -> None:
        """The history import fills the past grid from the calendar database."""
        with mock.patch.object(agenda, "read_calendar_database", self.sample):
            printed, _, _ = self.run_main("darwin", None, None, argv=("agenda.py", "--historique"))
        self.assertEqual(
            printed, "agenda : historique de la grille rempli, 6 événement(s) sur 4 jour(s) depuis le 2026-10-25\n"
        )


if __name__ == "__main__":
    unittest.main()
