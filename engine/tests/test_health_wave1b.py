#!/usr/bin/env python3
"""Offline unit and characterization tests for treatments, workout_cards, sports_betting, and post_run.

python3 -I tests/test_health_wave1b.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr as _date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {
    "papiers": {"racine": ""},
    "sport": {"plan": {}},
    "foot": {"paris": {"actif": True, "seuil_value_pct": 3, "tolerance_pct": -5}},
    "themes": {"titres": {}},
}
_context.DAY_DATA = {"date": "2026-11-24", "genere_a": "2026-11-24T08:00:00", "tuiles": []}
_context.WEB_DATA = {}
_context.TITLES = {}
_context.INCIDENTS = []
_context.date_fr = _date_fr
sys.modules.setdefault("build.context", _context)

from build.health import post_run, sports_betting, treatments, workout_cards  # noqa: E402


class _FixedDate(datetime.date):
    """Deterministic `datetime.date` stand-in for offline tests."""

    fixed_today = datetime.date(2026, 11, 24)

    @classmethod
    def today(cls) -> datetime.date:
        return cls.fixed_today


def _sample_treatments_payload_prescriptions() -> list:
    """Fixture entry `ordonnances` of `_sample_treatments_payload`."""
    return [
        {
            "id": "rx1",
            "prescripteur": "Dr Martin",
            "role": "Médecin traitant",
            "date": "2026-09-01",
            "fin": "2026-12-01",
            "renouvellements": 2,
            "delivrances": ["2026-09-01"],
            "detail": "Renouvelable 2 fois",
        }
    ]


def _sample_treatments_payload_treatments() -> list:
    """Fixture entry `traitements` of `_sample_treatments_payload`."""
    return [
        {
            "id": "med-a",
            "nom": "MedA 10mg",
            "classe": "Classe A",
            "posologie": "1 matin",
            "par_jour": 1,
            "unite": "cp",
            "preparation_j": 2,
            "ordonnance": "rx1",
            "vigilance": "À prendre au repas",
            "stock": {"le": "2026-11-20", "reste": 8, "note": "boîte entamée"},
        },
        {
            "id": "med-b",
            "nom": "MedB 5mg",
            "court": "MedB",
            "classe": "Classe B",
            "posologie": "1 soir",
            "boite_jours": 30,
            "ordonnance": "rx1",
            "stock": {"le": "2026-11-24", "fraction": 0.5},
        },
        {
            "id": "med-c",
            "nom": "MedC",
            "classe": "Classe C",
            "posologie": "si besoin",
            "stock": {"le": "2026-11-24", "reste": 0},
        },
        {
            "id": "med-d",
            "nom": "MedD",
            "classe": "Classe D",
            "posologie": "1 soir",
            "stock": {"fin_estimee": "2026-12-20"},
        },
    ]


def _sample_treatments_payload_reminders() -> list:
    """Fixture entry `rappels` of `_sample_treatments_payload`."""
    return [
        {
            "id": "r1",
            "titre": "Appeler le labo",
            "court": "Labo",
            "sous": "résultats",
            "detail": "Demander le PDF.",
            "a_partir_du": "2026-11-20",
        },
        {
            "id": "r2",
            "titre": "Fait aujourd'hui",
            "a_partir_du": "2026-11-01",
            "fait": "2026-11-24",
        },
    ]


class TreatmentsTests(unittest.TestCase):
    """Treatments state and blocks, from an empty store to a full sample."""

    def test_treatment_blocks_return_none_pair_when_empty(self) -> None:
        self.assertEqual(treatments.treatment_blocks(None), (None, None))

    def _sample_treatments_payload(self) -> dict[str, Any]:
        """Treatments store: prescriptions, treatments, reminders, doctor documents and dossier."""
        return {
            "maj": "2026-11-24",
            "alertes": {"pharmacie_j": 10, "medecin_j": 21},
            "pharmacie": {"nom": "Pharmacie du Parc"},
            "ordonnances": _sample_treatments_payload_prescriptions(),
            "traitements": _sample_treatments_payload_treatments(),
            "rdv_motifs": ["médecin", "neurologue"],
            "documents_medecin": {"bilan-sang": "Bilan sanguin"},
            "rappels": _sample_treatments_payload_reminders(),
            "dossier": {
                "titre": "Dossier médical",
                "sections": [{"titre": "Contexte", "points": ["Point 1"]}],
                "rdv": {"points": ["Question 1"]},
            },
            "reference": "REF-1",
        }

    def _compute_sample_state(self, tmp_path: Path) -> dict[str, Any]:
        """Treatments state read from the sample store, health documents and agenda in `tmp_path`."""
        health_dir = tmp_path / "papiers" / "Santé"
        health_dir.mkdir(parents=True)
        for name in ("ordonnance-nov.pdf", "bilan-sang.pdf", "ignore-me.pdf"):
            (health_dir / name).write_bytes(b"%PDF")
        agenda_payload = {
            "jours": [
                {
                    "date": "2026-11-28",
                    "evenements": [
                        {
                            "titre": "Rendez-vous chez Dr Martin médecin",
                            "heure": "9:30",
                            "lieu": "Cabinet",
                            "trajet_min": 15,
                            "itineraire": "https://maps.example/?daddr=48.11,-1.68",
                        }
                    ],
                }
            ]
        }
        (tmp_path / "traitements.json").write_text(json.dumps(self._sample_treatments_payload()), encoding="utf-8")
        (tmp_path / "agenda.json").write_text(json.dumps(agenda_payload), encoding="utf-8")

        orig_cfg = treatments.CONFIG.copy()
        try:
            treatments.CONFIG["papiers"] = {"racine": str(tmp_path / "papiers")}
            with (
                mock.patch.object(treatments, "store_path", side_effect=lambda name: tmp_path / name),
                mock.patch.object(treatments.datetime, "date", _FixedDate),
            ):
                state = treatments.treatments_state()
        finally:
            treatments.CONFIG.clear()
            treatments.CONFIG.update(orig_cfg)
        self.assertIsNotNone(state)
        assert state is not None
        return state

    def test_state_and_treatment_blocks_end_to_end(self) -> None:
        """The treatments state (stocks, prescriptions, reminders, documents) and its two Pacing blocks."""
        with tempfile.TemporaryDirectory() as tmp:
            state = self._compute_sample_state(Path(tmp))

        self.assertEqual([m["etat"] for m in state["meds"]], ["pharmacie", "ok", "epuise", "ok"])
        self.assertEqual(state["meds"][0]["reste"], 4)
        self.assertEqual(state["meds"][1]["fraction_txt"], "la moitié de la boîte")
        self.assertTrue(state["meds"][1]["estime"])
        self.assertEqual(state["ordonnances"][0]["delivrance_n"], 2)
        self.assertEqual(state["ordonnances"][0]["total"], 3)
        self.assertEqual(state["ordonnances"][0]["delivrances_restantes"], 2)
        self.assertTrue(state["ordonnances"][0]["a_renouveler"])
        self.assertEqual((state["rdv"]["lat"], state["rdv"]["lon"], state["rdv"]["dans"]), (48.11, -1.68, 4))
        self.assertEqual({d["nom"] for d in state["documents"]}, {"Bilan sanguin", "ordonnance-nov"})
        self.assertEqual((len(state["rappels"]), len(state["rappels_faits"])), (1, 1))

        with mock.patch.object(treatments.datetime, "date", _FixedDate):
            treatment_block, dossier_block = treatments.treatment_blocks(state)
        self.assertIsNotNone(treatment_block)
        self.assertIsNotNone(dossier_block)
        assert treatment_block is not None and dossier_block is not None
        self.assertEqual(treatment_block["type"], "pacing_traitements")
        self.assertEqual((treatment_block["tete"]["ton"], treatment_block["tete"]["titre"]), ("rouge", "Au plus vite"))
        self.assertEqual(treatment_block["tete"]["ids"], ["med-a", "med-c"])
        self.assertTrue(any("2 jours de préparation" in t for t in treatment_block["tete"]["texte"]))
        self.assertTrue(any("2e délivrance sur 3" in t for t in treatment_block["tete"]["texte"]))
        self.assertEqual(len(treatment_block["alertes"]), 4)
        self.assertEqual((treatment_block["meds"][0]["court"], treatment_block["meds"][0]["dose"]), ("MedA", "1 matin"))
        self.assertEqual(dossier_block["type"], "pacing_dossier")
        self.assertEqual(dossier_block["rdv"]["points"], ["Question 1"])
        self.assertEqual(len(dossier_block["sections"]), 2)

    def test_pharmacy_visit_is_a_reminder_line(self) -> None:
        """A box to buy is a « Rappels » line naming the short medicines, urgent when one ran out."""
        with tempfile.TemporaryDirectory() as tmp:
            state = self._compute_sample_state(Path(tmp))
        for med in state["meds"]:
            med["court"] = med.get("court") or med["nom"].split(" ")[0]
        tile = treatments.pharmacy_reminder_tile(state)
        assert tile is not None
        self.assertEqual(
            (tile["rubrique"], tile["titre"], tile["priorite"], tile["theme"]),
            ("Pharmacie", "Pharmacie au plus vite", "haute", "pacing"),
        )
        self.assertEqual(tile["motif"], " · ".join(state["meds"][i]["court"] for i in (0, 2)))
        self.assertNotIn("ref", tile)

    def test_no_pharmacy_line_when_stocks_are_fine(self) -> None:
        """Nothing to buy, no « Rappels » line."""
        with tempfile.TemporaryDirectory() as tmp:
            state = self._compute_sample_state(Path(tmp))
        for med in state["meds"]:
            med["etat"] = "ok"
        self.assertIsNone(treatments.pharmacy_reminder_tile(state))


def _exercises_payload() -> dict:
    """Build the exercises store with one rowing entry."""
    exercises_payload = {
        "exercices": {
            "rowing": {
                "images": ["row.png"],
                "sources": ["src"],
                "muscles": ["Dos"],
                "muscles_secondaires": ["Biceps"],
                "cles": ["dos"],
                "cles_secondaires": ["biceps", "dos"],
                "materiel": "Haltères",
            }
        }
    }
    return exercises_payload


def _upper_body_and_run_sessions() -> list[dict]:
    """Build one strength session and one easy run."""
    sessions = [
        {"date": "2026-11-23", "heure": "18:00", "type": "Musculation", "duree_min": 45, "nom": "Haut"},
        {
            "date": "2026-11-18",
            "heure": "12:00",
            "type": "Course",
            "duree_min": 31,
            "distance_km": 5.0,
            "fc_moy": 138,
            "nom": "EF",
        },
    ]
    return sessions


class WorkoutCardsTests(unittest.TestCase):
    """Workout cards: plan helpers, the 10 km plan, session plans and sheets."""

    def _sample_prog(self) -> dict[str, Any]:
        """Workout programme: weekly plan, rotation, rhythm, sessions and a running plan week by week."""
        return {
            "plan_depuis": "2026-11-01",
            "plan": {"0": "Haut du corps", "2": "Footing", "4": "Bas du corps", "6": "Sortie longue"},
            "rotation": {"muscu": ["Haut du corps", "Bas du corps"], "course": ["Footing"]},
            "rythme": {"muscu_par_semaine": 2, "course_par_semaine": 1},
            "jours": {"muscu": [0, 3], "course": [5]},
            "seances": [
                {
                    "nom": "Haut du corps",
                    "cat": "muscu",
                    "exercices": [{"nom": "Rowing", "ref": "rowing"}],
                },
                {"nom": "Bas du corps", "cat": "muscu", "exercices": []},
                {"nom": "Footing", "cat": "cardio", "exercices": [{"groupe": "Allure", "nom": "6:00 à 6:15"}]},
                {"nom": "Sortie longue", "cat": "cardio", "exercices": []},
            ],
            "plan_course": {
                "depuis": "2026-11-16",
                "par_semaine": 2,
                "noms": {"ef": "Endurance", "seuil": "Seuil", "sl": "Longue"},
                "couleurs": {"ef": "rk-sc-cardio"},
                "semaines": [
                    [
                        {
                            "type": "ef",
                            "titre": "40 min facile",
                            "allure": "6:00 à 6:15 (aisance)",
                            "recup": "1 min",
                            "but": "base",
                            "segments": [
                                {"t": "echauffement", "min": 10},
                                {"t": "bloc", "km": 2},
                                {"t": "pause", "min": 1.5},
                                {"t": "calme", "min": 5},
                            ],
                        },
                        {"type": "seuil", "titre": "2x10 min", "allure": "5:10 à 5:20"},
                        {"type": "ef2", "titre": "Facultative", "facultative": True},
                        {"type": "sl", "titre": "1h facile"},
                    ],
                    [
                        {"type": "ef", "titre": "45 min facile"},
                        {"type": "seuil", "titre": "3x8 min"},
                        {"type": "ef2", "titre": "Facultative", "facultative": True},
                        {"type": "sl", "titre": "1h10 facile"},
                    ],
                ],
            },
        }

    def test_plan_helpers_and_10km_plan(self) -> None:
        """The fixed plan, the running-plan week of a date and its sessions."""
        prog = self._sample_prog()
        expected_fixed = {0: "Haut du corps", 2: "Footing", 4: "Bas du corps", 6: "Sortie longue"}
        self.assertEqual(workout_cards.fixed_plan(prog), expected_fixed)
        self.assertIsNone(workout_cards.run_plan_week(prog, datetime.date(2026, 11, 15)))
        self.assertEqual(workout_cards.run_plan_week(prog, datetime.date(2026, 11, 18)), 0)
        self.assertEqual(workout_cards.run_plan_week(prog, datetime.date(2026, 11, 24)), 1)
        wk0 = [s["type"] for s in workout_cards.run_plan_sessions(prog, datetime.date(2026, 11, 18))]
        wk1 = [s["type"] for s in workout_cards.run_plan_sessions(prog, datetime.date(2026, 11, 24))]
        self.assertEqual(wk0, ["ef", "seuil"])
        self.assertEqual(wk1, ["ef", "sl"])

        week_plan = workout_cards.weekly_run_plan(prog, datetime.date(2026, 11, 24))
        self.assertEqual(week_plan[2], "Endurance")
        self.assertEqual(week_plan[6], "Longue")

        old_plan = workout_cards.weekly_run_plan(prog, datetime.date(2026, 10, 10))
        self.assertIn(0, old_plan)
        self.assertIn(5, old_plan)

        merged = workout_cards.with_run_plan(prog, datetime.date(2026, 11, 18))
        endurance = next(s for s in merged["seances"] if s["nom"] == "Endurance")
        self.assertEqual(endurance["periode"], "plan 10 km, semaine 1 sur 2")
        self.assertEqual(len(endurance["exercices"]), 4)

    def test_session_plan_and_session_sheets_with_error_logging(self) -> None:
        """Session timelines and sheets are built, and a failing timeline is logged as a warning."""
        prog = workout_cards.with_run_plan(self._sample_prog(), datetime.date(2026, 11, 18))
        endurance = next(s for s in prog["seances"] if s["nom"] == "Endurance")
        with mock.patch("build.pacing.pacing_cfg", return_value={"plafond_fc": 140, "seuil_charge_min": 10}):
            timeline = workout_cards.session_plan(
                endurance,
                [{"allure_s": 360, "fc": 138}, {"allure_s": 380, "fc": 142}],
                [300, 320],
            )
        self.assertIsNotNone(timeline)
        assert timeline is not None
        self.assertEqual(timeline["nom"], "40 min facile")
        self.assertEqual(timeline["segments"][2]["label"], "1\u00a0min\u00a030")
        self.assertTrue(timeline["chargee"])
        self.assertEqual(timeline["au_dessus_min"], 11)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            exercises_payload = _exercises_payload()
            (tmp_path / "exercices.json").write_text(json.dumps(exercises_payload), encoding="utf-8")
            sessions = _upper_body_and_run_sessions()
            with (
                mock.patch.object(workout_cards, "store_path", side_effect=lambda name: tmp_path / name),
                mock.patch.object(workout_cards, "garmin_extra_days", return_value=([], [], {})),
                mock.patch.object(
                    workout_cards, "garmin_fitness_days", return_value={"zones_fc": [100, 120, 140, 160]}
                ),
                mock.patch("build.pacing.pacing_cfg", return_value={"plafond_fc": 140, "seuil_charge_min": 30}),
            ):
                cards, recent = workout_cards.session_sheets(
                    prog,
                    sessions,
                    lambda t: "muscu" if t == "Musculation" else "cardio",
                    datetime.date(2026, 11, 24),
                )
            with (
                mock.patch.object(workout_cards, "store_path", side_effect=lambda name: tmp_path / name),
                mock.patch.object(workout_cards, "garmin_extra_days", return_value=([], [], {})),
                mock.patch.object(workout_cards, "session_plan", side_effect=ValueError("bad cfg")),
                self.assertLogs(workout_cards.logger, level="WARNING") as logs,
            ):
                workout_cards.session_sheets(
                    prog,
                    sessions,
                    lambda t: "muscu" if t == "Musculation" else "cardio",
                    datetime.date(2026, 11, 24),
                )
            self.assertTrue(any("déroulé de séance non calculé" in msg for msg in logs.output))

        self.assertEqual(len(recent), 1)
        upper_body = next(c for c in cards if c["nom"] == "Haut du corps")
        self.assertEqual(upper_body["muscles"], {"principaux": ["dos"], "secondaires": ["biceps"]})
        self.assertEqual(upper_body["materiel"], ["Haltères"])
        self.assertEqual(upper_body["duree_type"], 45)
        self.assertEqual(upper_body["derniere"]["date"], "2026-11-23")
        ef_card = next(c for c in cards if c["nom"] == "Endurance")
        self.assertEqual(ef_card["dans_zone"], 1)
        self.assertEqual(ef_card["zones_fc"], [100, 120, 140, 160])


def _betting_store() -> dict:
    """Build the betting store with one followed match and one value proposal."""
    paris_payload = {
        "date": "2026-11-24",
        "niveau": "soir",
        "releve_a": "2026-11-24T11:30:00",
        "matchs": [
            {
                "cle": "m1",
                "dom": "Rennes",
                "ext": "Olympique Lyonnais",
                "jour": "2026-11-24",
                "debut": "20:45",
                "suivie": True,
                "cotes": {"betclic": {"1N2": {"1": 2.3}}, "winamax": {"1N2": {"1": 2.2}}},
            }
        ],
        "propositions": [
            {
                "cle_match": "m1",
                "titre": "Rennes - Lyon : Victoire Rennes",
                "etiquette": "Value",
                "cote": 2.3,
                "operateur": "betclic",
                "marche": "1N2",
                "issue": "1",
                "cote_juste": 2.1,
                "ecart": 0.095,
                "p": 0.476,
                "puces": ["Confiance moyenne"],
                "calcul": ["Source : Pinnacle"],
                "phrase_match": "Match serré.",
                "a_verifier": "Vérifier la météo.",
                "parties": [
                    ["Pourquoi", "Cote au-dessus."],
                    ["Ce qui l'invaliderait", "Blessure tardive."],
                ],
                "source": "Betclic",
                "date": "2026-11-24",
                "lien": "https://example.test/bet",
            }
        ],
    }
    return paris_payload


def _official_lineups_store() -> dict:
    """Build the lineups store with an official eleven for both sides."""
    lineups_payload = {
        "match": {
            "coup_envoi": "2026-11-24T20:45:00",
            "domicile": {"id": "169", "nom": "Stade Rennais"},
            "exterieur": {"id": "200", "nom": "Olympique Lyonnais"},
        },
        "officielle": {
            "releve_a": "2026-11-24T19:45:00",
            "domicile": {"systeme": "4-3-3", "joueurs": [{"presse": "1 Samba"}]},
            "exterieur": {"systeme": "4-2-3-1", "joueurs": ["1 Perri"]},
        },
    }
    return lineups_payload


def _probable_lineups_store() -> dict:
    """Build the lineups store with a probable eleven, the club squad and one article."""
    lineups_payload = {
        "match": {
            "coup_envoi": "2026-11-24T20:45:00",
            "domicile": {"id": "169", "nom": "Stade Rennais"},
            "exterieur": {"id": "200", "nom": "Olympique Lyonnais"},
        },
        "groupe": {"publie": "2026-11-24T10:30:00"},
        "probable": {
            "source": "Rue des joueurs",
            "releve_a": "2026-11-24T12:00:00",
            "lien": "https://example.test/rdj",
            "controle_groupe": True,
            "domicile": {
                "systeme": "4-3-3",
                "joueurs": ["1 Samba", *(f"{n} Joueur" for n in range(2, 12))],
                "absents": ["Truffer"],
                "note": "Ras",
            },
            "exterieur": {
                "systeme": "4-2-3-1",
                "joueurs": ["1 Perri", *(f"{n} Joueur" for n in range(2, 12))],
                "absents": [],
            },
        },
        "articles": [
            {
                "titre": "Avant-match",
                "lien": "https://example.test/art",
                "source": "OF",
                "date": "2026-11-24T09:15:00",
                "resume": "Court résumé",
            }
        ],
    }
    return lineups_payload


def _pre_match_theme() -> dict[str, Any]:
    """Build the football theme whose match card and analysis wait for lineups."""
    theme: dict[str, Any] = {
        "resume": "Match important. Aucun onze connu pour l'instant.",
        "blocs": [
            {"type": "match", "date": "2026-11-24", "domicile": "Rennes", "exterieur": "Lyon"},
            {
                "type": "analyse",
                "titre": "Avant-match, sans compos ni arbitre",
                "points": [
                    {"titre": "Enjeu", "texte": "Gros match."},
                    {"titre": "Compo", "texte": "Les onzes pas encore connus."},
                ],
            },
        ],
    }
    return theme


class SportsBettingTests(unittest.TestCase):
    """Lineups and betting blocks inserted into the pre-match theme."""

    def test_apply_lineups_places_them_and_drops_the_awaited_mention(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            lineups_payload = _probable_lineups_store()
            (tmp_path / "compos.json").write_text(json.dumps(lineups_payload), encoding="utf-8")

            theme = _pre_match_theme()
            orig_day = dict(sports_betting.DAY_DATA)
            try:
                sports_betting.DAY_DATA.clear()
                sports_betting.DAY_DATA.update(
                    {
                        "date": "2026-11-24",
                        "genere_a": "2026-11-24T08:00:00",
                        "tuiles": [{"theme": "foot", "motif": "Match ce soir ; compos attendues."}],
                    }
                )
                with mock.patch.object(sports_betting, "store_path", side_effect=lambda name: tmp_path / name):
                    sports_betting.apply_lineups(theme)
                tile_motif = sports_betting.DAY_DATA["tuiles"][0]["motif"]
            finally:
                sports_betting.DAY_DATA.clear()
                sports_betting.DAY_DATA.update(orig_day)

            lineup = theme["blocs"][0]["compos"]
            self.assertEqual(lineup["fiabilite"], "probable")
            self.assertIn("groupe officiel du club", lineup["source"])
            self.assertEqual(lineup["domicile"]["systeme"], "4-3-3")
            self.assertEqual(lineup["liens"][0]["date"], "9\u00a0h\u00a015")
            self.assertEqual(theme["resume"], "Match important.")
            self.assertEqual(theme["blocs"][1]["titre"], "Avant-match")
            self.assertEqual(len(theme["blocs"][1]["points"]), 1)
            self.assertEqual(tile_motif, "Match ce soir.")

    def test_betting_block_value_and_lineup_insertion(self) -> None:
        """The betting block keeps its values and gets the official lineups inserted."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            paris_payload = _betting_store()
            lineups_payload = _official_lineups_store()
            (tmp_path / "paris.json").write_text(json.dumps(paris_payload), encoding="utf-8")
            (tmp_path / "compos.json").write_text(json.dumps(lineups_payload), encoding="utf-8")

            orig_day = dict(sports_betting.DAY_DATA)
            try:
                sports_betting.DAY_DATA.clear()
                sports_betting.DAY_DATA.update(
                    {
                        "date": "2026-11-24",
                        "paris_lecture": {
                            "m1": {
                                "resume": "Rennes en forme.",
                                "analyse": "Bonne dynamique à domicile.",
                                "a_verifier": "L'état de la pelouse",
                                "sources": "L'Équipe",
                            }
                        },
                    }
                )
                with mock.patch.object(sports_betting, "store_path", side_effect=lambda name: tmp_path / name):
                    block = sports_betting.betting_block("2026-11-24")
            finally:
                sports_betting.DAY_DATA.clear()
                sports_betting.DAY_DATA.update(orig_day)

            self.assertIsNotNone(block)
            assert block is not None
            self.assertEqual(block["titre"], "Paris du soir")
            self.assertEqual(block["tete"]["titre"], "1 cote favorable ce soir")
            self.assertEqual(block["tete"]["ton"], "bon")
            item = block["items"][0]
            self.assertEqual(item["etiquette"], "Cote favorable")
            self.assertEqual(item["autres"], [["Winamax", 2.2]])
            self.assertEqual(item["reference"], "Pinnacle")
            self.assertIn("**Compositions.** Onze officiels", item["analyse"])
            self.assertIn("**Lecture foot.** Bonne dynamique à domicile.", item["analyse"])
            self.assertEqual(item["a_verifier"], "À vérifier : L'état de la pelouse.")


