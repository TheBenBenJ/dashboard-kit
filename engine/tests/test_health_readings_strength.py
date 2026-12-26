#!/usr/bin/env python3
"""Offline unit tests for build/health/strength.py and build/health/readings.py.

python3 -I tests/test_health_readings_strength.py
"""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr as _date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {}
_context.DAY_DATA = {"date": "2026-11-24"}
_context.WEB_DATA = {}
_context.TITLES = {}
_context.INCIDENTS = []
_context.date_fr = _date_fr
sys.modules.setdefault("build.context", _context)

from build.health import readings, strength  # noqa: E402
from build.health import themes as health_themes  # noqa: E402


class StrengthHelpersTests(unittest.TestCase):
    """Strength helpers: exercise names, Garmin sets and exercises read from text."""

    def test_strength_name_normalizes_and_translates(self) -> None:
        self.assertEqual(strength.strength_name("Back Workout"), "Dos")
        self.assertEqual(strength.strength_name("Upper Body Weight Training"), "Haut du corps")
        self.assertEqual(strength.strength_name("Morning Workout"), "Musculation")
        self.assertEqual(strength.strength_name(""), "Musculation")

    def test_garmin_exercises_aggregates_and_counts_unknowns(self) -> None:
        exercises = strength.garmin_exercises(
            [
                ("BENCH_PRESS", "BARBELL_BENCH_PRESS", 8, 60),
                ("BENCH_PRESS", "BARBELL_BENCH_PRESS", 8, 65),
                ("UNKNOWN_CAT", None, 10, 0),
            ]
        )
        self.assertEqual(len(exercises), 2)
        self.assertEqual(exercises[0]["nom"], "Développé couché barre")
        self.assertEqual(exercises[0]["reps"], [8, 8])
        self.assertEqual(exercises[0]["kg"], 65)
        self.assertEqual(exercises[0]["tonnage"], 8 * 60 + 8 * 65)
        self.assertTrue(exercises[1]["inconnu"])
        self.assertEqual(exercises[1]["series"], 1)

    def test_read_exercises_parses_weights_and_assisted_sets(self) -> None:
        parsed = strength.read_exercises("- x4 54kg 8RM rowing\n- 3x10 délesté -30kg tractions")
        self.assertEqual(len(parsed), 2)
        self.assertEqual((parsed[0]["nom"], parsed[0]["kg"], parsed[0]["tonnage"]), ("Rowing", 54.0, 4 * 8 * 54.0))
        self.assertTrue(parsed[1]["aide"])
        self.assertEqual(parsed[1]["tonnage"], 0)


class ReadingsHelpersTests(unittest.TestCase):
    """Reading subjects with their icons and tints."""

    def test_reading_subjects_assign_icons_and_tints_without_duplicates(self) -> None:
        themes = [
            {
                "id": "sante",
                "blocs": [
                    {"type": "kpis", "items": [{"libelle": "Sommeil moyen"}]},
                    {
                        "type": "analyse",
                        "points": [
                            {"titre": "Aujourd'hui.", "teinte": "rk-sc-cardio"},
                            {"titre": "10 km."},
                            {"titre": "Sommeil."},
                        ],
                    },
                ],
            },
            {
                "id": "a-traiter",
                "blocs": [
                    {
                        "type": "analyse",
                        "points": [
                            {"titre": "Facture EDF"},
                            {"titre": "Colis Chronopost"},
                        ],
                    }
                ],
            },
        ]
        readings.reading_subjects(themes)
        self.assertEqual(themes[0]["blocs"][0]["items"][0]["teinte"], "d-sommeil")
        pts = themes[0]["blocs"][1]["points"]
        self.assertEqual(pts[0]["ico"], "rk-course")
        self.assertEqual(pts[1]["ico"], "rk-drapeau")
        self.assertEqual(pts[2]["ico"], "rk-lune")
        inbox_pts = themes[1]["blocs"][0]["points"]
        self.assertEqual(inbox_pts[0]["ico"], "rk-carte")
        self.assertEqual(inbox_pts[1]["ico"], "rk-colis")

    def test_a_ceasefire_is_not_a_fire(self) -> None:
        points = [{"titre": "Trêve.", "texte": "Un cessez-le-feu prolongé."}, {"titre": "Feux.", "texte": "Au sud."}]
        readings.reading_subjects([{"id": "actu", "blocs": [{"type": "analyse", "points": points}]}])
        self.assertEqual([point["ico"] for point in points], ["rk-epingle", "rk-flamme"])

    def test_race_predictions_tile_is_orange(self) -> None:
        tile = {"libelle": "5 km et semi", "valeur": "24 min 31"}
        readings.reading_subjects([{"id": "forme", "blocs": [{"type": "kpis", "items": [tile]}]}])
        self.assertEqual(tile["teinte"], "rk-c-orange")

    def test_runs_wear_the_orange_runner_rest_the_footsteps_and_recovery_is_grey(self) -> None:
        points = [{"titre": "Récupération."}, {"titre": "Aujourd'hui."}, {"titre": "Course."}]
        tiles = [{"libelle": "Course, 4 semaines"}]
        blocks = [{"type": "kpis", "items": tiles}, {"type": "analyse", "points": points}]
        readings.reading_subjects([{"id": "forme", "blocs": blocks}])
        self.assertEqual([tile["teinte"] for tile in tiles], ["rk-c-orange"])
        self.assertEqual([point["ico"] for point in points], ["rk-batterie", "rk-pas", "rk-course"])
        self.assertEqual([points[0]["teinte"], points[2]["teinte"]], ["rk-t3", "rk-c-orange"])

    def test_a_rest_day_sheet_names_the_next_session(self) -> None:
        rest = {"libelle": "Repos", "etat": "repos", "texte": "Prochaine : Full body mercredi."}
        point = health_themes._build_today_session_point(rest)
        self.assertEqual((point["valeur"], point["sous"]), ("Repos", ""))
        self.assertEqual(point["texte"], "Repos. Prochaine : Full body mercredi.")

    def test_a_cardio_session_that_is_not_a_run_keeps_its_own_pictogram(self) -> None:
        def icon(label: str, category: str = "cardio", **extra: object) -> str | None:
            return health_themes._other_sport_icon({"libelle": label, "cat": category, **extra}).get("ico")

        self.assertEqual([icon("Soccer"), icon("Marche 3 km"), icon("Fractionné")], ["ballon", "rk-pas", None])
        self.assertEqual(icon("Fractionné", adapte={"forme": "marche"}), "rk-pas")
        self.assertIsNone(icon("Pull", "muscu"))


if __name__ == "__main__":
    unittest.main()
