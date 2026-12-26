#!/usr/bin/env python3
"""Offline unit and characterization tests for wave 1a health modules.

Covers build/health/recovery.py, build/health/running.py, build/health/easy_hr.py,
build/health/energy.py, and build/health/themes.py.

python3 -I tests/test_health_wave1a.py
"""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr as _date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {
    "sante": {
        "saisies": [],
        "course_objectif": {"distance_km": 10, "allure": "5:00"},
    },
    "sport": {"recuperation": {"base": "2026-10-14"}},
}
_context.DAY_DATA = {"date": "2026-11-24"}
_context.WEB_DATA = {}
_context.TITLES = {"forme": "Forme"}
_context.INCIDENTS = []
_context.date_fr = _date_fr
sys.modules.setdefault("build.context", _context)

from build.health import easy_hr, energy, recovery, running, themes  # noqa: E402


class _FixedDate(datetime.date):
    """`datetime.date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> _FixedDate:
        return cls(2026, 11, 24)


def _morning_pacing_state() -> dict:
    """Build a pacing state with five night markers, one of them waiting for Garmin."""
    pacing_state = {
        "nuit": "complète",
        "cfg": {"plafond_fc": 140, "fenetre_jours": 3, "seuil_charge_min": 20, "seuil_ecran_h": 8},
        "bases": {"nuits": 20},
        "marqueurs": [
            {"cle": "fc_sommeil", "zone": "repos", "ok": True, "valeur": "50 bpm", "base": "50", "note": ""},
            {"cle": "vfc", "zone": "entre", "ok": True, "valeur": "73 ms", "base": "80", "note": ""},
            {"cle": "profond", "zone": "repos", "ok": True, "valeur": "1 h 10", "base": "1 h", "note": ""},
            {"cle": "recharge", "zone": "attente", "ok": True, "valeur": "", "base": "+60", "note": ""},
            {"cle": "stress", "zone": "repos", "ok": True, "valeur": "12", "base": "14", "note": ""},
        ],
        "fenetre": None,
    }
    return pacing_state


def _recovery_index() -> dict:
    """Build a green recovery index of 88."""
    ix = {
        "valeur": 88,
        "brut": 88,
        "n": 4,
        "notes": {"fc_sommeil": 100, "vfc": 50, "profond": 100, "stress": 100},
        "etat": "vert",
        "nom": "Récupéré",
        "conclusion": "Journée normale",
        "plafond": None,
        "zones": {
            "fc_sommeil": "repos",
            "vfc": "entre",
            "profond": "repos",
            "recharge": "attente",
            "stress": "repos",
        },
        "journal": "",
    }
    return ix


class RecoveryTests(unittest.TestCase):
    """Recovery: marker notes, day adaptations, morning check and day conclusion."""

    def test_marker_note_scores_zones_and_interpolations(self) -> None:
        baselines = {"fc_sommeil": 50.0, "vfc": 80.0}
        self.assertEqual(recovery.marker_note("fc_sommeil", {}, baselines, {"zone": "repos"}), 100)
        self.assertEqual(recovery.marker_note("fc_sommeil", {}, baselines, {"zone": "signal"}), 0)
        self.assertIsNone(recovery.marker_note("fc_sommeil", {}, baselines, {"zone": "absent"}))
        # fc_sommeil between 52 (100) and 55 (0): 53.5 -> 50
        self.assertEqual(
            recovery.marker_note("fc_sommeil", {"fc_sommeil": 53.5}, baselines, {"zone": "entre"}),
            50,
        )
        # vfc between 70 (0) and 76 (100): 73 -> 50
        self.assertEqual(
            recovery.marker_note("vfc", {"hrv_nuit": 73}, baselines, {"zone": "entre"}),
            50,
        )
        # recharge without bedtime: sig=50, rest=60 -> 55 -> 50
        self.assertEqual(
            recovery.marker_note("recharge", {"bb_recharge": 55}, baselines, {"zone": "entre"}),
            50,
        )
        # unknown key in 'entre' returns None
        self.assertIsNone(recovery.marker_note("stress", {}, baselines, {"zone": "entre"}))

    def test_day_adaptation_modes(self) -> None:
        """Each running mode of a recovery advice adapts the planned session; no advice changes nothing."""
        self.assertIsNone(recovery.day_adaptation(None, "Séance EF"))
        self.assertIsNone(recovery.day_adaptation({"course": None}, "Séance EF"))

        walking = recovery.day_adaptation(
            {"ton": "rouge", "course": "marche", "texte": "Marche.", "raison": "à ménager"},
            "Séance EF",
        )
        self.assertEqual(walking["valeur"], "Marche")
        self.assertEqual(walking["etat"], "Marche à la place")

        prudent = recovery.day_adaptation(
            {"ton": "ambre", "course": "prudent", "texte": "Prudent.", "raison": "récupération en cours"},
            "Séance EF",
        )
        self.assertEqual(prudent["valeur"], "Marche ou test")
        self.assertEqual(prudent["etat"], "Prudente")

        short = recovery.day_adaptation(
            {"ton": "ambre", "course": "raccourcie", "texte": "Courte.", "raison": "incomplète"},
            "Séance EF",
        )
        self.assertEqual(short["valeur"], "EF raccourcie")
        self.assertEqual(short["etat"], "Raccourcie")

    def test_morning_check_and_day_conclusion_characterization(self) -> None:
        """The morning check and the day conclusion of a recovering morning."""
        pacing_state = _morning_pacing_state()
        with (
            mock.patch("build.pacing.read_pacing_journal", return_value={}),
            mock.patch.object(recovery.datetime, "date", _FixedDate),
        ):
            chk = recovery.morning_check(pacing_state)
        self.assertEqual(chk["etat"], "en_cours")
        self.assertEqual(chk["verdict"], "Récupération en cours")
        self.assertEqual(chk["entre"], ["vfc"])
        self.assertEqual(chk["attente"], ["recharge"])
        self.assertIn("VFC sous tes nuits reposées", chk["texte"])
        self.assertIn("en attente du résumé Garmin : recharge", chk["texte"])

        ix = _recovery_index()
        with mock.patch.object(recovery.datetime, "date", _FixedDate):
            conclusion = recovery.day_conclusion(chk, pacing_state, {}, ix)
        self.assertEqual(conclusion["ton"], "vert")
        self.assertEqual(conclusion["titre"], "Journée normale")
        self.assertIsNone(conclusion["course"])
        self.assertIn("VFC sous tes nuits reposées", conclusion["pourquoi"])
        self.assertIn("la recharge attend le résumé de Garmin", conclusion["pourquoi"])
        self.assertIn("sous 140 bpm", conclusion["texte"])
        self.assertIs(recovery.RECOVERY_DAY["conclusion"], conclusion)

        # No index value fallback with red easy HR
        ix_empty = {"valeur": None, "journal": ""}
        r_red = {
            "etat": "rouge",
            "verdict": "Pas récupéré",
            "base": 142,
            "derniere": {"date": "2026-11-23", "estime": 162},
        }
        with mock.patch.object(recovery.datetime, "date", _FixedDate):
            conclusion_without_index = recovery.day_conclusion(chk, pacing_state, r_red, ix_empty)
        self.assertEqual(conclusion_without_index["ton"], "rouge")
        self.assertEqual(conclusion_without_index["course"], "marche")
        self.assertEqual(conclusion_without_index["titre"], "De la marche à la place")
        self.assertIn("162", conclusion_without_index["texte"])


class RunningTests(unittest.TestCase):
    """Running: pure helpers, weekly index rows, index and records blocks."""

    def test_pure_run_helpers(self) -> None:
        run = {"date": "2026-11-20", "m": 5000, "s": 1800, "s_tot": 2100}
        self.assertEqual(running.total_time(run), 2100)
        self.assertEqual(running.stops_s(run), 300)
        self.assertTrue(running.is_cut_short(run))
        self.assertTrue(running.is_measurable_run(run))
        self.assertAlmostEqual(running.estimated_time(run, 10), 2100 * (2**running.TEN_KM_EXPONENT))
        self.assertEqual(running.monday_of_week("2026-11-24"), "2026-11-23")

        short_run = {"m": 2500, "s": 950, "s_tot": 950}
        self.assertFalse(running.is_measurable_run(short_run))
        self.assertFalse(running.is_cut_short(short_run))

    def test_week_index_row_keeps_wire_key_coupee(self) -> None:
        run = {"date": "2026-11-20", "m": 5000, "s": 1800, "s_tot": 2100, "fc": 140}
        row = running._format_week_index_row("2026-11-16", [run], [run], 1800.0, 150)
        self.assertIn("coupee", row)
        self.assertNotIn("is_cut_short", row)
        self.assertTrue(row["coupee"])

    def test_index_block_and_records_block_characterization(self) -> None:
        """The running index and records blocks built from a run history."""
        sample_runs = [
            {"id": "1", "date": "2026-10-05", "m": 5000, "s": 1700, "s_tot": 1700, "deniv": 20, "fc": 142},
            {"id": "2", "date": "2026-10-12", "m": 10000, "s": 3300, "s_tot": 3300, "deniv": 40, "fc": 140},
            {"id": "3", "date": "2026-11-18", "m": 6000, "s": 2220, "s_tot": 2250, "deniv": 10, "fc": 138},
        ]
        with (
            mock.patch.object(running, "run_history", return_value=sample_runs),
            mock.patch.object(running, "weekly_extras", return_value={"2026-10-05": {"pas": 8500}}),
            mock.patch("build.pacing.pacing_cfg", return_value={"plafond_fc": 140}),
        ):
            idx = running.running_index_block()
        self.assertIsNotNone(idx)
        self.assertEqual(idx["type"], "indice")
        self.assertEqual(idx["prime_mois"], "2026-10")
        self.assertEqual(idx["prime"], "2026-10-12")
        self.assertEqual(idx["dernier"], "2026-11-16")
        self.assertEqual(len(idx["semaines"]), 3)
        self.assertEqual(idx["semaines"][1]["indice"], 100)
        self.assertIn("allure_s", idx["semaines"][1])

        garmin_recs = [
            {"type": "5 km", "valeur": 1500, "date": "2026-10-01"},
            {"type": "10 km", "valeur": 3200, "date": "2026-10-10"},
            {"type": "Plus longue sortie", "valeur": 9500, "date": "2026-10-01", "activite": "Sortie"},
        ]
        sessions = [{"date": "2026-10-20", "efforts": [{"nom": "5K", "s": 1450}]}]
        with (
            mock.patch.object(
                running, "garmin_extra_days", return_value=([], garmin_recs, {"pred_5k_s": 1480, "pred_10k_s": 3100})
            ),
            mock.patch.object(running, "run_history", return_value=sample_runs),
        ):
            recs = running.running_records_block(sessions)
        self.assertIsNotNone(recs)
        by_type = {item["type"]: item for item in recs["items"]}
        self.assertEqual(by_type["5 km"]["source"], "Strava")
        self.assertEqual(by_type["5 km"]["secondes"], 1450)
        self.assertIn("déjà battue", by_type["5 km"]["note"])
        self.assertEqual(by_type["10 km"]["source"], "Garmin")
        self.assertIn("objectif", by_type["10 km"]["note"])
        self.assertEqual(by_type["Plus longue sortie"]["source"], "Strava")
        self.assertEqual(by_type["Plus longue sortie"]["valeur"], "10,0 km")


class EasyHrTests(unittest.TestCase):
    """Easy heart rate: pieces, pace and heart, effort recovery and its block."""

    def test_easy_hr_pieces_and_easy_pace_heart(self) -> None:
        """Easy heart-rate pieces of a run (too fast, too short or averaged) and the easy pace-heart reading."""
        # Fast workout (>50% faster than 6:00/km after 8 min)
        fast_segs = [(500, 300, 320, 165), (800, 120, 400, 145)]
        self.assertEqual(easy_hr.easy_hr_pieces(fast_segs, False), "rapide")

        # Insufficient duration in easy zone (< 5 min)
        short_segs = [(500, 200, 390, 140)]
        self.assertIsNone(easy_hr.easy_hr_pieces(short_segs, False))

        # Valid easy segments weighted average vs median
        easy_segs = [(500, 200, 390, 140), (700, 200, 390, 144)]
        bpm_avg, dur = easy_hr.easy_hr_pieces(easy_segs, False)
        self.assertEqual((bpm_avg, dur), (142.0, 400))
        bpm_med, _ = easy_hr.easy_hr_pieces(easy_segs, True)
        self.assertEqual(bpm_med, 142.0)

        # Short run / no HR / splits / fallback average
        self.assertEqual(easy_hr.easy_pace_heart({"distance_km": 1.5, "duree_min": 10}), {"raison": "courte"})
        self.assertEqual(easy_hr.easy_pace_heart({"distance_km": 5, "duree_min": 32}), {"raison": "sans cœur"})
        split_run = {
            "distance_km": 5,
            "duree_min": 32.5,
            "fc_moy": 141,
            "splits": [
                {"m": 1000, "s": 390, "fc": 135},
                {"m": 1000, "s": 390, "fc": 138},
                {"m": 1000, "s": 390, "fc": 140},
                {"m": 1000, "s": 390, "fc": 142},
            ],
        }
        res = easy_hr.easy_pace_heart(split_run)
        self.assertEqual(res["methode"], "tours")
        self.assertEqual(res["estime"], 140)
        self.assertEqual(res["minutes"], 20)

        avg_run = {"distance_km": 4, "duree_min": 26, "fc_moy": 140}
        self.assertEqual(
            easy_hr.easy_pace_heart(avg_run),
            {"estime": 140, "methode": "moyenne", "minutes": 26},
        )
        self.assertEqual(
            easy_hr.easy_pace_heart({"distance_km": 5, "duree_min": 25, "fc_moy": 165}),
            {"raison": "rapide"},
        )
        self.assertEqual(
            easy_hr.easy_pace_heart({"distance_km": 3, "duree_min": 25, "fc_moy": 130}),
            {"raison": "lente"},
        )

    def test_recovery_effort_and_easy_heart_block(self) -> None:
        """The effort recovery read from the health and Garmin stores, and the easy heart block built from it."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            health_payload = {
                "seances": [
                    {
                        "type": "Course",
                        "date": "2026-10-14",
                        "heure": "09:00",
                        "distance_km": 5.0,
                        "duree_min": 32.5,
                        "fc_moy": 142,
                    },
                    {
                        "type": "Course",
                        "date": "2026-11-20",
                        "heure": "08:30",
                        "distance_km": 5.0,
                        "duree_min": 32.5,
                        "fc_moy": 149,
                    },
                ]
            }
            garmin_payload = {
                "jours": {
                    "2026-11-21": {"min_plafond": 5},
                    "2026-11-22": {"min_plafond": 0},
                }
            }
            (tmp_path / "sante.json").write_text(json.dumps(health_payload), encoding="utf-8")
            (tmp_path / "garmin.json").write_text(json.dumps(garmin_payload), encoding="utf-8")

            with (
                mock.patch.object(easy_hr, "store_path", side_effect=lambda name: tmp_path / name),
                mock.patch.object(easy_hr, "garmin_extra_days", return_value=([], [], {})),
                mock.patch("build.pacing.pacing_cfg", return_value={"plafond_fc": 140, "fenetre_jours": 3}),
                mock.patch("build.pacing.cached_pacing_state", return_value=None),
            ):
                easy_recovery = easy_hr.effort_recovery()
                block = easy_hr.easy_heart_block(easy_recovery)
        self.assertEqual(easy_recovery["base"], 142)
        self.assertEqual(easy_recovery["source"], "date")
        self.assertEqual(easy_recovery["seuils"], [148, 158])
        self.assertEqual(easy_recovery["etat"], "ambre")
        self.assertEqual(easy_recovery["verdict"], "Récupération incomplète")
        self.assertEqual(easy_recovery["recup"], ["2026-11-21", "2026-11-22"])
        self.assertEqual(easy_recovery["recup_depuis"], 2)
        self.assertEqual(block["type"], "coeur_facile")
        self.assertEqual(len(block["regle"]), 3)
        self.assertIn("3 jours d'avant", block["note_indice"])


