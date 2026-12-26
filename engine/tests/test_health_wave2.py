#!/usr/bin/env python3
"""Offline unit and characterization tests for wave 2 health modules.

Covers build/health/garmin_enrich.py, build/health/sports_agenda.py,
build/health/theme_health.py, and build/health/workouts.py.

python3 -I tests/test_health_wave2.py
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
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr as _date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {
    "sante": {"saisies": [], "course_objectif": {"distance_km": 10, "allure": "5:00"}},
    "sport": {
        "soccer": ["soccer", "foot", "football", "futsal", "five"],
        "agenda": {"calendriers": ["perso@example.com"]},
    },
    "foot": {
        "equipes": ["Stade Rennais"],
        "stades": {"Roazhon Park": {"lat": 48.107, "lon": -1.712}},
    },
}
_context.DAY_DATA = {"date": "2026-11-24", "themes": [], "tuiles": []}
_context.WEB_DATA = {"tv": {"jours": []}}
_context.TITLES = {"sante": "Santé", "forme": "Forme"}
_context.INCIDENTS = []
_context.date_fr = _date_fr
sys.modules.setdefault("build.context", _context)

from build.health import (  # noqa: E402
    garmin_enrich,
    health_extras,
    health_window,
    sports_agenda,
    theme_health,
    workouts,
)


class _FixedDate(datetime.date):
    """`datetime.date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> _FixedDate:
        return cls(2026, 11, 24)


class _FixedDateTime(datetime.datetime):
    """`datetime.datetime` whose `now()` is the frozen test moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> _FixedDateTime:
        base = cls(2026, 11, 24, 10, 0, tzinfo=datetime.UTC)
        return base.astimezone(tz) if tz else base.replace(tzinfo=None)


def _themes_to_enrich() -> tuple[dict, dict]:
    """Build the Sante theme and the Forme tab that Garmin enrichment edits in place."""
    health_theme = {
        "blocs": [
            {"type": "kpis", "items": []},
            {"type": "barres", "titre": "Calories brûlées par jour"},
        ]
    }
    fitness = {
        "blocs": [
            {"type": "analyse", "points": [{"titre": "A"}, {"titre": "B"}, {"titre": "C"}, {"titre": "D"}]},
            {"type": "deux", "blocs": [{"type": "barres", "titre": "Orphan"}]},
            {"type": "note", "texte": "Fin"},
        ]
    }
    return health_theme, fitness


def _garmin_payload(days: dict) -> dict:
    """Wrap the daily readings with fitness figures and one activity."""
    garmin_payload = {
        "jours": days,
        "forme": {
            "vo2max": 52.4,
            "age_physique": 26,
            "age": 31,
            "age_atteignable": 24,
            "pred_10k_s": 2580,
            "pred_5k_s": 1220,
            "pred_semi_s": 5580,
            "pred_marathon_s": 12000,
        },
        "activites": [{"debut": "2026-11-20T08:00", "vo2max": 52.0}],
    }
    return garmin_payload


def _garmin_days(ref: datetime.date) -> dict:
    """Build 14 identical Garmin days ending at ref plus three older weeks of intensity minutes."""
    days = {}
    for offset in range(14):
        d_iso = (ref - datetime.timedelta(days=offset)).isoformat()
        days[d_iso] = {
            "body_battery_actuel": 72,
            "body_battery_min": 28,
            "body_battery_max": 85,
            "hrv_nuit": 64,
            "hrv_bas": 55,
            "hrv_haut": 75,
            "hrv_statut": "BALANCED",
            "stress_moyen": 30,
            "spo2_moy": 97.0,
            "spo2_min": 93,
            "resp_sommeil": 14.0,
            "sommeil_h": 7.5,
            "sommeil_profond_h": 1.5,
            "sommeil_rem_h": 1.8,
            "sommeil_leger_h": 4.2,
            "score_sommeil": 82,
            "coucher": "23:15",
            "lever": "06:45",
            "minutes_intenses": 25,
            "besoin_sommeil_min": 480,
            "bb_recharge": 62,
            "bb_depense": 48,
            "bb_courbe": [["08:00", 82], ["12:00", 72]],
            "stress_heures": [["08:00", 20], ["09:00", 35]],
        }
    # Extra older weeks so weekly intensity chart reaches >= 3 weeks.
    for wk in (2, 3, 4):
        d_iso = (ref - datetime.timedelta(weeks=wk)).isoformat()
        days[d_iso] = {"minutes_intenses": 60}
    return days


class GarminEnrichTests(unittest.TestCase):
    """Garmin enrichment: formatters, bedtime regularity, the whole enrichment and an energy failure."""

    def test_pure_formatters_and_points(self) -> None:
        """Sleep, duration and bedtime formatters, and the Body Battery and other Garmin points."""
        self.assertEqual(garmin_enrich._fmt_hours_min(7.5), "7\u00a0h\u00a030")
        self.assertEqual(garmin_enrich._fmt_duration_sec(None), None)
        self.assertEqual(garmin_enrich._fmt_duration_sec(2730), "45\u00a0min\u00a030")
        self.assertEqual(garmin_enrich._fmt_duration_sec(5400), "1\u00a0h\u00a030")
        self.assertEqual(garmin_enrich._bedtime_to_minutes("23:30"), 1410)
        self.assertEqual(garmin_enrich._bedtime_to_minutes("00:30"), 1470)
        self.assertEqual(garmin_enrich._format_bedtime_minutes(1470), "0\u00a0h\u00a030")

        low_bb = garmin_enrich._body_battery_point(
            {"body_battery_actuel": 25, "body_battery_min": 15, "body_battery_max": 60}
        )
        assert low_bb is not None
        self.assertEqual(low_bb["ton"], "alerte")
        self.assertIn("réserve basse", low_bb["texte"])

        hrv_low = garmin_enrich._hrv_point({"hrv_nuit": 48, "hrv_bas": 55, "hrv_haut": 75, "hrv_statut": "NONE"})
        assert hrv_low is not None
        self.assertEqual(hrv_low["ton"], "alerte")
        self.assertIn("construit encore ta référence", hrv_low["texte"])

        stress = garmin_enrich._stress_point({"stress_moyen": 22})
        assert stress is not None
        self.assertEqual(stress["ton"], "info")
        self.assertEqual(stress["sous"], "moyenne du jour : calme")

        resp = garmin_enrich._night_respiration_point({"spo2_moy": 96.4, "spo2_min": 92, "resp_sommeil": 14.6})
        assert resp is not None
        self.assertEqual(
            resp["texte"],
            "Oxygène sanguin moyen 96 %, minimum 92 % ; respiration 15 par minute pendant le sommeil.",
        )

    def test_bedtime_regularity_trimming_and_spread(self) -> None:
        win14 = [f"2026-11-{d:02d}" for d in range(11, 25)]
        days = {
            win14[i]: {"coucher": t}
            for i, t in enumerate(["22:00", "23:10", "23:20", "23:30", "23:40", "23:50", "01:30"])
        }
        pt = garmin_enrich._bedtime_regularity_point(days, win14)
        assert pt is not None
        self.assertEqual(pt["ton"], "bon")
        self.assertEqual(pt["valeur"], "23\u00a0h\u00a010 à 23\u00a0h\u00a050")
        self.assertIn("horaires réguliers.", pt["texte"])

    def test_enrich_garmin_end_to_end_and_chart_mirroring(self) -> None:
        """The whole Garmin enrichment of the Health and Fitness themes, the monthly chart mirrored."""
        ref = datetime.date(2026, 11, 24)
        days = _garmin_days(ref)

        garmin_payload = _garmin_payload(days)

        health_theme, fitness = _themes_to_enrich()
        monthly_block = {"type": "barres", "titre": "Dépense d'activité moyenne par mois"}

        with tempfile.TemporaryDirectory() as tmp:
            garmin_file = Path(tmp) / "garmin.json"
            garmin_file.write_text(json.dumps(garmin_payload), encoding="utf-8")
            with (
                mock.patch.object(garmin_enrich, "store_path", return_value=garmin_file),
                mock.patch.object(garmin_enrich.datetime, "date", _FixedDate),
                mock.patch.object(garmin_enrich, "monthly_energy_spend", return_value=monthly_block),
                mock.patch.object(garmin_enrich.health_recovery, "RECOVERY_DAY", None),
            ):
                garmin_enrich.enrich_garmin(health_theme, fitness)

        # Santé received recovery analysis block right after KPIs.
        self.assertEqual(health_theme["blocs"][1]["type"], "analyse")
        self.assertEqual(health_theme["blocs"][1]["sur_titre"], "Récupération")
        self.assertEqual(len(health_theme["blocs"][1]["points"]), 4)
        # Forme received fitness KPIs after analyse, prepended Garmin recovery point (capped at 4),
        # paired orphan chart with Calories, and paired Minutes intensives + monthly energy before note.
        self.assertEqual(fitness["blocs"][0]["points"][0]["titre"], "Récupération.")
        self.assertEqual(len(fitness["blocs"][0]["points"]), 4)
        self.assertEqual(fitness["blocs"][1]["titre"], "Forme physique")
        self.assertEqual(len(fitness["blocs"][2]["blocs"]), 2)
        self.assertEqual(fitness["blocs"][2]["blocs"][1]["titre"], "Calories brûlées par jour")
        self.assertEqual(fitness["blocs"][-2]["type"], "deux")
        self.assertEqual(fitness["blocs"][-1]["type"], "note")

    def test_monthly_energy_failure_logs_warning(self) -> None:
        with (
            mock.patch.object(garmin_enrich, "monthly_energy_spend", side_effect=ValueError("bad data")),
            self.assertLogs(garmin_enrich.logger, level="WARNING") as logs,
        ):
            self.assertIsNone(garmin_enrich._build_monthly_energy_block({}))
        self.assertTrue(any("dépense par mois non calculée" in msg for msg in logs.output))


def _tv_data() -> dict:
    """TV listing with one Bleus football match and one MMA card on 2026-11-26."""
    return {
        "tv": {
            "jours": [
                {
                    "date": "2026-11-26",
                    "items": [
                        {"sport": "Football", "titre": "France - Allemagne", "chaine": "TF1"},
                        {
                            "sport": "MMA",
                            "heure": "22:00",
                            "titre": "UFC 335",
                            "chaine": "RMC Sport",
                        },
                    ],
                }
            ]
        }
    }


class SportsAgendaTests(unittest.TestCase):
    """Sports agenda: MMA helpers, France, MMA and F1 blocks, and the official match alignment."""

    def test_mma_helpers_and_sport_ordering(self) -> None:
        """MMA weight classes and event names, the Ligue 1 test and the ordering of the sport blocks."""
        self.assertEqual(sports_agenda.mma_category("Women's Strawweight"), "poids pailles féminins")
        self.assertEqual(sports_agenda.mma_category("Lightweight"), "poids légers")
        self.assertEqual(sports_agenda.mma_category("Unknown Class"), "Unknown Class")
        self.assertEqual(sports_agenda.mma_event("UFC 335: Oliveira vs. Lopes"), "UFC 335 : Oliveira – Lopes")
        self.assertEqual(sports_agenda.strip_accents_mma("Équipe de France"), "equipe de france")

        self.assertTrue(sports_agenda.is_ligue1({"type": "ligue1"}))
        self.assertTrue(sports_agenda.is_ligue1({"type": "deux", "blocs": [{"type": "ligue1"}]}))
        self.assertFalse(sports_agenda.is_ligue1({"type": "bleus"}))

        blocks = [
            {"type": "note", "titre": ""},
            {"type": "liste", "titre": "Autres"},
            {"type": "liens", "titre": "À lire ailleurs"},
            {"type": "paris", "titre": "Paris du soir"},
            {"type": "liens", "titre": "Sport, toutes disciplines"},
            {"type": "tv", "titre": "Programme TV"},
            {"type": "liens", "titre": "Football international"},
            {"type": "liens", "titre": "À la une"},
            {"type": "mma", "titre": "MMA"},
            {"type": "analyse", "titre": "Lecture"},
            {"type": "liens", "titre": "Formule 1"},
            {"type": "f1", "titre": "Formule 1"},
            {"type": "bleus", "titre": "Les Bleus"},
            {"type": "deux", "blocs": [{"type": "ligue1"}]},
            {"type": "compo_probable", "titre": "Compo"},
            {"type": "kpis", "items": []},
        ]
        ordered = sports_agenda.order_sport_blocks(blocks)
        self.assertEqual(
            [b["type"] if b.get("type") != "liens" else b["titre"] for b in ordered],
            [
                "kpis",
                "compo_probable",
                "deux",
                "bleus",
                "f1",
                "Formule 1",
                "analyse",
                "mma",
                "À la une",
                "Football international",
                "tv",
                "Sport, toutes disciplines",
                "paris",
                "À lire ailleurs",
                "liste",
                "note",
            ],
        )

    def test_bleus_agenda_block(self) -> None:
        """The France block and KPI: the next match with its channel and the last result."""
        now = datetime.datetime(2026, 11, 24, 10, 0, tzinfo=datetime.UTC)
        with mock.patch.dict(sports_agenda.WEB_DATA, _tv_data(), clear=True):
            bleus_block, bleus_kpi = sports_agenda.bleus_agenda_block(
                {
                    "a_venir": [
                        {
                            "debut": "2026-11-26T19:45:00Z",
                            "domicile": "France",
                            "exterieur": "Germany",
                            "competition": "UEFA Nations League",
                            "lieu": "Stade de France",
                            "ville": "Paris",
                        }
                    ],
                    "derniers": [
                        {
                            "debut": "2026-11-17T19:45:00Z",
                            "domicile": "Italy",
                            "exterieur": "France",
                            "score": [1, 3],
                            "competition": "UEFA Nations League",
                        }
                    ],
                },
                now,
            )
            assert bleus_block is not None and bleus_kpi is not None
            self.assertEqual(bleus_block["prochains"][0]["chaine"], "TF1")
            self.assertEqual(bleus_block["derniers"][0]["issue"], "Victoire")
            self.assertEqual(bleus_kpi["libelle"], "Les Bleus")

    def test_mma_agenda_block(self) -> None:
        """The MMA block: the coming evening with its channel and fighters, and the past results."""
        now = datetime.datetime(2026, 11, 24, 10, 0, tzinfo=datetime.UTC)
        with mock.patch.dict(sports_agenda.WEB_DATA, _tv_data(), clear=True):
            mma_block = sports_agenda.mma_agenda_block(
                {
                    "suivis": ["Benoit Saint Denis"],
                    "evenements": [
                        {
                            "org": "UFC",
                            "nom": "UFC 335: Main vs. Co",
                            "debut": "2026-11-26T21:00:00Z",
                            "combats": [
                                {
                                    "debut": "2026-11-26T22:00:00Z",
                                    "categorie": "Lightweight",
                                    "titre": False,
                                    "principal": True,
                                    "combattants": [
                                        {"nom": "Other", "court": "Other", "francais": False, "pays": "Brazil"},
                                        {
                                            "nom": "Benoît Saint Denis",
                                            "court": "Saint Denis",
                                            "francais": True,
                                            "pays": "France",
                                        },
                                    ],
                                }
                            ],
                        }
                    ],
                    "resultats": [
                        {
                            "nom": "UFC 334: Alpha vs. Beta",
                            "debut": "2026-11-20T21:00:00Z",
                            "combats": [
                                {
                                    "debut": "2026-11-20T22:00:00Z",
                                    "categorie": "Heavyweight",
                                    "combattants": [
                                        {"nom": "A", "court": "A", "vainqueur": True},
                                        {"nom": "B", "court": "B", "vainqueur": False},
                                    ],
                                    "resultat": {
                                        "methode": "Submission",
                                        "detail": "Rear Naked Choke",
                                        "reprise": 2,
                                        "temps": "3:40",
                                    },
                                }
                            ],
                        }
                    ],
                },
                now,
            )
            assert mma_block is not None
            self.assertEqual(mma_block["soirees"][0]["chaine"], "RMC Sport")
            self.assertEqual(mma_block["soirees"][0]["combats"][0]["combattants"][0]["court"], "Saint Denis")
            self.assertEqual(mma_block["resultats"][0]["methode"], "soumission (étranglement arrière)")

    def test_f1_agenda_block(self) -> None:
        """The Formula 1 block and KPI: the next grand prix with its flag, and the drivers' standings."""
        now = datetime.datetime(2026, 11, 24, 10, 0, tzinfo=datetime.UTC)
        f1_block, f1_kpi = sports_agenda.f1_agenda_block(
            {
                "courses": [
                    {
                        "nom": "Qatar Grand Prix",
                        "debut": "2026-11-29T16:00:00Z",
                        "manche": 23,
                        "circuit": "Lusail",
                        "drapeau": "https://a.espncdn.com/i/teamlogos/countries/500/qat.png",
                        "seances": [{"nom": "Qualifs", "debut": "2026-11-28T17:00:00Z"}],
                    }
                ],
                "classement": {
                    "manche": 22,
                    "pilotes": [{"nom": f"Driver {i}", "francais": i == 6} for i in range(1, 7)],
                },
            },
            now,
        )
        assert f1_block is not None and f1_kpi is not None
        self.assertEqual(f1_kpi["libelle"], "Prochain GP")
        self.assertEqual(f1_kpi["logos"], ["https://a.espncdn.com/i/teamlogos/countries/500/qat.png"])
        self.assertEqual(len(f1_block["classement"]["pilotes"]), 6)

    def test_upcoming_match_prefers_earlier_visible_cup_fixture(self) -> None:
        lfp = sports_agenda._ligue1_data()
        fixture = {
            "date": "2026-11-26",
            "heure": "14:45",
            "competition": "Coupe de France",
            "type": "match",
            "domicile": "Sablé FC",
            "exterieur": "Stade Rennais",
            "logos": [None, "rennes.png"],
        }
        ctx = sports_agenda._OfficialMatchContext(
            team="Stade Rennais",
            nxt={"domicile": {"court": "Troyes"}, "exterieur": {"court": "Rennes"}, "heure": "21:00"},
            last=None,
            when="",
            match_date=datetime.date(2026, 11, 27),
            delta_days=3,
            countdown="",
            channels="",
            followed_home=False,
            source=None,
        )
        theme = {"blocs": [{"type": "kpis", "items": []}, fixture]}
        sports_agenda._sync_official_match_kpis(theme, ctx, lfp)
        kpi = theme["blocs"][0]["items"][0]
        self.assertIn("Sablé FC - Stade Rennais", kpi["note"])
        self.assertIn("Coupe de France", kpi["note"])
        self.assertEqual(kpi["logos"], [None, "rennes.png"])
        self.assertEqual(sports_agenda._earlier_match_card(theme, ctx, lfp), (fixture, datetime.date(2026, 11, 26)))
        fixture["date"] = "2026-11-23"
        self.assertIsNone(sports_agenda._earlier_match_card(theme, ctx, lfp))
        fixture["date"] = "invalid"
        self.assertIsNone(sports_agenda._earlier_match_card(theme, ctx, lfp))
        fixture["date"] = "2026-11-26"
        fixture["exterieur"] = "Lyon"
        self.assertIsNone(sports_agenda._earlier_match_card(theme, ctx, lfp))

    def test_align_official_match_syncs_card_kpis_and_incidents(self) -> None:
        official = {
            "releve_a": "2026-11-24T09:00:00",
            "source": "ligue1.com",
            "suivies": {
                "Stade Rennais": {
                    "prochain": {
                        "debut": "2026-11-27T19:45:00Z",
                        "date": "2026-11-27",
                        "heure": "20:45",
                        "chaines": ["DAZN"],
                        "domicile": {"court": "Rennes", "nom": "Stade Rennais", "logo": "rennes.png"},
                        "exterieur": {"court": "Lyon", "nom": "Olympique Lyonnais", "logo": "lyon.png"},
                    },
                    "dernier": {
                        "date": "2026-11-22",
                        "domicile": {"court": "Lille", "score": 1, "logo": "lille.png"},
                        "exterieur": {"court": "Rennes", "score": 2, "logo": "rennes.png"},
                    },
                }
            },
        }
        theme = {
            "blocs": [
                {"type": "kpis", "items": []},
                {
                    "type": "analyse",
                    "points": [
                        {"titre": "Horaire", "texte": "Match à 21 h à confirmer selon les sources."},
                        {"titre": "Forme", "texte": "Rennes reste sur deux victoires."},
                    ],
                },
            ]
        }
        incidents: list[tuple[str, str]] = []
        with tempfile.TemporaryDirectory() as tmp:
            lfp_file = Path(tmp) / "foot-l1.json"
            lfp_file.write_text(json.dumps(official), encoding="utf-8")
            with (
                mock.patch.object(sports_agenda, "store_path", return_value=lfp_file),
                mock.patch.object(sports_agenda.datetime, "datetime", _FixedDateTime),
                mock.patch.object(sports_agenda.datetime, "date", _FixedDate),
                mock.patch.object(sports_agenda, "INCIDENTS", incidents),
            ):
                sports_agenda.align_official_match(theme)

        self.assertEqual(theme["blocs"][1]["type"], "match")
        self.assertEqual(theme["blocs"][1]["stade"], "Roazhon Park")
        self.assertEqual(theme["blocs"][1]["rebours"], "J-3")
        kpi_labels = [k["libelle"] for k in theme["blocs"][0]["items"]]
        self.assertEqual(kpi_labels, ["Prochain match", "Dernier match"])
        self.assertEqual(theme["blocs"][0]["items"][1]["date"], "2026-11-22")  # the wall drops an old result
        self.assertEqual(len(theme["blocs"][2]["points"]), 1)
        self.assertEqual(len(incidents), 1)

    def test_the_next_match_is_announced_two_weeks_ahead_and_no_sooner(self) -> None:
        self.assertEqual(self._match_cards_on("2026-12-08"), ["J-14"])
        self.assertEqual(self._match_cards_on("2026-12-09"), [])

    def _match_cards_on(self, match_day: str) -> list[str]:
        """Return the countdown of each match card built on 2026-11-24 for a match on ``match_day``."""
        upcoming = {
            "debut": f"{match_day}T19:45:00Z",
            "date": match_day,
            "heure": "20:45",
            "chaines": ["DAZN"],
            "domicile": {"court": "Rennes", "nom": "Stade Rennais", "logo": "rennes.png"},
            "exterieur": {"court": "Lyon", "nom": "Olympique Lyonnais", "logo": "lyon.png"},
        }
        official = {
            "releve_a": "2026-11-24T09:00:00",
            "source": "ligue1.com",
            "suivies": {"Stade Rennais": {"prochain": upcoming, "dernier": None}},
        }
        theme: dict = {"blocs": [{"type": "kpis", "items": []}]}
        with tempfile.TemporaryDirectory() as tmp:
            lfp_file = Path(tmp) / "foot-l1.json"
            lfp_file.write_text(json.dumps(official), encoding="utf-8")
            with (
                mock.patch.object(sports_agenda, "store_path", return_value=lfp_file),
                mock.patch.object(sports_agenda.datetime, "datetime", _FixedDateTime),
                mock.patch.object(sports_agenda.datetime, "date", _FixedDate),
                mock.patch.object(sports_agenda, "INCIDENTS", []),
            ):
                sports_agenda.align_official_match(theme)
        return [block["rebours"] for block in theme["blocs"] if block["type"] == "match"]


def _run_and_strength_sessions() -> list[dict]:
    """Build three November runs and one strength session."""
    sessions = [
        {
            "id": "r1",
            "date": "2026-11-10",
            "heure": "08:00",
            "type": "Course",
            "nom": "Footing 1",
            "distance_km": 6.0,
            "duree_min": 33.0,
            "effort": 40,
            "lien": "https://strava.test/1",
        },
        {
            "id": "r2",
            "date": "2026-11-18",
            "heure": "08:00",
            "type": "Course",
            "nom": "Footing 2",
            "distance_km": 8.0,
            "duree_min": 42.0,
            "effort": 55,
            "lien": "https://strava.test/2",
        },
        {
            "id": "r3",
            "date": "2026-11-23",
            "heure": "07:30",
            "type": "Course",
            "nom": "Footing 3",
            "distance_km": 10.0,
            "duree_min": 50.0,
            "effort": 70,
            "lien": "https://strava.test/3",
        },
        {
            "id": "m1",
            "date": "2026-11-22",
            "heure": "18:00",
            "type": "Musculation",
            "nom": "Full body",
            "duree_min": 55.0,
            "effort": 30,
            "lien": "https://strava.test/4",
        },
    ]
    return sessions


def _thirty_health_days(today: datetime.date) -> list[dict]:
    """Build thirty past days of daily health readings plus a partial day for today."""
    days = []
    for offset in range(30, 0, -1):
        d_iso = (today - datetime.timedelta(days=offset)).isoformat()
        days.append(
            {
                "date": d_iso,
                "pas": 9000 if offset <= 7 else 7500,
                "energie_kcal": 620 if offset <= 7 else 500,
                "energie_repos_kcal": 1850,
                "sommeil_h": 7.2,
                "sommeil_profond_h": 1.3,
                "fc_repos": 52 if offset <= 7 else 56,
                "appareil_pas": "garmin direct",
                "body_battery_actuel": 78,
                "body_battery_min": 25,
                "body_battery_max": 90,
                "score_sommeil": 81,
                "coucher": "23:10",
                "lever": "06:30",
                "poids_kg": 74.5 if offset == 1 else (75.0 if offset == 5 else None),
            }
        )
    days.append({"date": "2026-11-24", "pas": 3200, "energie_kcal": 210, "releve_a": "10:15"})
    return days


class ThemeHealthTests(unittest.TestCase):
    """The Health theme: pure helpers, source note, characterization and overlays."""

    def test_pure_helpers_and_source_note(self) -> None:
        """Number and time formatters, workout categories, partial shortcut days and the source note."""
        self.assertEqual(health_window._fmt_num(1234.56, 1), "1 234,6")
        self.assertEqual(health_window._fmt_hours_min(6.75), "6\u00a0h\u00a045")
        self.assertEqual(health_window._fmt_mmss(5.25), "5\u00a0min\u00a015")
        self.assertEqual(health_window._workout_category("Musculation"), "muscu")
        self.assertEqual(health_window._workout_category("Course"), "cardio")
        self.assertEqual(health_window._workout_category("Escalade"), "autre")
        self.assertTrue(health_window._is_partial_shortcut({"appareil_pas": "raccourci", "releve_a": "18:00"}))
        self.assertFalse(health_window._is_partial_shortcut({"appareil_pas": "raccourci", "releve_a": "23:00"}))

        garmin_note = health_extras._build_source_note({"source": "garmin", "strava": True})
        self.assertIn("montre Garmin", garmin_note.text)
        self.assertIn("Strava", garmin_note.text)

        apple_note = health_extras._build_source_note({"raccourci": True, "jours": [{"sources": ["watch"]}]})
        self.assertIn("Montre et téléphone fusionnés", apple_note.text)

    def test_health_theme_characterization_and_overlays(self) -> None:
        """The Health theme from thirty days and sessions, with the easy-heart, recovery and reading overlays."""
        today = datetime.date(2026, 11, 24)
        days = _thirty_health_days(today)

        sessions = _run_and_strength_sessions()
        daytime_hr = {"2026-11-23": [[f"{h:02d}:00", 55 + h * 5] for h in range(7, 16)]}
        payload = {"source": "garmin", "strava": True, "jours": days, "seances": sessions, "fc_journee": daytime_hr}

        easy_hr_stub = {"type": "coeur_facile", "titre": "Cœur facile"}
        recovery_stub = {"type": "recup", "titre": "Récup"}
        reading_stub = {"type": "run_reading", "titre": "Lecture"}

        with tempfile.TemporaryDirectory() as tmp:
            health_file = Path(tmp) / "sante.json"
            health_file.write_text(json.dumps(payload), encoding="utf-8")
            with (
                mock.patch.object(theme_health, "store_path", return_value=health_file),
                mock.patch.object(theme_health, "estimated_energy_days", return_value={}),
                mock.patch.object(theme_health, "run_history", return_value=[]),
                mock.patch.object(theme_health, "strength_sessions", return_value=[]),
                mock.patch.object(theme_health, "garmin_extra_days", return_value=([], {}, {})),
                mock.patch.object(theme_health, "calendar_only_sessions", return_value={}),
                mock.patch.object(theme_health, "kcal_per_session", return_value={"muscu": 250, "cardio": 450}),
                mock.patch.object(theme_health, "sport_program", return_value=(None, None)),
                mock.patch.object(
                    theme_health, "run_summary_block", return_value={"type": "sortie", "date": "2026-11-23"}
                ),
                mock.patch.object(
                    theme_health, "activity_summary_block", return_value={"type": "sortie", "date": "2026-11-23"}
                ),
                mock.patch.object(theme_health, "running_records_block", return_value=None),
                mock.patch.object(theme_health, "running_index_block", return_value={"type": "indice"}),
                mock.patch.object(theme_health.easy_hr, "easy_heart_block", return_value=easy_hr_stub),
                mock.patch.object(theme_health, "run_reading", return_value=reading_stub),
                mock.patch.object(theme_health, "recovery_block", return_value=recovery_stub),
            ):
                result = theme_health.build_health_theme()

        assert result is not None
        self.assertEqual(result["id"], "sante")
        self.assertEqual(result["blocs"][0]["type"], "analyse")
        self.assertIn("24,0 km courus en 4 semaines", result["blocs"][0]["titre"])
        # Recovery block attached to easy_hr's `apres_sortie`.
        self.assertEqual(easy_hr_stub["apres_sortie"], recovery_stub)
        block_types = [b["type"] for b in result["blocs"]]
        self.assertIn("coeur_facile", block_types)
        self.assertIn("run_reading", block_types)
        self.assertIn("indice", block_types)
        self.assertEqual(result["blocs"][-1]["type"], "note")


class WorkoutsTests(unittest.TestCase):
    """Workouts: helpers, run summary, activity blocks, program overrides and today's card."""

    def test_helpers_and_run_summary_and_activity_blocks(self) -> None:
        self.assertEqual(workouts._hhmm_to_minutes("08:30"), 510)
        self.assertEqual(workouts._hhmm_to_minutes(""), -999)
        self.assertEqual(workouts._norm_ascii("Séance Été!", padded=True), " seance ete ")

        sessions = [
            {
                "id": "10",
                "type": "Course",
                "date": "2026-11-18",
                "heure": "08:00",
                "distance_km": 10.0,
                "duree_min": 52.0,
                "fc_moy": 152,
            },
            {
                "id": "11",
                "type": "Course",
                "date": "2026-11-23",
                "heure": "08:00",
                "distance_km": 10.2,
                "duree_min": 50.0,
                "nom": "10 km tempo",
                "efforts": [{"nom": "5k", "s": 1450}],
            },
        ]
        garmin_act = {
            "date": "2026-11-23",
            "debut": "2026-11-23T08:02:00",
            "type": "running",
            "lieu": "Lyon",
            "fc_moy": 155,
            "kcal": 680,
            "cadence": 176,
            "te_aerobie": 3.4,
        }
        with (
            mock.patch.object(workouts, "garmin_extra_days", return_value=([garmin_act], {}, {})),
            mock.patch.object(workouts, "plan_cards", return_value={}),
            mock.patch.object(workouts, "calendar_only_sessions", return_value={}),
        ):
            run_summary = workouts.run_summary_block(sessions)
            assert run_summary is not None
            self.assertEqual(run_summary["lieu"], "Lyon")
            self.assertEqual(run_summary["cadence"], 176)
            self.assertEqual(run_summary["precedente"]["date"], "2026-11-18")

            activity = workouts.activity_summary_block(sessions, run_summary)
            assert activity is not None
            self.assertEqual(activity["titre"], "Ta dernière activité · Course à pied")

    def test_sport_program_overrides_and_today_card(self) -> None:
        """The sport programme with its agenda overrides, and today's session card and KPI."""
        prog_json = {
            "source": "Agenda",
            "plan_depuis": "2026-01-01",
            "plan": {"0": "Push", "1": "EF", "3": "Pull", "5": "Sortie longue"},
            "seances": [
                {"nom": "Push", "cat": "muscu", "exercices": [{"nom": "Développé couché"}, {"nom": "Dips"}]},
                {"nom": "Pull", "cat": "muscu", "exercices": [{"nom": "Tractions"}]},
                {"nom": "EF", "cat": "cardio", "texte": "45 min en aisance", "exercices": []},
                {"nom": "Sortie longue", "cat": "cardio", "texte": "12 km tranquille", "exercices": []},
            ],
        }
        # 2026-11-24 is Tuesday (weekday 1); Monday is 2026-11-23.
        calendar_json = {
            "jours": [
                {
                    "date": "2026-11-25",
                    "evenements": [{"calendrier": "perso@example.com", "titre": "Five soccer"}],
                }
            ]
        }
        sessions = [
            {"date": "2026-11-23", "type": "Musculation", "nom": "Push", "duree_min": 50},
        ]

        with tempfile.TemporaryDirectory() as tmp:
            prog_file = Path(tmp) / "programme-sport.json"
            cal_file = Path(tmp) / "agenda-calendrier.json"
            prog_file.write_text(json.dumps(prog_json), encoding="utf-8")
            cal_file.write_text(json.dumps(calendar_json), encoding="utf-8")
            with (
                mock.patch("core.training_program.config_path", return_value=prog_file),
                mock.patch.object(workouts, "store_path", return_value=cal_file),
                mock.patch.object(workouts.weekly_workouts, "apply_moves", side_effect=lambda p, _m: dict(p)),
                mock.patch.object(workouts.weekly_workouts, "record_plan") as record_plan,
                mock.patch.object(workouts, "session_sheets", return_value=([], [])),
                mock.patch.object(workouts, "session_detail", side_effect=lambda x: {"nom": x["nom"]}),
                mock.patch.object(workouts.health_recovery, "RECOVERY_DAY", None),
                mock.patch("build.pacing.cached_pacing_state", return_value={"jours": []}),
            ):
                block, kpi = workouts.sport_program(sessions, health_window._workout_category)

        assert block is not None and kpi is not None
        self.assertEqual(block["type"], "programme")
        # Wednesday soccer replaced Tuesday EF (closest uncompleted cardio day), leaving Tuesday as Repos.
        self.assertEqual(block["semaine"][1]["retiree"], {"nom": "EF", "soccer": "mercredi"})
        self.assertEqual(block["semaine"][2]["seance"], "Soccer")
        self.assertEqual(block["aujourdhui"]["libelle"], "Repos")
        self.assertEqual(kpi["libelle"], "Séance du jour")
        self.assertEqual(kpi["valeur"], "Repos")
        self.assertIn("Soccer mercredi : EF retirée cette semaine.", block["note"])
        self.assertEqual(record_plan.call_args.kwargs["replaced"], {"EF"})


class PostRunOrderTest(unittest.TestCase):
    """The run reading sits above « Ta récupération »."""

    def test_reading_goes_above_the_recovery_anchor(self) -> None:
        activity, recovery = {"type": "activite"}, {"type": "coeur_facile"}
        blocks = [{"type": "programme"}, activity, recovery, {"type": "records"}]
        self.assertEqual(theme_health._post_run_position(blocks, recovery), 2)

    def test_reading_goes_below_any_other_anchor(self) -> None:
        activity = {"type": "sortie"}
        blocks = [{"type": "programme"}, activity, {"type": "records"}]
        self.assertEqual(theme_health._post_run_position(blocks, activity), 2)


if __name__ == "__main__":
    unittest.main()
