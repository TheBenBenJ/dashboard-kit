#!/usr/bin/env python3
"""Characterization test of collectors/daily_recap.py `main()`: summary line, file written, then left unchanged.

The brief comes from a temporary brief-data.json; the target file is given on the command line (like the trial mode).
The content of the recap itself is frozen by tests/test_daily_recap.py.

python3 -I tests/test_collector_daily_recap.py
"""

from __future__ import annotations

import datetime
import json
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_admin_tiles as harness  # noqa: E402

NOW = datetime.datetime(2026, 11, 2, 12, 0)
BRIEF_DATA = harness.DATA / "output" / "brief-data.json"
TARGET = harness.DATA / "recap" / "Recap du jour.json"


def brief() -> dict:
    """Day brief with seven empty days and one dentist mark today."""
    days = [{"date": f"2026-11-0{2 + i}", "marques": []} for i in range(7)]
    days[0]["marques"] = [{"cat": "agenda", "titre": "Dentiste 9 h 00 - 10 h 00", "heure": "09:00", "detail": ""}]
    return {
        "donnees_a": "2026-11-02T12:00",
        "meteo": "Couvert, 5 à 16 °C, sec.",
        "semaine": {"jours": days},
        "tuiles": [],
        "themes": [],
        "taches_semaine": {"items": []},
    }


class DailyRecapMainTests(unittest.TestCase):
    """The `main()` summary line, the recap file written, then left unchanged."""

    def run_main(self, module: types.ModuleType) -> dict:
        """Run the collector's `main()` at the frozen moment and return its outcome and output."""
        module.datetime = harness.frozen_datetime(NOW)
        return harness.run_main(module, str(TARGET))

    def test_main_writes_then_reports_unchanged(self) -> None:
        harness.reset(harness.DATA)
        BRIEF_DATA.parent.mkdir(parents=True)
        BRIEF_DATA.write_text(json.dumps({"briefs": [brief()]}), encoding="utf-8")
        module = harness.load_module(harness.collector_file("daily_recap"), "daily_recap_under_test")
        first = self.run_main(module)
        self.assertEqual(first["result"], None)
        written = json.loads(TARGET.read_text(encoding="utf-8"))
        words = len(written["a_dire"].split())
        self.assertEqual(first["stdout"], f"{words} mots à dire, écrit\n")
        self.assertEqual(
            written["a_dire"],
            "Lundi 2 novembre. Couvert, 5 à 16 degrés, sec. Plus rien à l'agenda aujourd'hui. Demain, rien de prévu.",
        )
        self.assertEqual([event["titre"] for event in written["aujourdhui"]], ["Dentiste"])
        self.assertTrue(written["aujourdhui"][0]["passe"])
        second = self.run_main(module)
        self.assertEqual(second["stdout"], f"{words} mots à dire, inchangé\n")


if __name__ == "__main__":
    unittest.main()
