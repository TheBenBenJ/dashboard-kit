#!/usr/bin/env python3
"""Freeze the days of the pacing traffic light history.

python3 -I tests/test_dto_light_history.py
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")
from build import pacing  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class LightHistoryDayTest(unittest.TestCase):
    """A day writes its date, its light (null when unknown) and the reason."""

    def test_green_then_unknown(self) -> None:
        """A green backed by a complete night is kept, a green without a night is null, never omitted."""
        days = [{"date": "2026-11-29", "risque": False}, {"date": "2026-11-30", "risque": False}]
        with (
            mock.patch.object(pacing, "classify_night", side_effect=["complète", "absente"]),
            mock.patch.object(pacing, "morning_markers", return_value=[]),
            mock.patch.object(pacing, "CALCULATED_NIGHT_STATES", ("complète",)),
            mock.patch.object(pacing, "_evaluate_traffic_light", return_value=("vert", "rien à signaler", [])),
        ):
            history = pacing._light_history({}, {}, days, 2)
        self.assertEqual(
            _wire(history),
            _wire(
                [
                    {"date": "2026-11-29", "feu": "vert", "pourquoi": "rien à signaler"},
                    {"date": "2026-11-30", "feu": None, "pourquoi": "rien à signaler"},
                ]
            ),
        )


if __name__ == "__main__":
    unittest.main()
