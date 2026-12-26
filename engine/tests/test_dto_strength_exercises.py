#!/usr/bin/env python3
"""Characterization test for garmin_exercises and read_exercises output.

This test freezes the exact JSON text of the current implementation so that any
refactor (dataclass migration) preserves every key, order, and value.

python3 -I tests/test_dto_strength_exercises.py
"""

from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# --- mock build.context -------------------------------------------------------

_ctx = types.ModuleType("build.context")
_ctx.ROOT = ROOT
_ctx.CONFIG = {}
_ctx.DAY_DATA = {"date": "2026-11-24"}
_ctx.WEB_DATA = {}
_ctx.TITLES = {}
_ctx.INCIDENTS = []
_ctx.date_fr = lambda d: str(d)  # type: ignore[lambda]
sys.modules.setdefault("build.context", _ctx)

# --- expected JSON strings (copied from current output, keys NOT sorted) -------

_GARMIN_EXPECTED = json.dumps(
    [
        {
            "nom": "Développé couché barre",
            "reps": [8, 8],
            "kg": 65,
            "tonnage": 1000,
        },
        {
            "nom": "Non reconnues par la montre",
            "reps": [],
            "series": 1,
            "kg": None,
            "tonnage": 0,
            "inconnu": True,
        },
    ],
    ensure_ascii=False,
)

_READ_EXPECTED = json.dumps(
    [
        {
            "nom": "Rowing",
            "reps": [8, 8, 8, 8],
            "kg": 54.0,
            "aide": False,
            "tonnage": 1728.0,
        },
        {
            "nom": "Tractions",
            "reps": [10, 10, 10],
            "kg": -30.0,
            "aide": True,
            "tonnage": 0,
        },
    ],
    ensure_ascii=False,
)


# --- additional scenarios for the dataclass migration ---

_GARMIN_TWO_SERIES_SAME = json.dumps(
    [
        {
            "nom": "Développé couché barre",
            "reps": [8, 8, 10],
            "kg": 70,
            "tonnage": 8 * 60 + 8 * 65 + 10 * 70,
        },
        {
            "nom": "Non reconnues par la montre",
            "reps": [],
            "series": 1,
            "kg": None,
            "tonnage": 0,
            "inconnu": True,
        },
    ],
    ensure_ascii=False,
)

_READ_NEGATIVE_WEIGHT = json.dumps(
    [
        {
            "nom": "Rowing",
            "reps": [8, 8, 8, 8],
            "kg": 54.0,
            "aide": False,
            "tonnage": 1728.0,
        },
        {
            "nom": "Tractions",
            "reps": [10, 10, 10],
            "kg": -30.0,
            "aide": True,
            "tonnage": 0,
        },
    ],
    ensure_ascii=False,
)


class GarminSerializationTest(unittest.TestCase):
    """garmin_exercises output must match frozen JSON (no sorted keys)."""

    def test_current_garmin_output(self) -> None:
        from build.health import strength

        result = strength.garmin_exercises(
            [
                ("BENCH_PRESS", "BARBELL_BENCH_PRESS", 8, 60),
                ("BENCH_PRESS", "BARBELL_BENCH_PRESS", 8, 65),
                ("UNKNOWN_CAT", None, 10, 0),
            ]
        )
        self.assertEqual(json.dumps(result, ensure_ascii=False), _GARMIN_EXPECTED)

    def test_two_consecutive_same_exercise_with_unknown(self) -> None:
        from build.health import strength

        result = strength.garmin_exercises(
            [
                ("BENCH_PRESS", "BARBELL_BENCH_PRESS", 8, 60),
                ("BENCH_PRESS", "BARBELL_BENCH_PRESS", 8, 65),
                ("BENCH_PRESS", "BARBELL_BENCH_PRESS", 10, 70),
                ("UNKNOWN_CAT", None, 10, 0),
            ]
        )
        self.assertEqual(json.dumps(result, ensure_ascii=False), _GARMIN_TWO_SERIES_SAME)


class ReadSerializationTest(unittest.TestCase):
    """read_exercises output must match frozen JSON (no sorted keys)."""

    def test_current_read_output(self) -> None:
        from build.health import strength

        result = strength.read_exercises("- x4 54kg 8RM rowing\n- 3x10 délesté -30kg tractions")
        self.assertEqual(json.dumps(result, ensure_ascii=False), _READ_EXPECTED)

    def test_negative_weight_excluded_from_tonnage(self) -> None:
        from build.health import strength

        result = strength.read_exercises("- x4 54kg 8RM rowing\n- 3x10 délesté -30kg tractions")
        self.assertEqual(json.dumps(result, ensure_ascii=False), _READ_NEGATIVE_WEIGHT)


if __name__ == "__main__":
    unittest.main()
