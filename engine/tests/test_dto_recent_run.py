#!/usr/bin/env python3
"""Freeze the recent Strava runs that run_history() adds to courses-historique.json.

python3 -I tests/test_dto_recent_run.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build.health import running  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class RecentRunTest(unittest.TestCase):
    """A recent run keeps the wire keys, their order and the zero defaults."""

    def _history(self, sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """run_history() on one archived run and these Strava sessions."""
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "courses-historique.json"
            archive.write_text(json.dumps({"courses": [{"id": 1, "date": "2026-11-01"}]}), encoding="utf-8")
            with (
                mock.patch.object(running, "store_path", return_value=archive),
                mock.patch.object(running, "load_strava_sessions", return_value=sessions),
                mock.patch.dict(running.DAY_DATA, {"date": "2026-11-24"}),
            ):
                return running.run_history()

    def test_run_without_total_time_nor_climb(self) -> None:
        """Missing total time and climb become 0, a missing heart rate stays null."""
        history = self._history(
            [
                {"id": 1, "type": "Course", "date": "2026-11-01", "distance_km": 3},
                {"id": 2, "type": "Course", "date": "2026-11-20", "distance_km": 5.5, "duree_min": 33},
                {"id": 3, "type": "Vélo", "date": "2026-11-21", "distance_km": 20},
            ]
        )
        run = {"id": 2, "date": "2026-11-20", "m": 5500.0, "s": 1980, "s_tot": 0, "deniv": 0, "fc": None}
        self.assertEqual(_wire(history), _wire([{"id": 1, "date": "2026-11-01"}, run]))

    def test_complete_run(self) -> None:
        """Every measured value is kept, in metres and seconds."""
        session = {
            "id": 4,
            "type": "Course",
            "date": "2026-11-22",
            "distance_km": 10,
            "duree_min": 60,
            "duree_totale_min": 62,
            "denivele_m": 45,
            "fc_moy": 151,
        }
        run = {"id": 4, "date": "2026-11-22", "m": 10000, "s": 3600, "s_tot": 3720, "deniv": 45, "fc": 151}
        self.assertEqual(_wire(self._history([session])[1]), _wire(run))


if __name__ == "__main__":
    unittest.main()
