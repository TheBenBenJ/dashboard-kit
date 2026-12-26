#!/usr/bin/env python3
"""Freeze the HRV, resting heart-rate and sleep markers, without then with a baseline.

python3 -I tests/test_dto_night_markers.py
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")
from build.pacing import night  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class NightMarkersTest(unittest.TestCase):
    """`base`, `zone` and `long` come after `ok`, and only with a baseline."""

    def test_hrv(self) -> None:
        """The baseline can turn a correct reading into a signal: the last `ok` wins, at the same place."""
        entry = {"hrv_semaine": 80, "hrv_bas": 60, "hrv_nuit": 78}
        plain = {"cle": "vfc", "nom": "VFC de la nuit", "valeur": "78 ms", "repere": "moyenne 80 ms", "ok": True}
        self.assertEqual(_wire(night._hrv_marker(entry, {})), _wire(plain))
        self.assertEqual(
            _wire(night._hrv_marker(entry, {"vfc": 78.4})), _wire({**plain, "base": "78 ms", "zone": "repos"})
        )
        self.assertEqual(
            _wire(night._hrv_marker(entry, {"vfc": 120})),
            _wire({**plain, "ok": False, "base": "120 ms", "zone": "signal"}),
        )
        bare = {"cle": "vfc", "nom": "VFC de la nuit", "valeur": "30 ms", "repere": "", "ok": True}
        self.assertEqual(_wire(night._hrv_marker({"hrv_nuit": 30}, {})), _wire(bare))

    def test_resting_heart_rate(self) -> None:
        """The 42-night baseline only counts once slept."""
        baselines = {"fc_repos": 50.2, "fc_semaine": 51}
        plain = {"cle": "fc", "nom": "FC au repos", "valeur": "50 bpm", "repere": "habituelle 52 bpm", "ok": True}
        entry = {"fc_repos": 50}
        self.assertEqual(_wire(night._resting_hr_marker(entry, 52.0, baselines, False)), _wire(plain))
        self.assertEqual(
            _wire(night._resting_hr_marker(entry, 52.0, baselines, True)),
            _wire({**plain, "base": "50 bpm", "zone": "repos"}),
        )
        high = {"cle": "fc", "nom": "FC au repos", "valeur": "90 bpm", "repere": "", "ok": True}
        self.assertEqual(_wire(night._resting_hr_marker({"fc_repos": 90}, None, {}, True)), _wire(high))
        self.assertEqual(
            _wire(night._resting_hr_marker({"fc_repos": 90}, None, baselines, True)),
            _wire({**high, "ok": False, "base": "50 bpm", "zone": "signal"}),
        )

    def test_sleep(self) -> None:
        """A long night is a boolean written after the baseline; there is no zone."""
        plain = night._sleep_duration_marker({"sommeil_h": 8.0, "score_sommeil": 85}, {})
        self.assertEqual(list(plain), ["cle", "nom", "valeur", "repere", "ok"])
        self.assertEqual((plain["cle"], plain["nom"], plain["repere"]), ("sommeil", "Sommeil", "score 85"))
        self.assertIs(plain["ok"], True)
        based = night._sleep_duration_marker({"sommeil_h": 8.0, "score_sommeil": 85}, {"sommeil": 8.0})
        self.assertEqual(_wire(based), _wire({**plain, "base": plain["valeur"], "long": False}))
        short = night._sleep_duration_marker({"sommeil_h": 2.0}, {})
        self.assertEqual((short["repere"], short["ok"]), ("", False))


if __name__ == "__main__":
    unittest.main()
