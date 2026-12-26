#!/usr/bin/env python3
"""Characterization test for the SleepStagesChart dataclass.

Freezes the wire JSON of the "Sommeil par phase" stacked chart, key order included.
The test must pass before and after replacing the hand-built dict with
`SleepStagesChart(...).to_dict()`. It uses synthetic stores only (no clock, no network).
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _sleep_stages_golden_text() -> str:
    """Expected JSON text of the "Sommeil par phase" chart, key order kept."""
    return json.dumps(
        {
            "type": "barres",
            "titre": "Sommeil par phase",
            "sous_titre": "14 dernières nuits, en heures",
            "unite": "h",
            "empile": True,
            "manquants": [13],
            "categories": [
                "11",
                "12",
                "13",
                "14",
                "15",
                "16",
                "17",
                "18",
                "19",
                "20",
                "21",
                "22",
                "23",
                "24",
            ],
            "series": [
                {
                    "nom": "Profond",
                    "couleur": "d-sommeil-fonce",
                    "valeurs": [
                        0.8999999999999999,
                        1.0,
                        1.0999999999999999,
                        1.2,
                        0.7999999999999999,
                        0.8999999999999999,
                        1.0,
                        1.0999999999999999,
                        1.2,
                        0.7999999999999999,
                        0.8999999999999999,
                        1.0,
                        1.0999999999999999,
                        1.2,
                    ],
                },
                {
                    "nom": "Paradoxal",
                    "couleur": "d-sommeil",
                    "valeurs": [1.5] * 14,
                },
                {
                    "nom": "Léger",
                    "couleur": "d-sommeil-clair",
                    "valeurs": [4.0] * 14,
                },
            ],
        },
        ensure_ascii=False,
    )


class SleepStagesDtoTests(unittest.TestCase):
    """SleepStagesChart serialization matches the frozen golden JSON."""

    def test_sleep_stages_chart_serializes_to_golden(self) -> None:
        """SleepStagesChart.to_dict() must produce the golden JSON text (key order)."""
        import json

        from build.health.garmin_enrich import _build_sleep_bb_charts

        today = datetime.date(2026, 11, 24)
        days_by_date: dict[str, Any] = {}
        for offset in range(14):
            d = today - datetime.timedelta(days=offset)
            wave = offset % 5
            days_by_date[d.isoformat()] = {
                "sommeil_h": 7.5 - 0.4 * wave,
                "sommeil_profond_h": 1.2 - 0.1 * wave,
                "sommeil_leger_h": 4.0,
                "sommeil_rem_h": 1.5,
                "body_battery_max": 90 - 5 * wave,
                "stress_moyen": 28 + wave,
            }
        # Last day in window has no sleep data -> should be in missing
        days_by_date[today.isoformat()]["sommeil_h"] = None

        win14 = [(today - datetime.timedelta(days=n)).isoformat() for n in range(13, -1, -1)]
        result = _build_sleep_bb_charts(days_by_date, win14)

        # The first block must be the sleep stages chart
        self.assertIsNotNone(result)
        blocs = result.get("blocs") if result else None
        self.assertIsNotNone(blocs)
        self.assertGreaterEqual(len(blocs), 1)

        # Compare the full JSON text (no sort_keys) to freeze key order
        actual_text = json.dumps(blocs[0], ensure_ascii=False)
        expected_text = _sleep_stages_golden_text()
        self.assertEqual(actual_text, expected_text)


if __name__ == "__main__":
    unittest.main()
