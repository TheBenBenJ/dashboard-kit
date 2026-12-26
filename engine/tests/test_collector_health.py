#!/usr/bin/env python3
"""Characterization test of the health collector (collectors/health.py): the merge that writes sante.json.

Two replays in temporary folders (settings, the iPhone shortcut's files, the stores) with a fixed clock and the Paris
time zone: the Garmin-only mode used in production, and the legacy mode that merges the shortcut's files (summary file,
one-value folders, next-morning folders, per-sample fusion, sleep phases, dated files, heart-rate detail). What they
print and write is frozen by hashes taken on the code before its readability refactoring (the printed line is shown by
the refresh journal, sante.json is read by the builders), plus a few direct checks of the parsers.

python3 -I tests/test_collector_health.py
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
from contextlib import redirect_stdout
from pathlib import Path
from typing import Self
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from collectors import health  # noqa: E402


class FixedDateTime(datetime.datetime):
    """`datetime` whose `now()` returns the frozen test moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> Self:
        return cls(2026, 11, 24, 9, 30, 12)


FAKE_DATETIME = types.SimpleNamespace(date=datetime.date, datetime=FixedDateTime, timedelta=datetime.timedelta)


def digest(text: str) -> str:
    """Short SHA-256 of a text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def set_mtime(path: Path, year: int, month: int, day: int, hour: int, minute: int) -> None:
    """Set a file's modification time to a local date and time."""
    stamp = datetime.datetime(year, month, day, hour, minute).timestamp()
    os.utime(path, (stamp, stamp))