class PostRunTests(unittest.TestCase):
    """Post-run reading and recovery block against a fake pacing module."""

    def _fake_pacing_module(self) -> types.SimpleNamespace:
        """Pacing module stand-in with fixed settings, stages, journal and night markers."""
        cfg = {
            "plafond_fc": 140,
            "palier": "1",
            "seuil_charge_min": 30,
            "seuil_ecran_h": 7,
            "fenetre_jours": 2,
        }
        stages = {
            "1": {
                "nom": "Palier 1 · Stabiliser",
                "chargees_max": 0,
                "semaine": [{"cat": "course", "comment": "Sous le seuil."}],
                "a_eviter": "Aucune journée chargée.",
            }
        }
        pacing_state = {
            "cfg": cfg,
            "jours": [
                {"date": "2026-11-18", "min_plafond": 35, "lourd": True, "risque": False},
                {"date": "2026-11-21", "min_plafond": 5, "lourd": False, "risque": False},
                {
                    "date": "2026-11-22",
                    "min_plafond": 36,
                    "lourd": True,
                    "risque": True,
                    "fenetre_depuis": "2026-11-21",
                },
            ],
        }
        journal = {
            "2026-11-19": {"fatigue": 2, "mpe": True},
            "2026-11-23": {"fatigue": 0, "mpe": False},
            "2026-11-24": {"fatigue": 0, "mpe": False},
            "2026-11-25": {"fatigue": 0, "mpe": False},
        }
        return types.SimpleNamespace(
            PACING_STAGES=stages,
            PACING_SYMPTOMS=[("fatigue", "Fatigue")],
            CALCULATED_NIGHT_STATES={"complete"},
            refresh_pacing_state=lambda: pacing_state,
            cached_pacing_state=lambda: pacing_state,
            read_pacing_journal=lambda: journal,
            day_in_sentence=lambda d: f"le {d}",
            relative_day_label=lambda d, short=False: f"jour {d}",
            until_wake_label=lambda d: f"jusqu'au {d}",
            classify_night=lambda g: "complete" if g else "absente",
            night_baselines=lambda gj, d: {"vfc": 70, "fc_repos": 52, "fc_semaine": 51},
            morning_markers=lambda g, base_fc, night_base: (
                [
                    {"cle": "fc", "valeur": "50 bpm", "ok": True},
                    {"cle": "vfc", "valeur": "75 ms", "ok": True},
                    {"cle": "sommeil", "valeur": "7h30", "ok": True},
                    {"cle": "bb", "valeur": "70", "ok": True},
                ]
                if g
                else []
            ),
        )

    def test_run_reading_heavy_run_with_fast_start_ref_and_pem_history(self) -> None:
        fake_pacing = self._fake_pacing_module()
        run_block = {
            "date": "2026-11-22",
            "allure_s": 360,
            "fc_moy": 152,
            "te_libelle": "Tempo",
            "zones_fc_s": [120, 600, 1200, 900, 180],
        }
        sessions = [
            {"date": "2026-11-18", "type": "Course", "distance_km": 5.0, "duree_min": 30.0, "fc_moy": 142},
            {
                "date": "2026-11-22",
                "type": "Course",
                "distance_km": 5.0,
                "duree_min": 30.0,
                "duree_totale_min": 32.0,
                "fc_moy": 152,
                "splits": [
                    {"m": 1000, "s": 340, "fc": 145},
                    {"m": 1000, "s": 345, "fc": 148},
                    {"m": 1000, "s": 370, "fc": 154},
                    {"m": 1000, "s": 375, "fc": 156},
                ],
            },
        ]
        with (
            mock.patch.dict(sys.modules, {"build.pacing": fake_pacing}),
            mock.patch.object(post_run, "garmin_fitness_days", return_value={"zones_fc": [100, 120, 140, 155, 170]}),
            mock.patch.object(post_run, "read_program", side_effect=OSError("no prog")),
        ):
            result = post_run.run_reading(run_block, sessions)

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["type"], "sortie_lecture")
        self.assertEqual(result["titre"], "Trop fort pour ton palier\u00a0: 36 min au-dessus de 140 bpm")
        by_title = {pt["titre"]: pt for pt in result["points"]}
        self.assertEqual(by_title["Effort."]["ton"], "mauvais")
        self.assertIn("en pleine fenêtre post-effort", by_title["Effort."]["sous"])
        self.assertEqual(by_title["Allure."]["ton"], "alerte")
        self.assertIn("parti trop vite", by_title["Allure."]["sous"])
        self.assertEqual(by_title["Cœur."]["ton"], "alerte")
        self.assertEqual(by_title["Cœur."]["valeur"], "+10 bpm")
        self.assertEqual(by_title["Tolérance."]["ton"], "mauvais")
        self.assertEqual(by_title["Tolérance."]["valeur"], "1 sur 1")

    def test_run_reading_easy_run_with_cardiac_drift(self) -> None:
        fake_pacing = self._fake_pacing_module()
        fake_pacing.cached_pacing_state()["jours"].append(
            {"date": "2026-11-24", "min_plafond": 4, "lourd": False, "risque": False}
        )
        run_block = {"date": "2026-11-24", "allure_s": 380, "fc_moy": 135, "zones_fc_s": [300, 1200, 240, 0, 0]}
        sessions = [
            {
                "date": "2026-11-24",
                "type": "Course",
                "distance_km": 6.0,
                "duree_min": 38.0,
                "fc_moy": 135,
                "splits": [
                    {"m": 1000, "s": 380, "fc": 125},
                    {"m": 1000, "s": 380, "fc": 130},
                    {"m": 1000, "s": 380, "fc": 132},
                    {"m": 1000, "s": 380, "fc": 140},
                    {"m": 1000, "s": 380, "fc": 144},
                ],
            }
        ]
        with (
            mock.patch.dict(sys.modules, {"build.pacing": fake_pacing}),
            mock.patch.object(post_run, "garmin_fitness_days", return_value={"zones_fc": [100, 120, 140, 155, 170]}),
            mock.patch.object(post_run, "read_program", side_effect=OSError("no prog")),
        ):
            result = post_run.run_reading(run_block, sessions)

        self.assertIsNotNone(result)
        assert result is not None
        by_title = {pt["titre"]: pt for pt in result["points"]}
        self.assertEqual(result["titre"], "Dans ta marge\u00a0: 4 min au-dessus de 140 bpm")
        self.assertEqual(by_title["Allure."]["ton"], "bon")
        self.assertEqual(by_title["Cœur."]["ton"], "alerte")
        self.assertTrue(by_title["Cœur."]["valeur"].endswith(" %"))
        self.assertEqual(by_title["Tolérance."]["ton"], "info")

    def test_recovery_block_completed_good_and_too_old(self) -> None:
        fake_pacing = self._fake_pacing_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            days_data = {}
            base_day = datetime.date(2026, 11, 22)
            for offset in range(-14, 4):
                day_iso = (base_day + datetime.timedelta(days=offset)).isoformat()
                days_data[day_iso] = {
                    "fc_repos": 50,
                    "hrv_nuit": 75,
                    "hrv_bas": 65,
                    "hrv_semaine": 72,
                    "sommeil_h": 7.5,
                    "body_battery_max": 70,
                    "min_plafond": 10 if offset != 0 else 36,
                    "lever": "07:00",
                }
            (tmp_path / "garmin.json").write_text(json.dumps({"jours": days_data}), encoding="utf-8")

            class _LaterDate(_FixedDate):
                """Frozen date one day later than `_FixedDate`."""

                fixed_today = datetime.date(2026, 11, 25)

            with (
                mock.patch.dict(sys.modules, {"build.pacing": fake_pacing}),
                mock.patch.object(post_run, "store_path", side_effect=lambda name: tmp_path / name),
                mock.patch.object(post_run.datetime, "date", _LaterDate),
                mock.patch.object(
                    post_run,
                    "recovery_day_index",
                    return_value={"valeur": 85, "etat": "vert", "nuit": "complete", "plafond": None},
                ),
            ):
                block = post_run.recovery_block("2026-11-22")
                too_old = post_run.recovery_block("2026-11-10")

        self.assertIsNone(too_old)
        self.assertIsNotNone(block)
        assert block is not None
        self.assertEqual(block["type"], "pacing_recup")
        self.assertEqual(block["etat"], "vert")
        self.assertEqual(block["verdict"], "Bonne récupération")
        self.assertEqual(len(block["jours"]), 4)
        self.assertEqual(len(block["lignes"]), 7)
        self.assertEqual(block["fenetre_jours"], 2)


if __name__ == "__main__":
    unittest.main()
