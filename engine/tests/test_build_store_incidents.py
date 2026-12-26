#!/usr/bin/env python3
"""A store that exists but cannot be parsed is queued as an incident; a missing store stays silent.

python3 -I tests/test_build_store_incidents.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from build import (  # noqa: E402
    context,  # noqa: E402
    freelance,
    pacing,
)
from build.health import post_run, sports_agenda, treatments  # noqa: E402
from build.store_incidents import INCIDENT_TEXT_MAX_CHARS, report_store_failure  # noqa: E402


class StoreIncidentTests(unittest.TestCase):
    """Each fallback keeps its return value and now says why it fell back."""

    def setUp(self) -> None:
        context.INCIDENTS.clear()
        self.addCleanup(context.INCIDENTS.clear)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_a_store_read_twice_is_reported_once(self) -> None:
        sink: list[tuple[str, str]] = []
        for _ in range(2):
            report_store_failure(sink, "voiture", "emprunt-voiture.json", "Financement", ValueError("x"))
        self.assertEqual(len(sink), 1)

    def test_report_store_failure_names_step_store_and_cause(self) -> None:
        sink: list[tuple[str, str]] = []
        report_store_failure(sink, "sante", "garmin.json", "Pacing", ValueError("x" * 500))
        category, text = sink[0]
        self.assertEqual(category, "sante")
        self.assertTrue(text.startswith("Pacing : garmin.json illisible (ValueError : "))
        self.assertEqual(len(text), INCIDENT_TEXT_MAX_CHARS)

    def test_missions_store_corrupt_is_reported_missing_is_silent(self) -> None:
        theme: dict = {}
        with _MultiPatch(lambda filename, **_: self.tmp / filename):
            freelance.missions_direct(theme)
            self.assertEqual(context.INCIDENTS, [])
            (self.tmp / "missions.json").write_text("{not json", encoding="utf-8")
            freelance.missions_direct(theme)
        self.assertEqual(theme, {})
        self.assertEqual([c for c, _ in context.INCIDENTS], ["freelance"])
        self.assertIn("missions.json illisible", context.INCIDENTS[0][1])

    def test_fresh_store_corrupt_is_reported_and_returns_none(self) -> None:
        with _MultiPatch(lambda filename, **_: self.tmp / filename):
            self.assertIsNone(sports_agenda._load_fresh_store_json("foot-l1.json", 2))
            self.assertEqual(context.INCIDENTS, [])
            (self.tmp / "foot-l1.json").write_text("[", encoding="utf-8")
            self.assertIsNone(sports_agenda._load_fresh_store_json("foot-l1.json", 2))
        self.assertEqual([c for c, _ in context.INCIDENTS], ["foot"])

    def test_treatments_store_corrupt_is_reported_and_returns_none(self) -> None:
        with _MultiPatch(lambda filename, **_: self.tmp / filename):
            self.assertIsNone(treatments.treatments_state())
            self.assertEqual(context.INCIDENTS, [])
            (self.tmp / "traitements.json").write_text("nope", encoding="utf-8")
            self.assertIsNone(treatments.treatments_state())
        self.assertEqual([c for c, _ in context.INCIDENTS], ["sante"])
        self.assertIn("traitements.json illisible", context.INCIDENTS[0][1])

    def test_pacing_stores_corrupt_are_reported_with_the_same_fallback(self) -> None:
        with _MultiPatch(lambda filename, **_: self.tmp / filename):
            self.assertEqual(pacing._read_garmin_days(), {})
            self.assertEqual(pacing.read_pacing_journal(), {})
            self.assertEqual(context.INCIDENTS, [])
            (self.tmp / "garmin.json").write_text("{", encoding="utf-8")
            (self.tmp / "pacing-journal.json").write_text("{", encoding="utf-8")
            self.assertEqual(pacing._read_garmin_days(), {})
            self.assertEqual(pacing.read_pacing_journal(), {})
        self.assertEqual([c for c, _ in context.INCIDENTS], ["pacing", "pacing"])

    def test_post_run_recovery_store_corrupt_is_reported(self) -> None:
        pacing_state = {"cfg": {"fenetre_jours": 2}}
        today = pacing.datetime.date.today().isoformat()
        (self.tmp / "garmin.json").write_text("{", encoding="utf-8")
        with (
            _MultiPatch(lambda filename, **_: self.tmp / filename),
            mock.patch.object(pacing, "cached_pacing_state", return_value=pacing_state),
        ):
            self.assertIsNone(post_run.recovery_block(today))
        self.assertEqual([c for c, _ in context.INCIDENTS], ["sante"])


class _MultiPatch:
    """Patch `store_path` in every build module that reads a store, with one fake."""

    TARGETS = (
        "build.freelance.store_path",
        "build.health.sports_agenda.store_path",
        "build.health.treatments.store_path",
        "build.health.post_run.store_path",
        "build.pacing.store_path",
    )

    def __init__(self, fake: object) -> None:
        self._patches = [mock.patch(target, side_effect=fake) for target in self.TARGETS]

    def __enter__(self) -> None:
        for patch in self._patches:
            patch.start()

    def __exit__(self, *_: object) -> None:
        for patch in self._patches:
            patch.stop()


if __name__ == "__main__":
    unittest.main()
