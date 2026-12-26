#!/usr/bin/env python3
"""A night not read yet: the last known one is shown, dated, instead of a dash."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build.formatters import last_known_index
from build.health import readings
from build.pacing import view


class LastKnownNightTest(unittest.TestCase):
    """`last_known_index`, the recovery KPI and the morning reading."""

    def test_last_known_index(self) -> None:
        """The position of the last value, None without any; zero is a value."""
        self.assertEqual(last_known_index([1, 0, None]), 1)
        self.assertIsNone(last_known_index([None]))
        self.assertIsNone(last_known_index([]))

    def test_recovery_kpi(self) -> None:
        """Yesterday's index with its day, and bars that end on it."""
        index = {
            "valeur": None,
            "n": 0,
            "nuit": "pas calculée",
            "nom": "",
            "dates": ["2026-11-30", "2026-12-01"],
            "nuits": ["complète", "pas calculée"],
            "historique": [{"v": 27, "plafond": ""}, {"v": None, "plafond": ""}],
        }
        kpi = view._recovery_index_kpi(index).to_dict()
        self.assertEqual(kpi["valeur"], "27 / 100")
        self.assertTrue(kpi["note"].endswith("nuit pas encore calculée") and " · " in kpi["note"])
        self.assertEqual(kpi["visuel"]["vals"], [27])
        index["historique"] = [{"v": None, "plafond": ""}] * 2
        self.assertEqual(view._recovery_index_kpi(index).to_dict()["valeur"], "—")

    def test_morning_reading(self) -> None:
        """The sleep of the last known night, named in the subtitle."""
        point: dict = {"sous": "nuit pas encore calculée"}
        state = {"tendances": {"sommeil": [8.0, 7.18, None], "noms": ["dim. 29", "hier", "aujourd'hui"]}}
        readings._decorate_pacing_morning(point, state, [], SimpleNamespace())
        self.assertEqual(point["valeur"], "7\u00a0h\u00a011")
        self.assertEqual(point["sous"], "hier · nuit pas encore calculée")
        self.assertEqual(point["viz"]["valeurs"], [8.0, 7.18])


if __name__ == "__main__":
    unittest.main()
