#!/usr/bin/env python3
"""Characterization test for strength_sessions() on origin/main.

This test captures the current behavior and must stay green after the
dataclass conversion.  It never reads the clock, the network or real data.
It asserts on the exact JSON serialization (key order and all values).

python3 -I tests/test_dto_strength_sessions.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build.health import strength


class StrengthSessionsCharacterizationTest(unittest.TestCase):
    """Characterization test: output of strength_sessions() on controlled inputs.

    This test captures the current behavior and must stay green after the
    dataclass conversion.  It never reads the clock, the network or real data.
    """

    def _result_json(self, strava_sessions: list[dict], garmin_activities: dict) -> str:
        """Run strength_sessions() and return json.dumps(result, ensure_ascii=False)."""
        with tempfile.TemporaryDirectory() as tmp:
            strava_file = Path(tmp) / "muscu-historique.json"
            garmin_file = Path(tmp) / "garmin-historique.json"
            strava_file.write_text(json.dumps({"seances": strava_sessions}, ensure_ascii=False), encoding="utf-8")
            garmin_file.write_text(json.dumps({"activites": garmin_activities}, ensure_ascii=False), encoding="utf-8")
            with mock.patch.object(strength, "store_path") as mock_store:
                mock_store.side_effect = lambda name, **kwargs: {
                    "muscu-historique.json": strava_file,
                    "garmin-historique.json": garmin_file,
                }[name]
                result = strength.strength_sessions()
        return json.dumps(result, ensure_ascii=False)

    def test_strava_session_with_matched_garmin(self) -> None:
        """A Strava session matched with a Garmin strength_training activity."""
        expected = json.dumps(
            [
                {
                    "id": "s1",
                    "date": "2026-11-22",
                    "heure": "18:00",
                    "nom": "Full body",
                    "duree_min": 55.0,
                    "kcal": 320,
                    "fc_moy": 135,
                    "exos": [
                        {"nom": "Développé couché", "reps": [8], "kg": 60, "tonnage": 480},
                        {"nom": "Rowing", "reps": [10], "kg": 40, "tonnage": 400},
                    ],
                    "garmin": True,
                    "series": 2,
                    "reps": 18,
                    "tonnage": 880,
                },
            ],
            ensure_ascii=False,
        )
        self.assertEqual(
            self._result_json(
                [
                    {
                        "id": "s1",
                        "date": "2026-11-22",
                        "heure": "18:00",
                        "nom": "Full body",
                        "duree_min": 55.0,
                        "kcal": 320,
                        "fc_moy": 135,
                        "description": None,
                    },
                ],
                {
                    "g1": {
                        "id": "g1",
                        "date": "2026-11-22",
                        "debut": "2026-11-22T18:05:00",
                        "type": "strength_training",
                        "nom": "Full body",
                        "duree_min": 52,
                        "kcal": 310,
                        "fc_moy": 130,
                        "series": [
                            ["BENCH_PRESS", "barbell", 8, 60],
                            ["ROW", "cable", 10, 40],
                        ],
                    },
                },
            ),
            expected,
        )

    def test_strava_session_unmatched(self) -> None:
        """A Strava session with no matching Garmin activity."""
        expected = json.dumps(
            [
                {
                    "id": "s2",
                    "date": "2026-11-23",
                    "heure": "07:00",
                    "nom": "Push day",
                    "duree_min": 45.0,
                    "kcal": None,
                    "fc_moy": None,
                    "exos": [],
                    "garmin": False,
                    "series": 0,
                    "reps": 0,
                    "tonnage": None,
                },
            ],
            ensure_ascii=False,
        )
        self.assertEqual(
            self._result_json(
                [
                    {
                        "id": "s2",
                        "date": "2026-11-23",
                        "heure": "07:00",
                        "nom": "Push day",
                        "duree_min": 45.0,
                        "kcal": None,
                        "fc_moy": None,
                        "description": None,
                    },
                ],
                {},
            ),
            expected,
        )

    def test_garmin_only_session(self) -> None:
        """A Garmin strength_training activity with no Strava match."""
        expected = json.dumps(
            [
                {
                    "id": "g2",
                    "date": "2026-11-24",
                    "heure": "09:00",
                    "nom": "Pull day",
                    "duree_min": 50,
                    "kcal": 280,
                    "fc_moy": 120,
                    "exos": [
                        {"nom": "Curl", "reps": [12], "kg": 15, "tonnage": 180},
                        {"nom": "Tractions", "reps": [8], "kg": None, "tonnage": 0},
                    ],
                    "garmin": True,
                    "series": 2,
                    "reps": 20,
                    "tonnage": 180,
                },
            ],
            ensure_ascii=False,
        )
        self.assertEqual(
            self._result_json(
                [],
                {
                    "g2": {
                        "id": "g2",
                        "date": "2026-11-24",
                        "debut": "2026-11-24T09:00:00",
                        "type": "strength_training",
                        "nom": "Pull day",
                        "duree_min": 50,
                        "kcal": 280,
                        "fc_moy": 120,
                        "series": [
                            ["CURL", "dumbbell", 12, 15],
                            ["PULL_UP", "bodyweight", 8, 0],
                        ],
                    },
                },
            ),
            expected,
        )


class RecordedStrengthSessionTest(unittest.TestCase):
    """Unit tests for the RecordedStrengthSession dataclass."""

    def test_to_dict_wire_keys_order(self) -> None:
        """to_dict() writes keys in the same order as the old dict."""
        from build.health.training_models import RecordedStrengthSession

        session = RecordedStrengthSession(
            session_id="test-1",
            date="2026-11-22",
            start="18:00",
            name="Full body",
            minutes=55,
            kcal=320,
            average_hr=135,
            exercises=[
                {"nom": "Développé couché", "reps": [8], "kg": 60, "tonnage": 480},
                {"nom": "Rowing", "reps": [10], "kg": 40, "tonnage": 400},
            ],
            from_garmin=True,
        )
        d = session.to_dict()
        expected_keys = [
            "id",
            "date",
            "heure",
            "nom",
            "duree_min",
            "kcal",
            "fc_moy",
            "exos",
            "garmin",
            "series",
            "reps",
            "tonnage",
        ]
        self.assertEqual(list(d.keys()), expected_keys)
        self.assertEqual(d["id"], "test-1")
        self.assertEqual(d["date"], "2026-11-22")
        self.assertEqual(d["heure"], "18:00")
        self.assertEqual(d["nom"], "Full body")
        self.assertEqual(d["duree_min"], 55)
        self.assertEqual(d["kcal"], 320)
        self.assertEqual(d["fc_moy"], 135)
        self.assertEqual(d["garmin"], True)
        self.assertEqual(len(d["exos"]), 2)
        # Computed fields
        self.assertEqual(d["series"], 2)
        self.assertEqual(d["reps"], 18)
        self.assertEqual(d["tonnage"], 880)

    def test_to_dict_values_match_old_format(self) -> None:
        """to_dict() output must match the old dict format exactly."""
        from build.health.training_models import RecordedStrengthSession

        session = RecordedStrengthSession(
            session_id="s1",
            date="2026-11-22",
            start="18:00",
            name="Full body",
            minutes=55.0,
            kcal=320,
            average_hr=135,
            exercises=[
                {"nom": "Développé couché", "reps": [8], "kg": 60, "tonnage": 480},
                {"nom": "Rowing", "reps": [10], "kg": 40, "tonnage": 400},
            ],
            from_garmin=True,
        )
        d = session.to_dict()
        self.assertEqual(d["id"], "s1")
        self.assertEqual(d["date"], "2026-11-22")
        self.assertEqual(d["heure"], "18:00")
        self.assertEqual(d["nom"], "Full body")
        self.assertEqual(d["duree_min"], 55.0)
        self.assertEqual(d["kcal"], 320)
        self.assertEqual(d["fc_moy"], 135)
        self.assertEqual(d["garmin"], True)
        self.assertEqual(d["series"], 2)
        self.assertEqual(d["reps"], 18)
        self.assertEqual(d["tonnage"], 880)
        self.assertEqual(len(d["exos"]), 2)
        self.assertEqual(d["exos"][0]["nom"], "Développé couché")
        self.assertEqual(d["exos"][1]["nom"], "Rowing")

    def test_to_dict_unmatched_session(self) -> None:
        """An unmatched Strava session has None kcal/fc_moy and no tonnage."""
        from build.health.training_models import RecordedStrengthSession

        session = RecordedStrengthSession(
            session_id="s2",
            date="2026-11-23",
            start="07:00",
            name="Push day",
            minutes=45,
            kcal=None,
            average_hr=None,
            exercises=[],
            from_garmin=False,
        )
        d = session.to_dict()
        self.assertEqual(d["kcal"], None)
        self.assertEqual(d["fc_moy"], None)
        self.assertEqual(d["tonnage"], None)
        self.assertEqual(d["garmin"], False)
        self.assertEqual(d["series"], 0)
        self.assertEqual(d["reps"], 0)

    def test_to_dict_garmin_only(self) -> None:
        """A Garmin-only session is marked with from_garmin=True."""
        from build.health.training_models import RecordedStrengthSession

        session = RecordedStrengthSession(
            session_id="g1",
            date="2026-11-24",
            start="09:00",
            name="Pull day",
            minutes=50,
            kcal=280,
            average_hr=120,
            exercises=[
                {"nom": "Curl", "reps": [12], "kg": 15, "tonnage": 180},
                {"nom": "Lat Pull Down", "reps": [10], "kg": 50, "tonnage": 500},
            ],
            from_garmin=True,
        )
        d = session.to_dict()
        self.assertEqual(d["garmin"], True)
        self.assertEqual(d["tonnage"], 680)


if __name__ == "__main__":
    unittest.main()