class EnergyTests(unittest.TestCase):
    """Energy: watchless estimation and monthly spend."""

    def test_estimated_energy_days_watchless_estimation(self) -> None:
        """Days without the watch get an energy estimate from their steps and Strava runs; watched days do not."""
        days = [
            {
                "date": "2026-11-10",
                "energie_kcal": 400,
                "energie_repos_kcal": 2000,
                "pas": 8000,
                "distance_km": 6.0,
                "appareil_pas": "garmin",
            },
            {"date": "2026-11-11", "energie_kcal": None, "pas": 5000, "appareil_pas": "téléphone"},
        ]
        sessions = [
            {
                "id": "s1",
                "date": "2026-11-11",
                "type": "Course",
                "duree_min": 30,
                "distance_km": 4.0,
                "energie_kcal": 300,
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with (
                mock.patch.object(energy, "store_path", side_effect=lambda name: tmp_path / name),
                mock.patch.object(energy, "garmin_extra_days", return_value=([], [], {})),
                mock.patch.object(energy, "kcal_per_session", return_value={"muscu": 300, "cardio": 350}),
                mock.patch.object(energy, "calendar_only_sessions", return_value={}),
            ):
                estimated = energy.estimated_energy_days(days, sessions, ["2026-11-10", "2026-11-11"])
        self.assertNotIn("2026-11-10", estimated)
        self.assertIn("2026-11-11", estimated)
        # 5000 steps - 4 km * (8000/6) = max(0, -333.3) -> 0 extra steps -> 300 kcal
        self.assertEqual(estimated["2026-11-11"]["kcal"], 300)
        self.assertIn("1 course Strava", estimated["2026-11-11"]["base"])
        self.assertIn("5 000 pas", estimated["2026-11-11"]["base"])

    def test_monthly_spend_aggregates_months(self) -> None:
        gj = {
            "2026-10-10": {"energie_kcal": 600, "energie_repos_kcal": 2000},
            "2026-11-10": {"energie_kcal": 800, "energie_repos_kcal": 2000},
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with (
                mock.patch.object(energy, "store_path", side_effect=lambda name: tmp_path / name),
                mock.patch.object(energy, "garmin_extra_days", return_value=([], [], {})),
                mock.patch.object(energy, "kcal_per_session", return_value={"muscu": 300, "cardio": 350}),
                mock.patch.object(energy, "calendar_only_sessions", return_value={}),
                mock.patch.object(energy, "strength_sessions", return_value=[]),
                mock.patch.object(energy.datetime, "date", _FixedDate),
                self.assertLogs("build.health.energy", level="WARNING") as logs,
            ):
                chart = energy.monthly_energy_spend(gj)
        self.assertTrue(any("jours sans montre non estimés" in msg for msg in logs.output))
        self.assertIsNotNone(chart)
        self.assertEqual(chart["type"], "barres_mois")
        self.assertEqual([m["m"] for m in chart["mois"]], ["2026-10", "2026-11"])
        self.assertEqual(chart["mois"][0]["v"], [0, 600])
        self.assertEqual(chart["mois"][1]["v"], [0, 800])
        self.assertEqual(len(chart["series"]), 2)


def _health_theme_to_split() -> dict:
    """Build a Sante theme mixing health, fitness and today's session blocks."""
    health_theme = {
        "id": "sante",
        "titre": "Santé",
        "blocs": [
            {
                "type": "analyse",
                "points": [
                    {"titre": "Sommeil.", "texte": "7 h 30"},
                    {"titre": "Course.", "texte": "20 km"},
                    {"titre": "Allure.", "texte": "5:45/km"},
                ],
            },
            {
                "type": "kpis",
                "items": [
                    {"libelle": "Pas, moyenne 7 jours", "valeur": "9 200"},
                    {"libelle": "Calories actives, 7 jours", "valeur": "620 kcal"},
                    {"libelle": "Course, 4 semaines", "valeur": "42 km"},
                    {"libelle": "Séance du jour", "valeur": "EF 30 min"},
                ],
            },
            {
                "type": "programme",
                "aujourdhui": {
                    "etat": "a_faire",
                    "libelle": "Séance EF",
                    "texte": "Footing calme. Sous 140 bpm.",
                    "cat": "cardio",
                    "adapte": {
                        "ton": "ambre",
                        "forme": "prudent",
                        "valeur": "Marche ou test",
                        "sous": "ou kilomètre test très prudent, 20 min au plus",
                        "texte": "Prudent aujourd'hui.",
                    },
                },
            },
            {
                "type": "deux",
                "blocs": [
                    {"titre": "Progression de ton allure"},
                    {"titre": "Sommeil sur 14 jours"},
                ],
            },
            {"type": "journee", "note": "Données partielles"},
            {"type": "note", "texte": "Note santé."},
        ],
    }
    return health_theme


class ThemesTests(unittest.TestCase):
    """Splitting the Health theme into the Health and Fitness tabs."""

    def test_split_fitness_splits_tabs_and_injects_context(self) -> None:
        self.assertEqual(themes.split_fitness(None), (None, None))
        health_theme = _health_theme_to_split()
        proj = {"distance_km": 10, "temps": "51 min", "allure": "5:06", "ecart_s": 60, "texte": "Projection."}
        slot = {"de": 17, "a": 19, "t": 12, "pluie": 10, "ton": "bon", "texte": "sec et doux"}
        with (
            mock.patch.object(themes, "run_projection", return_value=proj),
            mock.patch.object(themes, "run_slot", return_value=slot),
        ):
            health_tab, fitness_tab = themes.split_fitness(health_theme)

        self.assertEqual(
            health_tab["blocs"][0]["titre"],
            "9 200 pas et 620 kcal actives par jour cette semaine",
        )
        self.assertEqual([p["titre"] for p in health_tab["blocs"][0]["points"]], ["Sommeil."])
        self.assertEqual(health_tab["blocs"][-1]["type"], "note")
        self.assertEqual(health_tab["blocs"][-2]["type"], "journee")

        self.assertEqual(fitness_tab["id"], "forme")
        self.assertEqual(
            fitness_tab["blocs"][1]["titre"],
            "42 km courus en 4 semaines, marche ou kilomètre test prudent aujourd'hui",
        )
        f_pts = fitness_tab["blocs"][1]["points"]
        self.assertEqual(f_pts[0]["titre"], "Aujourd'hui.")
        self.assertEqual(f_pts[0]["ton"], "alerte")
        self.assertEqual(f_pts[0]["teinte"], "rk-sc-cardio")
        self.assertTrue(f_pts[0]["detail"])
        self.assertEqual(f_pts[2]["titre"], "Météo.")
        tiles = [
            item["libelle"] for block in fitness_tab["blocs"] if block["type"] == "kpis" for item in block["items"]
        ]
        self.assertNotIn("Créneau pour courir", tiles, "the weather is said once, in the reading")


if __name__ == "__main__":
    unittest.main()
