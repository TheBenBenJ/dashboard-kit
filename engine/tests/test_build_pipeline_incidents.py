#!/usr/bin/env python3
"""A build step that fails keeps its fallback and queues an incident for `incidents.json`."""

from __future__ import annotations

import contextlib
import datetime
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
for _path in (str(TESTS_DIR), str(TESTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_brief_data_baseline  # noqa: E402, F401  (isolates DASHBOARD_DATA before the build is imported)

from build.calendar import INCIDENTS  # noqa: E402
from build_pipeline import themes, tiles  # noqa: E402


class BuildFailureIncidentTests(unittest.TestCase):
    """A failing build step keeps its fallback and queues an incident under its category."""

    def setUp(self) -> None:
        self._saved = list(INCIDENTS)
        INCIDENTS.clear()

    def tearDown(self) -> None:
        INCIDENTS[:] = self._saved

    def _categories(self) -> list[str]:
        """Categories of the incidents queued so far."""
        return [category for category, _ in INCIDENTS]

    def test_pacing_state_failures(self) -> None:
        """A failing pacing state and effort recovery leave empty values and one incident each."""
        with (
            mock.patch.object(themes, "refresh_pacing_state", side_effect=ValueError("bad pacing")),
            mock.patch.object(themes, "effort_recovery", side_effect=OSError("bad hr")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            state = themes.compute_pacing_state()
        self.assertIsNone(state.pacing)
        self.assertEqual(state.effort_recovery, {})
        self.assertEqual(self._categories(), ["pacing", "forme"])
        self.assertIn("ValueError : bad pacing", INCIDENTS[0][1])

    def test_recovery_index_failure(self) -> None:
        """A failing morning check leaves no recovery day and one Fitness incident."""
        with (
            mock.patch.object(themes, "refresh_pacing_state", return_value={"ok": 1}),
            mock.patch.object(themes, "effort_recovery", return_value={}),
            mock.patch.object(themes, "morning_check", side_effect=KeyError("missing")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            state = themes.compute_pacing_state()
        self.assertIsNone(state.recovery_day)
        self.assertEqual(self._categories(), ["forme"])

    def test_pacing_theme_failure_returns_none(self) -> None:
        with (
            mock.patch.object(themes, "build_pacing_theme", side_effect=OSError("down")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertIsNone(themes.safe_pacing_theme())
        self.assertEqual(self._categories(), ["pacing"])

    def test_garmin_enrichment_failure_keeps_themes(self) -> None:
        pair = ({"id": "sante", "blocs": []}, {"id": "forme", "blocs": []})
        with (
            mock.patch.object(themes, "build_health_theme", return_value={}),
            mock.patch.object(themes, "split_fitness", return_value=pair),
            mock.patch.object(themes, "enrich_garmin", side_effect=ValueError("garmin down")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            result = themes.build_health_and_fitness()
        self.assertEqual(result, {"sante": pair[0], "forme": pair[1]})
        self.assertEqual(self._categories(), ["sante"])

    def test_tile_failures_keep_other_tiles(self) -> None:
        rows: list[dict] = []
        with (
            mock.patch.object(tiles, "treatments_state", side_effect=KeyError("x")),
            mock.patch.object(tiles, "tidy_tile", side_effect=OSError("y")),
            mock.patch.object(tiles, "_vat_tile", side_effect=ValueError("z")),
            mock.patch.object(tiles, "outlook_tiles", side_effect=OSError("w")),
            mock.patch.object(tiles, "_gmail_sorting_state", side_effect=OSError("v")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            tiles._append_treatment_tiles(rows)
            tiles._append_file_and_vat_tiles(rows)
            tiles._append_mail_sorting_tiles(rows)
        self.assertEqual(rows, [])
        self.assertEqual(self._categories(), ["pacing", "papiers", "papiers", "a-traiter", "a-traiter"])

    def test_car_deadline_failure(self) -> None:
        """An unreadable car store adds no deadline tile and one car incident."""
        rows: list[dict] = []
        with (
            mock.patch.object(tiles, "store_path", side_effect=OSError("disk")),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            tiles._append_car_deadline_tiles(rows, "2026-11-24")
        self.assertEqual(rows, [])
        self.assertEqual(self._categories(), ["voiture"])


class SpamTileTests(unittest.TestCase):
    """The spam reminder leads to the place where the mails are reviewed."""

    def test_spam_tile_opens_gmail_spam_folder(self) -> None:
        """Clicking the reminder must open Gmail's spam folder, not only the « À traiter » tab."""
        tile = tiles._spam_tile([{"de": "noreply@example.com", "objet": "Un plaisir de vous accueillir"}])
        self.assertEqual(tile["lien"], "https://mail.google.com/mail/u/0/#spam")
        self.assertNotIn("ref", tile)
        self.assertEqual(tile["motif"], "noreply@example.com : Un plaisir de vous accueillir")


class FuelTileTests(unittest.TestCase):
    """Little fuel left in the car is a « Faire le plein » reminder."""

    TODAY = datetime.date(2026, 12, 16)

    def test_enough_fuel_or_no_fuel_reading_gives_no_reminder(self) -> None:
        """A full enough tank, or a reading without fuel, adds nothing."""
        self.assertIsNone(tiles.fuel_tile({"carburant": 60, "autonomie_carburant": 420}, self.TODAY))
        self.assertIsNone(tiles.fuel_tile({"batterie": 5}, self.TODAY))

    def test_low_fuel_is_a_reminder_this_week(self) -> None:
        """Under 20 % or 100 km: a reminder to fill up, opening the car screen."""
        tile = tiles.fuel_tile(
            {"carburant": 18, "autonomie_carburant": 120, "releve": "2026-12-16T09:12:00+01:00"}, self.TODAY
        )
        assert tile is not None
        self.assertEqual(
            (tile["titre"], tile["theme"], tile["priorite"], tile["motif"]),
            ("Faire le plein", "voiture", "moyenne", "18 % d'essence · 120 km d'autonomie"),
        )

    def test_very_low_fuel_is_urgent_and_an_old_reading_is_dated(self) -> None:
        """Under 50 km is urgent; a reading of another day says when it was taken."""
        reading = {"carburant": 30, "autonomie_carburant": 40, "releve": "2026-12-14T18:00:00"}
        tile = tiles.fuel_tile(reading, self.TODAY)
        assert tile is not None
        self.assertEqual(tile["priorite"], "haute")
        self.assertIn("relevé il y a 2 jours", " ".join(tile["motif"].split()))


if __name__ == "__main__":
    unittest.main()
