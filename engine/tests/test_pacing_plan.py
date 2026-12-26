#!/usr/bin/env python3
"""The personal part of the pacing comes from `config/pacing.json`; a careful one stands in for a missing file."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import pacing_plan  # noqa: E402
from core.pacing_plan import PacingPlan  # noqa: E402

RAW = {
    "symptomes": [
        {"cle": "fatigue", "nom": "Fatigue"},
        {"cle": "tete", "nom": "Maux de tête", "signe": "Tête qui tire", "icone": "rk-oeil"},
        {"cle": "dos", "nom": "Dos raide", "court": "dos", "signe": "Dos raide"},
    ],
    "surveiller": ["dos", "tete", "inconnu"],
    "matin": ["tete"],
    "vfc_plancher_ms": 60,
    "paliers": {"1": {"nom": "Palier 1", "chargees_max": 0, "semaine": []}},
}


class TestPacingPlan(unittest.TestCase):
    """Reading, order and defaults of the plan."""

    def plan_of(self, text: str | None) -> PacingPlan:
        """The plan read from a settings file with this content, or without the file."""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pacing.json"
            if text is not None:
                path.write_text(text, encoding="utf-8")
            with mock.patch.object(pacing_plan, "config_path", lambda _name: path):
                return pacing_plan.pacing_plan.__wrapped__()

    def test_the_settings_say_the_symptoms(self) -> None:
        """Names, short names and signs come from the file, in the order each list asks for."""
        plan = self.plan_of(json.dumps(RAW))
        self.assertEqual([symptom.short for symptom in plan.symptoms], ["fatigue", "maux de tête", "dos"])
        self.assertEqual([symptom.key for symptom in plan.named(plan.watched)], ["dos", "tete"])
        self.assertEqual(plan.signs_text, "Dos raide, tête qui tire.")
        self.assertEqual(plan.hrv_floor_ms, 60)

    def test_a_missing_or_broken_file_keeps_the_careful_plan(self) -> None:
        """No heavy day is ever allowed by default."""
        for text in (None, "{", "[]", "{}"):
            with self.subTest(text=text), self.assertLogs("core.pacing_plan") if text else mock.MagicMock():
                plan = self.plan_of(text)
                self.assertEqual(plan, PacingPlan())
        self.assertEqual({stage["chargees_max"] for stage in pacing_plan.DEFAULT_STAGES.values()}, {0})


if __name__ == "__main__":
    unittest.main()