class HealthCase(unittest.TestCase):
    """Sandbox of the health collector: Paris time zone, frozen clock, redirected stores."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.shortcut = self.base / "shortcut"
        self.stores = self.base / "stores"
        self.shortcut.mkdir()
        self.stores.mkdir()
        old_tz = os.environ.get("TZ")
        os.environ["TZ"] = "Europe/Paris"
        time.tzset()
        self.addCleanup(self.restore_time_zone, old_tz)

    @staticmethod
    def restore_time_zone(old_tz: str | None) -> None:
        """Put the TZ variable back as it was before the test."""
        if old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old_tz
        time.tzset()

    def run_collector(self, config: dict) -> tuple[str, str]:
        """Run the collector with these settings; return what it printed and sante.json, sandbox path masked."""
        out = io.StringIO()
        with (
            mock.patch.object(health, "SETTINGS", config),
            mock.patch.object(health, "store_path", lambda name, ensure=False: self.stores / name),
            mock.patch.object(health, "datetime", FAKE_DATETIME),
            redirect_stdout(out),
        ):
            health.main()
        written = (self.stores / "sante.json").read_text(encoding="utf-8")
        return out.getvalue(), written.replace(str(self.base), "<base>")

    def write(self, folder: Path, name: str, text: str) -> Path:
        """Write `text` to `folder/name`, creating the folders; return the path."""
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class GarminOnlyTests(HealthCase):
    """The Garmin-only merge of sante.json."""

    def test_garmin_only_mode(self) -> None:
        """Garmin-only mode builds sante.json from garmin.json and manual entries, ignoring the iPhone shortcut."""
        (self.stores / "garmin.json").write_text(
            json.dumps(
                {
                    "jours": {
                        "2026-11-20": {
                            "date": "2026-11-20",
                            "pas": 9000,
                            "fc_repos": 48,
                            "fc_heures": [["07:00", 50]],
                            "bb_courbe": [1],
                            "erreur_sommeil": "x",
                            "_note": "n",
                        },
                        "2026-11-22": {"pas": 5000, "distance_km": 3.2},
                    }
                }
            ),
            encoding="utf-8",
        )
        (self.stores / "seances-strava.json").write_text(
            json.dumps({"depuis": "2026-11-15", "seances": [{"date": "2026-11-20", "energie_kcal": 300}]}),
            encoding="utf-8",
        )
        (self.stores / "sante-historique.json").write_text(
            json.dumps(
                {"jours": [{"date": "2026-11-10", "pas": 1}], "seances": [{"date": "2026-11-01"}], "importe_le": "x"}
            ),
            encoding="utf-8",
        )
        config = {
            "source": "garmin",
            "jours_gardes": 30,
            "taille_cm": 180,
            "dossier_raccourci": str(self.shortcut),
            "fichier_fc_detail": "fc.txt",
            "saisies": [
                {"date": "2026-11-20", "pas": 12000, "poids_kg": 80.5, "_note": "balance"},
                {"date": "2026-11-21", "poids_kg": 79, "fc_repos": 50},
            ],
        }
        printed, written = self.run_collector(config)
        data = json.loads(written)
        self.assertEqual(printed, "santé : 3 jour(s) Garmin, dernier 2026-11-22, raccourci iPhone ignoré\n")
        self.assertEqual(data["source"], "garmin")
        self.assertEqual([j["date"] for j in data["jours"]], ["2026-11-20", "2026-11-21", "2026-11-22"])
        first = data["jours"][0]
        self.assertEqual((first["pas"], first["poids_kg"], first["appareil_pas"]), (12000, 80.5, "garmin direct"))
        self.assertEqual(first["_note_saisie"], "balance")
        self.assertNotIn("erreur_sommeil", first)
        self.assertEqual(data["fc_journee"], {"2026-11-20": [["07:00", 50]]})
        self.assertEqual(data["genere_a"], "2026-11-24T09:30")
        self.assertEqual(digest(printed + written), "22615986dc545ced")


class LegacyModeTests(HealthCase):
    """The legacy merge of every Shortcuts source."""

    def seed(self) -> dict:
        """Lay out the legacy Shortcuts files and return the settings that point to them."""
        summary = self.write(
            self.base, "summary.txt", "2026-11-18|8000|6,2 km|400 kcal|30|55|80,2 kg\nbad line\n2026-11-19|9000\n"
        )
        for name, files in {
            "brief-pas": [("9000.txt", (2026, 11, 20, 20, 0)), ("50.txt", (2026, 11, 20, 18, 0))],
            "brief-poids": [("80.5.txt", (2026, 11, 20, 20, 0))],
            "brief-pas-hier": [("8800.txt", (2026, 11, 21, 8, 30))],
        }.items():
            for file_name, stamp in files:
                set_mtime(self.write(self.shortcut, f"{name}/{file_name}", ""), *stamp)
        self.write(
            self.shortcut,
            "brief-pas-detail.txt",
            "2026-11-19T07:00|2026-11-19T07:30|Apple Watch|1000\n2026-11-19T07:10|2026-11-19T07:20|iPhone|400\n"
            "2026-11-19T08:00|2026-11-19T08:10|iPhone|300\nshort|line\n",
        )
        self.write(
            self.shortcut,
            "brief-sleep.txt",
            "2026-11-19T23:00|2026-11-20T06:30|Watch|In Bed\n2026-11-19T23:10|2026-11-20T01:10|Watch|Core\n"
            "2026-11-20T01:10|2026-11-20T02:40|Watch|Deep\n2026-11-20T02:40|2026-11-20T03:30|Watch|REM\n"
            "2026-11-20T03:30|2026-11-20T03:40|Watch|Awake\n",
        )
        self.write(self.shortcut, "brief-pas-jours.txt", "2026-11-17 00:00|7000\n2026-11-18 00:00|8100 pas\n")
        self.write(
            self.shortcut,
            "fc.txt",
            "2026-11-19T07:00|61 bpm\n19 nov. 2026 à 08:10|58\n19/11/2026 09:00|bad\n"
            "20/11/2026 10:15|70\nno bar line\n",
        )
        return {
            "source": "fusion",
            "jours_gardes": 30,
            "taille_cm": 181,
            "fichiers": [str(self.base / "missing.txt"), str(summary)],
            "dossier_raccourci": str(self.shortcut),
            "mesures": {"brief-pas": "pas", "brief-poids": "poids_kg"},
            "mesures_veille": {"brief-pas-hier": "pas"},
            "raccourci_decalage_jours": 1,
            "raccourci_decalage_depuis": "2026-11-01",
            "fusion": {"fichiers": {"brief-pas-detail.txt": "pas"}, "priorite": ["Apple Watch", "iPhone"]},
            "fichier_sommeil": "brief-sleep.txt",
            "fichiers_dates": {"brief-pas-jours.txt": "pas"},
            "fichier_fc_detail": "fc.txt",
            "saisies": [{"date": "2026-11-16", "poids_kg": 82}],
        }

    def test_legacy_mode_merges_every_shortcut_source(self) -> None:
        (self.stores / "sante-historique.json").write_text(
            json.dumps(
                {
                    "jours": [{"date": "2026-11-10", "pas": 1}],
                    "seances": [],
                    "importe_le": "2026-11-01",
                    "fc_journee": {"2026-11-05": [["01:00", 60]]},
                }
            ),
            encoding="utf-8",
        )
        printed, written = self.run_collector(self.seed())
        data = json.loads(written)
        self.assertEqual(data["source"], "fusion")
        self.assertEqual(data["historique_importe_le"], "2026-11-01")
        by_date = {j["date"]: j for j in data["jours"]}
        self.assertEqual(
            (by_date["2026-11-18"]["pas"], by_date["2026-11-18"]["appareil_pas"]), (8100, "raccourci, daté")
        )
        self.assertNotIn("releve_a", by_date["2026-11-18"])
        self.assertEqual(by_date["2026-11-17"]["pas"], 7000)
        self.assertEqual(by_date["2026-11-19"]["appareil_pas"], "fusion Apple Watch + iPhone")
        self.assertEqual((by_date["2026-11-20"]["sommeil_h"], by_date["2026-11-20"]["coucher"]), (4.33, "23:00"))
        self.assertEqual(by_date["2026-11-20"]["releve_a"], "lendemain 08:30")
        self.assertEqual(data["fc_journee"]["2026-11-19"], [["07:00", 61], ["08:10", 58]])
        self.assertEqual(digest(printed + written), "d3bdd98ec72fff17")

    def test_a_next_morning_reading_lower_than_the_evening_is_ignored(self) -> None:
        config = self.seed()
        lower = self.shortcut / "brief-pas-hier" / "8800.txt"
        lower.rename(lower.with_name("100.txt"))
        set_mtime(lower.with_name("100.txt"), 2026, 11, 20, 8, 30)
        printed, _ = self.run_collector(config)
        self.assertIn("relevé du lendemain ignoré pour 2026-11-19 (100 pas, moins que les 9000 du soir", printed)


class ParserTests(unittest.TestCase):
    """Number and moment parsers of the health collector."""

    def test_numbers(self) -> None:
        """Numbers are parsed from French texts with units; anything else gives None."""
        self.assertEqual(health.parse_number("6,2 km"), 6.2)
        self.assertEqual(health.parse_number("1 204 pas"), 1204.0)
        self.assertEqual(health.parse_number("-3"), -3.0)
        self.assertIsNone(health.parse_number("n/a"))

    def test_moments(self) -> None:
        """Moments are parsed from ISO, French and numeric texts; invalid ones give None."""
        expected = datetime.datetime(2026, 10, 8, 7, 45)
        self.assertEqual(health.parse_moment("2026-10-08T07:45"), expected)
        self.assertEqual(health.parse_moment("8 oct. 2026 à 07:45"), expected)
        self.assertEqual(health.parse_moment("08/10/2026 07h45"), expected)
        self.assertIsNone(health.parse_moment("32/13/2026 07:45"))
        self.assertIsNone(health.parse_moment("whatever"))
        self.assertIsNone(health.parse_moment("8 zzz. 2026 à 07:45"))
        self.assertEqual(health.parse_moment("3 juillet 2026 à 9h05"), datetime.datetime(2026, 7, 3, 9, 5))

    def test_day_and_hour_of_each_moment_shape(self) -> None:
        self.assertEqual(health._day_and_hour("2026-10-08T07:45"), ("2026-10-08", "07:45"))
        self.assertEqual(health._day_and_hour("8/10/2026 7h45"), ("2026-10-08", "07:45"))
        self.assertEqual(health._day_and_hour("8 Févr. 2026 à 7:45"), ("2026-02-08", "07:45"))
        self.assertEqual(health._day_and_hour("3 septembre 2026, 21h05"), ("2026-09-03", "21:05"))
        self.assertIsNone(health._day_and_hour("8 zzz. 2026 à 07:45"))
        self.assertIsNone(health._day_and_hour("whatever"))


if __name__ == "__main__":
    unittest.main()
