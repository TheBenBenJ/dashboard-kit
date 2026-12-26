#!/usr/bin/env python3
"""Characterization test of the location-history store (core/trips_store.py), the data of the Déplacements tab.

Three export shapes (Android phone, iPhone, former Takeout) are read, merged into a history, summarized and cut into one
day, from small made-up files: no network, no real position. The behaviour below was frozen before the module's
readability refactoring and must not change (only the Python names may).

python3 -I tests/test_trips_store.py
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import trips_store as store  # noqa: E402

ANDROID = {
    "semanticSegments": [
        {
            "startTime": "2026-11-02T08:00:00.000+01:00",
            "endTime": "2026-11-02T09:00:00.000+01:00",
            "visit": {
                "hierarchyLevel": 0,
                "topCandidate": {
                    "placeId": "H",
                    "semanticType": "HOME",
                    "placeLocation": {"latLng": "48.1100°, 7.6000°"},
                },
            },
        },
        {
            "startTime": "2026-11-02T08:10:00.000+01:00",
            "endTime": "2026-11-02T08:50:00.000+01:00",
            "visit": {"hierarchyLevel": 1, "topCandidate": {"placeLocation": {"latLng": "48.1°, 7.67°"}}},
        },
        {
            "startTime": "2026-11-02T09:00:00.000+01:00",
            "endTime": "2026-11-02T09:30:00.000+01:00",
            "activity": {
                "distanceMeters": "12000",
                "start": {"latLng": "48.11°, 7.60°"},
                "end": {"latLng": "48.20°, 7.67°"},
                "topCandidate": {"type": "IN_PASSENGER_VEHICLE"},
            },
        },
        {
            "startTime": "2026-11-02T09:00:00.000+01:00",
            "endTime": "2026-11-02T09:30:00.000+01:00",
            "timelinePath": [
                {"time": "2026-11-02T09:00:00+01:00", "point": "48.12°, 7.61°"},
                {"point": "48.13°, 7.62°", "durationMinutesOffsetFromStartTime": "10"},
                "junk",
            ],
        },
        "junk",
    ],
    "rawSignals": [
        {"position": {"timestamp": "2026-11-02T09:00:30+01:00", "LatLng": "48.121°, 7.609°", "accuracyMeters": 10}},
        {"position": {"timestamp": "2026-11-02T09:01:00+01:00", "LatLng": "48.122°, 7.608°", "accuracyMeters": 500}},
        {"position": {"timestamp": "2026-11-02T09:01:10+01:00", "LatLng": "48.123°, 7.607°"}},
    ],
}
IPHONE = [
    {
        "startTime": "2026-11-03T12:00:00.000+01:00",
        "endTime": "2026-11-03T13:00:00.000+01:00",
        "visit": {"hierarchyLevel": "0", "topCandidate": {"placeLocation": "geo:48.2,7.77", "semanticType": "WORK"}},
    },
    {
        "startTime": "2026-11-03T13:00:00.000+01:00",
        "endTime": "2026-11-03T13:20:00.000+01:00",
        "activity": {"start": "geo:48.2,7.77", "end": "geo:48.21,7.76", "topCandidate": {"type": "walking"}},
    },
]
TAKEOUT = {
    "timelineObjects": [
        {
            "placeVisit": {
                "location": {
                    "latitudeE7": 481000000,
                    "longitudeE7": 76700000,
                    "placeId": "P1",
                    "name": "Café",
                    "address": "1 rue",
                },
                "duration": {"startTimestamp": "2026-11-04T10:00:00Z", "endTimestamp": "2026-11-04T11:00:00Z"},
            }
        },
        {
            "activitySegment": {
                "activityType": "CYCLING",
                "distance": 3000,
                "startLocation": {"latitudeE7": 481000000, "longitudeE7": 76700000},
                "endLocation": {"latitudeE7": 481100000, "longitudeE7": 76600000},
                "duration": {"startTimestampMs": "1793700000000", "endTimestampMs": "1793701200000"},
                "simplifiedRawPath": {
                    "points": [{"latE7": 481050000, "lngE7": 76650000, "timestampMs": "1793700600000"}]
                },
            }
        },
    ]
}
RECORDS = {
    "locations": [
        {"latitudeE7": 481000000, "longitudeE7": 76700000, "timestamp": "2026-11-04T10:00:00Z", "accuracy": 20}
    ]
}


def read(*files: Any) -> store.ExportContent:
    """Parse the given export files into one `ExportContent`."""
    content = store.ExportContent()
    for data in files:
        store.read_export(data, content)
    return content


class ParsingTests(unittest.TestCase):
    """Parsing of transport modes, times, coordinates, numbers and distances."""

    def test_google_types_become_the_tab_modes(self) -> None:
        self.assertEqual(store.travel_mode("in passenger-vehicle"), "voiture")
        self.assertEqual(store.travel_mode("WALKING"), "marche")
        self.assertEqual(store.travel_mode("IN_SUBWAY"), "transports")
        self.assertEqual(store.travel_mode("SAILING"), "autre")
        self.assertEqual(store.travel_mode(None), "autre")

    def test_times(self) -> None:
        """Times are parsed from ISO texts and epoch milliseconds into Paris time; anything else gives None."""
        self.assertIsNone(store.parse_time(None))
        self.assertIsNone(store.parse_time(""))
        self.assertIsNone(store.parse_time("not a date"))
        self.assertEqual(store.parse_time("2026-11-02T08:00:00").isoformat(), "2026-11-02T08:00:00+01:00")
        self.assertEqual(store.parse_time("2026-11-02T08:00:00Z").isoformat(), "2026-11-02T09:00:00+01:00")
        self.assertEqual(
            store.parse_time("2026-07-02T08:00:00.123456789+05:00").isoformat(), "2026-07-02T08:00:00.123456+05:00"
        )
        self.assertEqual(store.parse_time(1793700000000).isoformat(), "2026-11-03T11:00:00+01:00")
        self.assertEqual(store.parse_time("1793700000000"), store.parse_time(1793700000000))

    def test_coordinates(self) -> None:
        """Coordinates are parsed from every export format; out-of-range or empty ones give None."""
        self.assertEqual(store.parse_coordinates("48.11°, 7.60°"), (48.11, 7.60))
        self.assertEqual(store.parse_coordinates("geo:48.11,7.60"), (48.11, 7.60))
        self.assertEqual(store.parse_coordinates({"latLng": "48.1°, 7.67°"}), (48.1, 7.67))
        self.assertEqual(store.parse_coordinates({"latitudeE7": 481000000, "longitudeE7": 76700000}), (48.1, 7.67))
        for bad in (None, "x", "95.0°, 10.0°", "0.0°, 0.0°", {"foo": 1}, {"latitudeE7": 1}):
            self.assertIsNone(store.parse_coordinates(bad))

    def test_numbers_and_distances(self) -> None:
        """Numbers with a default, and distances between two points in metres."""
        self.assertEqual(store.to_float("12.5"), 12.5)
        self.assertEqual(store.to_float("x", 7), 7)
        self.assertIsNone(store.to_float(None))
        self.assertAlmostEqual(store.distance_meters((48.0, 8.27), (48.0, 7.27)), 74_400, delta=300)
        self.assertEqual(store.distance_meters((48.0, 8.27), (48.0, 8.27)), 0)


class ReadingTests(unittest.TestCase):
    """Reading the Android, iPhone and Takeout exports."""

    def test_the_android_export(self) -> None:
        """The Android export gives its visits, moves and points."""
        content = read(ANDROID)
        self.assertEqual(content.format, "android")
        self.assertEqual(
            content.visits,
            [
                {
                    "t0": "2026-11-02T08:00:00+01:00",
                    "t1": "2026-11-02T09:00:00+01:00",
                    "lat": 48.11,
                    "lon": 7.60,
                    "lieu": "H",
                    "type": "domicile",
                }
            ],
        )
        self.assertEqual(
            content.moves,
            [
                {
                    "t0": "2026-11-02T09:00:00+01:00",
                    "t1": "2026-11-02T09:30:00+01:00",
                    "mode": "voiture",
                    "m": 12000,
                    "de": [48.11, 7.60],
                    "a": [48.2, 7.67],
                }
            ],
        )
        self.assertEqual(
            content.points,
            [
                [1793606400, 48.12, 7.61, 60],
                [1793606400 + 600, 48.13, 7.62, 60],
                [1793606430, 48.121, 7.609, 60],
                [1793606470, 48.123, 7.607, 60],
            ],
        )

    def test_the_iphone_export(self) -> None:
        """The iPhone export gives typed visits and moves with their mode and length."""
        content = read(IPHONE)
        self.assertEqual(content.format, "iphone")
        self.assertEqual(content.visits[0]["type"], "travail")
        self.assertEqual((content.moves[0]["mode"], content.moves[0]["m"]), ("marche", 1336))

    def test_the_takeout_files(self) -> None:
        """The Takeout files give place names, visits, moves and points."""
        content = read(TAKEOUT, RECORDS)
        self.assertEqual(content.format, "takeout")
        self.assertEqual(content.place_names, {"P1": {"nom": "Café", "adresse": "1 rue"}})
        self.assertEqual(content.visits[0]["t0"], "2026-11-04T11:00:00+01:00")
        self.assertEqual(content.moves[0]["t0"], "2026-11-03T11:00:00+01:00")
        self.assertEqual((content.moves[0]["mode"], content.moves[0]["m"]), ("velo", 3000))
        self.assertEqual(len(content.points), 2)

    def test_what_is_not_a_history_gives_nothing(self) -> None:
        for data in ({"hello": 1}, [{"a": 1}], "text", None, []):
            content = read(data)
            self.assertIsNone(content.format)
            self.assertEqual((content.visits, content.moves, content.points), ([], [], []))

    def test_an_inverted_or_positionless_visit_is_dropped(self) -> None:
        content = store.ExportContent()
        content.add_visit("2026-11-02T10:00:00Z", "2026-11-02T09:00:00Z", (48.0, 8.27))
        content.add_visit("2026-11-02T09:00:00Z", "2026-11-02T10:00:00Z", None)
        content.add_move("2026-11-02T10:00:00Z", "2026-11-02T09:00:00Z", "WALKING", 10)
        self.assertEqual((content.visits, content.moves), ([], []))

    def test_a_move_without_distance_is_measured_between_its_ends(self) -> None:
        content = store.ExportContent()
        content.add_move(
            "2026-11-02T09:00:00Z", "2026-11-02T10:00:00Z", "WALKING", None, store.MoveRoute((48.0, 8.27), (48.0, 7.77))
        )
        self.assertAlmostEqual(content.moves[0]["m"], 37_200, delta=200)


class MergeTests(unittest.TestCase):
    """Merging a new export into the history."""

    def test_the_days_of_a_new_file_replace_the_same_days(self) -> None:
        hist = store.load_history(Path("/nonexistent"))
        self.assertEqual(hist, {"imports": [], "visites": [], "trajets": [], "points": {}, "noms": {}})
        days = store.merge_into_history(hist, read(ANDROID, IPHONE))
        self.assertEqual(days, {"2026-11-02", "2026-11-03"})
        self.assertEqual([v["t0"][:10] for v in hist["visites"]], ["2026-11-02", "2026-11-03"])
        self.assertEqual(sorted(hist["points"]), ["2026-11-02"])
        self.assertEqual(
            hist["points"]["2026-11-02"], [[32400, 48.12, 7.61], [32470, 48.123, 7.607], [33000, 48.13, 7.62]]
        )
        again = read(ANDROID)
        again.visits[0]["lat"] = 49.0
        store.merge_into_history(hist, again)
        self.assertEqual([v["lat"] for v in hist["visites"] if v["t0"].startswith("2026-11-02")], [49.0])
        self.assertEqual(len([v for v in hist["visites"] if v["t0"].startswith("2026-11-03")]), 1)

    def test_points_closer_than_a_minute_are_thinned(self) -> None:
        hist = store.load_history(Path("/nonexistent"))
        store.merge_into_history(hist, read(ANDROID))
        seconds = [p[0] for p in hist["points"]["2026-11-02"]]
        self.assertTrue(all(b - a >= store.POINT_INTERVAL_SECONDS for a, b in zip(seconds, seconds[1:])))

    def test_a_poorer_first_day_does_not_replace_a_richer_one(self) -> None:
        hist = store.load_history(Path("/nonexistent"))
        store.merge_into_history(hist, read(ANDROID))
        poor = store.ExportContent()
        poor.add_visit("2026-11-02T08:00:00+01:00", "2026-11-02T09:00:00+01:00", (10.0, 10.0))
        poor.add_visit("2026-11-05T08:00:00+01:00", "2026-11-05T09:00:00+01:00", (10.0, 10.0))
        days = store.merge_into_history(hist, poor)
        self.assertEqual(days, {"2026-11-05"})
        self.assertEqual(hist["visites"][0]["lat"], 48.11)
        self.assertEqual(len(hist["visites"]), 2)


class SummaryTests(unittest.TestCase):
    """The tab summary built from the history."""

    def history(self) -> dict[str, Any]:
        """History merged from the three exports, with a named home place."""
        hist = store.load_history(Path("/nonexistent"))
        store.merge_into_history(hist, read(ANDROID, IPHONE, TAKEOUT))
        hist["noms"]["H"] = {"nom": "Chez moi", "adresse": "ici"}
        return hist

    def test_place_names(self) -> None:
        """A place is named from the history, its type or the geocoding cache."""
        hist = self.history()
        visit = {"type": "domicile"}
        self.assertEqual(store.place_name("H", visit, hist, {}), ("Chez moi", "ici"))
        self.assertEqual(store.place_name("x", {"type": "domicile"}, hist, {}), ("Domicile", None))
        self.assertEqual(store.place_name("x", {"type": "travail"}, hist, {}), ("Travail", None))
        self.assertEqual(store.place_name("x", {}, hist, {"x": {"nom": "Bar", "ville": "Rennes"}}), ("Bar", "Rennes"))
        self.assertEqual(store.place_name("x", {}, hist, {"x": {"ville": "Rennes"}}), (None, "Rennes"))
        self.assertEqual(store.place_name("x", {}, hist, {}), (None, None))

    def test_the_place_key_and_type(self) -> None:
        """Place keys, and the type a place gets from its typed visits."""
        self.assertEqual(store.place_key({"lieu": "H", "lat": 1, "lon": 2}), "H")
        self.assertEqual(store.place_key({"lat": 48.11, "lon": 7.60}), "48.1100,7.6000")
        hist = {
            "visites": [{"lieu": "A", "type": "domicile", "lat": 0, "lon": 0}]
            + [{"lieu": "A", "lat": 0, "lon": 0}] * 4
            + [{"lieu": "B", "lat": 0, "lon": 0}]
        }
        self.assertEqual(store.place_types(hist), {"A": "domicile"})

    def test_the_summary(self) -> None:
        """The summary: first and last day, places, totals per mode and period, and kilometres per day."""
        summary = store.build_summary(self.history(), {})
        self.assertEqual((summary["premier"], summary["dernier"], summary["n_jours"]), ("2026-11-02", "2026-11-04", 3))
        self.assertEqual(summary["lieux_30j"], 3)
        self.assertEqual(summary["totaux"]["tout"]["voiture"], {"km": 12.0, "min": 30, "n": 1})
        self.assertEqual(summary["totaux"]["7j"]["velo"], {"km": 3.0, "min": 20, "n": 1})
        self.assertEqual(summary["totaux"]["tout"]["marche"], {"km": 1.3, "min": 20, "n": 1})
        self.assertEqual(
            summary["jours"],
            [{"d": "2026-11-02", "km": 12.0}, {"d": "2026-11-03", "km": 4.3}, {"d": "2026-11-04", "km": 0}],
        )
        self.assertEqual(
            summary["semaines"], [{"lundi": "2026-11-02", "km": {"voiture": 12.0, "velo": 3.0, "marche": 1.3}}]
        )
        self.assertEqual(summary["mois"], [{"mois": "2026-11", "km": {"voiture": 12.0, "velo": 3.0, "marche": 1.3}}])
        self.assertEqual(summary["modes"]["velo"], "Vélo")
        self.assertEqual(sorted(row["cle"] for row in summary["lieux"]), ["48.2000,7.7700", "H", "P1"])
        home = next(row for row in summary["lieux"] if row["cle"] == "H")
        self.assertEqual(
            (home["nom"], home["ville"], home["type"], home["visites"], home["min"]),
            ("Chez moi", "ici", "domicile", 1, 60),
        )

    def test_an_empty_history_gives_an_empty_summary(self) -> None:
        summary = store.build_summary({"imports": [1, 2, 3, 4, 5, 6, 7]}, {})
        self.assertEqual((summary["jours"], summary["imports"]), ([], [3, 4, 5, 6, 7]))
        self.assertEqual(sorted(summary), ["imports", "jours", "maj"])

    def test_one_day(self) -> None:
        """One day: neighbours, kilometres per mode, visits and moves."""
        day = store.build_day(self.history(), {}, "2026-11-02")
        self.assertEqual((day["date"], day["precedent"], day["suivant"]), ("2026-11-02", None, "2026-11-03"))
        self.assertEqual(day["km"], {"voiture": 12.0})
        self.assertEqual(
            day["visites"],
            [
                {
                    "t0": "2026-11-02T08:00:00+01:00",
                    "t1": "2026-11-02T09:00:00+01:00",
                    "lat": 48.11,
                    "lon": 7.60,
                    "nom": "Chez moi",
                    "ville": "ici",
                    "type": "domicile",
                    "min": 60,
                }
            ],
        )
        self.assertEqual(
            day["trajets"][0],
            {
                "t0": "2026-11-02T09:00:00+01:00",
                "t1": "2026-11-02T09:30:00+01:00",
                "mode": "voiture",
                "km": 12.0,
                "min": 30,
                "de": [48.11, 7.60],
                "a": [48.2, 7.67],
            },
        )
        self.assertEqual(day["trace"][0], [48.12, 7.61])

    def test_a_day_without_gps_points_is_traced_through_its_stays_and_moves(self) -> None:
        day = store.build_day(self.history(), {}, "2026-11-03")
        self.assertEqual(day["trace"], [[48.1, 7.67], [48.11, 7.66], [48.2, 7.77], [48.2, 7.77], [48.21, 7.76]])
        self.assertEqual((day["precedent"], day["suivant"]), ("2026-11-02", "2026-11-04"))

    def test_written_shapes_keep_their_key_order(self) -> None:
        frozen = datetime.datetime(2026, 11, 5, 9, 30)
        with mock.patch.object(store, "paris_wall_now", lambda: frozen):
            hist = self.history()
            shapes = {
                "history": hist,
                "summary": store.build_summary(hist, {}),
                "empty": store.build_summary({"imports": [1]}, {}),
                "days": [store.build_day(hist, {}, day) for day in ("2026-11-02", "2026-11-03", "2026-11-04")],
            }
        text = json.dumps(shapes, ensure_ascii=False)  # key order matters: no sort_keys
        self.assertEqual(hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], "1603a9cba55be191")

    def test_loading_a_saved_history(self) -> None:
        """A damaged history file gives an empty history; a saved one is read back as it was."""
        hist = copy.deepcopy(self.history())
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "history.json"
            path.write_text("{bad", encoding="utf-8")
            self.assertEqual(store.load_history(path)["visites"], [])
            path.write_text(json.dumps(hist), encoding="utf-8")
            self.assertEqual(store.load_history(path), hist)
        self.assertIsInstance(datetime.date.today(), datetime.date)


if __name__ == "__main__":
    unittest.main()
