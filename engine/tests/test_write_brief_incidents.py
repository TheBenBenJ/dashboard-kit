#!/usr/bin/env python3
"""A damaged data file keeps its default value and queues an incident; a missing file stays silent."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
for _path in (str(TESTS_DIR), str(TESTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_write_brief  # noqa: E402

from write_brief_parts import context as context_module  # noqa: E402


class ReadJsonIncidentTests(unittest.TestCase):
    """Data files read by write_brief: damaged ones queue an incident, missing ones stay silent."""

    @classmethod
    def setUpClass(cls) -> None:
        test_write_brief.WriteBriefHelpersTests.setUpClass.__func__(cls)  # type: ignore[attr-defined]

    @classmethod
    def tearDownClass(cls) -> None:
        test_write_brief.WriteBriefHelpersTests.tearDownClass.__func__(cls)  # type: ignore[attr-defined]

    def test_damaged_file_returns_default_and_queues_an_incident(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            damaged = Path(folder) / "damaged.json"
            damaged.write_text("{not json", encoding="utf-8")
            ctx = test_write_brief.make_context()
            incidents = ctx.incidents
            with mock.patch.object(context_module, "resolve_read_path", return_value=damaged):
                self.assertEqual(ctx.read_json("damaged.json", {"fallback": 1}), {"fallback": 1})
        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]["rubrique"], "routine")
        self.assertIn("damaged.json", incidents[0]["source"])

    def test_a_damaged_file_read_twice_is_reported_once(self) -> None:
        """jour.json and redaction-cache.json are read twice per pass: one damaged file must give one incident."""
        with tempfile.TemporaryDirectory() as folder:
            damaged = Path(folder) / "jour.json"
            damaged.write_text("{not json", encoding="utf-8")
            ctx = test_write_brief.make_context()
            with mock.patch.object(context_module, "resolve_read_path", return_value=damaged):
                ctx.read_json("jour.json", {})
                ctx.read_json("jour.json", {})
        self.assertEqual(len(ctx.incidents), 1)

    def test_missing_file_stays_silent(self) -> None:
        ctx = test_write_brief.make_context()
        missing = Path("/nonexistent-dashboard-folder/missing.json")
        with mock.patch.object(context_module, "resolve_read_path", return_value=missing):
            self.assertIsNone(ctx.read_json("missing.json"))
        self.assertEqual(ctx.incidents, [])


if __name__ == "__main__":
    unittest.main()
