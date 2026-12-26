#!/usr/bin/env python3
"""Deterministic offline characterization tests for `build.groceries`, `build.pacing`, and `build.calendar`."""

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
from core.paths import config_path  # noqa: E402

_CFG = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
if "build.context" not in sys.modules:
    _ctx = types.ModuleType("build.context")
    _ctx.ROOT = ROOT
    _ctx.CONFIG = _CFG
    _ctx.DAY_DATA = {"date": "2026-11-23", "themes": [], "tuiles": []}
    _ctx.WEB_DATA = {"cours": [], "flux": {}, "erreurs": [], "genere_a": "2026-11-23T08:00"}
    _ctx.TITLES = _CFG["themes"]["titres"]
    _ctx.INCIDENTS = []
    _ctx.date_fr = _date_fr
    sys.modules["build.context"] = _ctx

from build import calendar as calendar_mod  # noqa: E402
from build import groceries as groceries_mod  # noqa: E402
from build import pacing as pacing_mod  # noqa: E402
from build.groceries import boxes as groceries_boxes  # noqa: E402


class _FakeDate(datetime.date):
    """Controllable `datetime.date` subclass for deterministic offline date tests."""

    fixed_today = datetime.date(2026, 11, 23)

    @classmethod
    def today(cls) -> _FakeDate:
        return cls(cls.fixed_today.year, cls.fixed_today.month, cls.fixed_today.day)


class _FakeDateTime(datetime.datetime):
    """Keep date-sensitive running-window tests independent of the wall clock."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> _FakeDateTime:
        return cls(2026, 11, 23, 8, tzinfo=tz)


def _carrefour_orders() -> dict:
    """Build four Drive Carrefour orders, the last one still unpaid."""
    carrefour_data = {
        "commandes": [
            {
                "numero": "CMD-1",
                "commande_le": "2026-11-01",
                "retrait": "2026-11-02",
                "total": 62.0,
                "produits": [
                    {"nom": "Skyr nature", "qte": 2, "pu": 2.5},
                    {"nom": "Bananes bio", "qte": 1, "pu": 2.0},
                ],
            },
            {
                "numero": "CMD-2",
                "commande_le": "2026-11-08",
                "retrait": "2026-11-09",
                "total": 58.0,
                "produits": [
                    {"nom": "Skyr nature", "qte": 2, "pu": 2.5},
                    {"nom": "Bananes bio", "qte": 1, "pu": 2.0},
                ],
            },
            {
                "numero": "CMD-3",
                "commande_le": "2026-11-15",
                "retrait": "2026-11-16",
                "total": 60.0,
                "produits": [
                    {"nom": "Skyr nature", "qte": 2, "pu": 2.5},
                    {"nom": "Bananes bio", "qte": 1, "pu": 2.0},
                ],
            },
            {
                "numero": "CMD-4",
                "commande_le": "2026-11-22",
                "retrait": "2026-11-24",
                "creneau": "14h00-14h30",
                "total": None,
                "produits": [
                    {"nom": "Skyr nature", "qte": 2, "pu": 2.5},
                    {"nom": "Lessive liquide", "qte": 1, "pu": 8.0},
                ],
            },
        ]
    }
    return carrefour_data


def _delivery_tracking() -> dict:
    """Build the HelloFresh, PrepMyMeal and Uber Eats tracking store."""
    tracking_data = {
        "hellofresh": {"impayes": [{"date": "2026-11-21", "montant": 49.99, "livraison": "2026-11-14"}]},
        "prepmymeal": [{"numero": "PMM-42", "commande_le": "2026-11-18", "livraison": "2026-11-25", "total": 64.0}],
        "ubereats": [
            {"date": "2026-11-20", "heure": "19:30", "enseigne": "Sushi Shop", "total": 24.5},
            {"date": "2026-11-15", "heure": "12:15", "enseigne": "Sushi Shop", "total": 22.0},
            {"date": "2026-11-10", "heure": "20:00", "enseigne": "Pokawa", "total": 19.5},
            {"date": "2026-11-05", "heure": "19:00", "enseigne": "Sushi Shop", "total": 25.0},
        ],
    }
    return tracking_data


class TestGroceriesWave2(unittest.TestCase):
    """Characterization tests for `build.groceries` helpers and `build_groceries_theme`."""

    def test_hellofresh_pause_and_relative_days(self) -> None:
        """French relative days and the HelloFresh pause read from the config."""
        today = datetime.date(2026, 11, 23)
        self.assertEqual(groceries_boxes._relative_days_fr(today, today), "aujourd'hui")
        self.assertEqual(groceries_boxes._relative_days_fr(datetime.date(2026, 11, 24), today), "demain")
        self.assertEqual(groceries_boxes._relative_days_fr(datetime.date(2026, 11, 26), today), "dans 3 jours")
        self.assertEqual(groceries_boxes._relative_days_fr(datetime.date(2026, 11, 20), today), "il y a 3 jours")

        orig_groceries = groceries_mod.CONFIG.get("courses")
        try:
            groceries_mod.CONFIG["courses"] = {"hellofresh": {"actif": False, "depuis": "2026-11-15"}}
            self.assertEqual(groceries_mod.hellofresh_pause(), datetime.date(2026, 11, 15))
            groceries_mod.CONFIG["courses"] = {"hellofresh": {"actif": True, "depuis": "2026-11-15"}}
            self.assertIsNone(groceries_mod.hellofresh_pause())
        finally:
            groceries_mod.CONFIG["courses"] = orig_groceries

    def test_theme_courses_end_to_end_with_temp_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            tracking_data = _delivery_tracking()
            carrefour_data = _carrefour_orders()
            (tmp_path / "courses-suivi.json").write_text(json.dumps(tracking_data), encoding="utf-8")
            (tmp_path / "courses-carrefour.json").write_text(json.dumps(carrefour_data), encoding="utf-8")

            def fake_store(name: str, **_kwargs: object) -> Path:
                return tmp_path / name

            with mock.patch.object(groceries_mod, "store_path", side_effect=fake_store):
                total, detail = groceries_mod.food_spending("2026-11-01", "2026-11-30")
                self.assertGreater(total, 0)
                self.assertIn("Drive Carrefour", detail)
                self.assertAlmostEqual(detail["Uber Eats"], 91.0)

                theme = groceries_mod.build_groceries_theme()
                self.assertIsNotNone(theme)
                assert theme is not None
                self.assertEqual(theme["id"], "courses")
                block_types = [b["type"] for b in theme["blocs"]]
                self.assertIn("analyse", block_types)
                self.assertIn("drive_carrefour", block_types)
                self.assertIn("jalons", block_types)
                self.assertIn("repas", block_types)
                self.assertIn("liste", block_types)
                self.assertIn("HelloFresh à régulariser", theme["blocs"][0]["titre"])


class TestPacingWave2(unittest.TestCase):
    """Characterization tests for `build.pacing` date phrases, night markers, traffic light, and theme."""

    def test_date_phrases_and_window_helpers(self) -> None:
        """French phrases for relative days and post-effort windows."""
        with mock.patch.object(pacing_mod.datetime, "date", _FakeDate):
            self.assertEqual(pacing_mod.relative_day_label("2026-11-23"), "aujourd'hui")
            self.assertEqual(pacing_mod.relative_day_label("2026-11-24"), "demain")
            self.assertEqual(pacing_mod.relative_day_label("2026-11-22"), "hier")
            self.assertEqual(pacing_mod.day_in_sentence("2026-11-22"), "hier")
            self.assertEqual(pacing_mod.until_label("2026-11-24"), "jusqu'à demain")
            self.assertEqual(pacing_mod.until_wake_label("2026-11-24"), "jusqu'à demain matin")
            self.assertEqual(pacing_mod.until_wake_label("2026-11-23"), "jusqu'à ce matin")
            self.assertEqual(pacing_mod.since_window_label(2), "depuis avant-hier")
            self.assertEqual(pacing_mod.since_window_label(4), "ces 5 derniers jours")

            fen_effort = {"depuis": "2026-11-22", "fin": "2026-11-25", "cause": "effort", "min": 45, "malaise": False}
            self.assertEqual(pacing_mod.window_cause_label(fen_effort, 140), "après 45 min au-dessus de 140 bpm hier")
            self.assertEqual(pacing_mod.window_cause_label(fen_effort), "après la journée chargée d'hier")

            fen_pem = {"depuis": "2026-11-22", "fin": "2026-11-25", "cause": "malaise", "malaise": True}
            self.assertEqual(pacing_mod.window_cause_label(fen_pem, 140), "après le malaise noté hier")
            self.assertIn("après le malaise noté hier", pacing_mod.current_window_label(fen_pem))

    def test_night_state_baselines_and_markers(self) -> None:
        """Night baselines, morning markers and the classification of an unworn night."""
        night_ok = {
            "date": "2026-11-23",
            "sommeil_h": 7.5,
            "sommeil_profond_h": 1.1,
            "score_sommeil": 82,
            "hrv_nuit": 76,
            "hrv_semaine": 75,
            "hrv_bas": 65,
            "fc_repos": 52,
            "fc_sommeil": 53,
            "bb_recharge": 55,
            "body_battery_max": 98,
            "bb_courbe": [["01:00", 43], ["07:00", 98]],
            "lever": "07:00",
            "stress_sommeil": 14,
            "resp_sommeil": 12,
        }
        self.assertEqual(pacing_mod.classify_night(night_ok), "complète")
        self.assertEqual(pacing_mod.bedtime_body_battery(night_ok), 43)

        garmin_days: dict[str, dict[str, object]] = {}
        anchor = datetime.date(2026, 11, 23)
        for k in range(1, 12):
            day_iso = (anchor - datetime.timedelta(days=k)).isoformat()
            garmin_days[day_iso] = {
                "sommeil_h": 7.5,
                "sommeil_profond_h": 1.2,
                "hrv_nuit": 78,
                "fc_repos": 51,
                "fc_sommeil": 53,
                "bb_recharge": 70,
                "stress_sommeil": 13,
                "resp_sommeil": 12,
                "min_plafond": 5,
            }
        bases = pacing_mod.night_baselines(garmin_days, "2026-11-23")
        self.assertEqual(bases["nuits"], 11)
        self.assertEqual(bases["fc_repos"], 51)

        markers = pacing_mod.morning_markers(night_ok, 51, bases)
        by_key = {m["cle"]: m for m in markers}
        self.assertEqual(by_key["recharge"]["zone"], "repos")
        self.assertEqual(by_key["recharge"]["note"], "98 au réveil")
        self.assertTrue(all(m["ok"] for m in markers))

        # Night with no sleep and daytime-only HR is classified as `non portée`.
        unworn = {"date": "2026-11-23", "fc_heures": [["09:00", 72]], "pas": 1200}
        self.assertEqual(pacing_mod.classify_night(unworn), "non portée")
        self.assertEqual(pacing_mod.morning_markers(unworn, 51, bases), [])

    def test_pacing_traffic_light_and_theme_pacing(self) -> None:
        """The pacing traffic light, its post-effort window and the Pacing theme from synthetic stores."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            garmin = {
                "jours": {
                    "2026-11-22": {"min_plafond": 40, "pas": 6000, "fc_repos": 52, "fc_max": 152},
                    "2026-11-23": {
                        "min_plafond": 5,
                        "pas": 3500,
                        "sommeil_h": 7.5,
                        "bb_recharge": 70,
                        "body_battery_max": 90,
                        "hrv_nuit": 76,
                        "fc_repos": 52,
                    },
                }
            }
            journal = {"jours": {"2026-11-22": {"fatigue": 1, "ecran_h": 4}}}
            (tmp_path / "garmin.json").write_text(json.dumps(garmin), encoding="utf-8")
            (tmp_path / "pacing-journal.json").write_text(json.dumps(journal), encoding="utf-8")

            def fake_store(name: str, **_kwargs: object) -> Path:
                return tmp_path / name

            with (
                mock.patch.object(pacing_mod.datetime, "date", _FakeDate),
                mock.patch.object(pacing_mod, "store_path", side_effect=fake_store),
                mock.patch.object(
                    pacing_mod, "garmin_fitness_days", return_value={"zones_fc": [100, 120, 140, 155, 170]}
                ),
                mock.patch.object(pacing_mod, "garmin_extra_days", return_value=([], {})),
                mock.patch.object(pacing_mod, "treatments_state", return_value=None),
                mock.patch.object(pacing_mod, "treatment_blocks", return_value=(None, None)),
            ):
                state = pacing_mod.refresh_pacing_state()
                self.assertEqual(state["feu"], "orange")
                self.assertEqual(state["pourquoi"], "fenêtre post-effort")
                self.assertIsNotNone(state["fenetre"])
                self.assertEqual(state["fenetre"]["depuis"], "2026-11-22")

                theme = pacing_mod.build_pacing_theme()
                self.assertEqual(theme["id"], "pacing")
                self.assertTrue(any(b["type"] == "pacing_frise" for b in theme["blocs"]))
                self.assertTrue(any(b["type"] == "analyse" for b in theme["blocs"]))
                self.assertEqual(theme["blocs"][-1]["type"], "pacing_palier", "programme sits at the bottom")
                treatment = {"type": "pacing_traitements", "titre": "Traitements"}
                with mock.patch.object(pacing_mod, "treatment_blocks", return_value=(treatment, None)):
                    with_treatments = pacing_mod.build_pacing_theme()["blocs"]
                self.assertEqual(with_treatments[0], treatment)
                self.assertEqual(sum(block["type"] == "pacing_traitements" for block in with_treatments), 1)


def _calendar_themes() -> list[dict]:
    """Build the budget, groceries and to-do themes the calendar reads."""
    themes = [
        {
            "id": "budget",
            "blocs": [
                {
                    "type": "kpis",
                    "items": [
                        {"libelle": "Marge par jour", "valeur": "35 €", "note": "reste 7 j"},
                        {
                            "libelle": "Épargne du mois dernier",
                            "valeur": "4 087 €",
                            "note": "10 560 € de recettes, 6 473 € de dépenses",
                            "teinte": "rk-vert",
                        },
                    ],
                },
                {
                    "type": "frise",
                    "items": [{"libelle": "Loyer", "jour": 23, "montant": 900, "groupe": "Logement", "auj": True}],
                },
            ],
        },
        {
            "id": "courses",
            "blocs": [
                {
                    "type": "jalons",
                    "items": [
                        {
                            "date": "2026-11-23",
                            "quand": "lun. 23 nov.",
                            "titre": "Retrait Drive (14h)",
                            "etat": "livraison",
                        }
                    ],
                }
            ],
        },
        {"id": "a-traiter", "blocs": [{"type": "items", "items": []}]},
    ]
    return themes


def _agenda_calendar() -> dict:
    """Build two days of calendar events with a duplicated birthday and leave days."""
    agenda_cal = {
        "jours": [
            {
                "date": "2026-11-23",
                "evenements": [
                    {"calendrier": "Personnel", "titre": "Alice’s 30e Birthday"},
                    {"calendrier": "Personnel", "titre": "Alice’s 30e Birthday"},
                    {
                        "calendrier": "Personnel",
                        "titre": "Rendez-vous chez Dentiste",
                        "heure": "10:00",
                        "fin": "11:00",
                    },
                    {"calendrier": "Personnel", "titre": "Congés"},
                ],
            },
            {
                "date": "2026-11-24",
                "evenements": [
                    {"calendrier": "Personnel", "titre": "Congés"},
                ],
            },
        ]
    }
    return agenda_cal


def _write_calendar_stores(tmp_path: Path, agenda_cal: dict) -> None:
    """Write the agenda, health and groceries stores the calendar builders read."""
    (tmp_path / "agenda-calendrier.json").write_text(json.dumps(agenda_cal), encoding="utf-8")
    (tmp_path / "agenda.json").write_text(
        json.dumps({"genere_a": "2026-11-23T08:00", "jours": agenda_cal["jours"]}),
        encoding="utf-8",
    )
    (tmp_path / "sante.json").write_text(
        json.dumps({"jours": [{"date": "2026-11-22", "pas": 9000}, {"date": "2026-11-23", "pas": 8500}]}),
        encoding="utf-8",
    )
    (tmp_path / "courses-suivi.json").write_text(
        json.dumps({"ubereats": [{"date": "2026-11-20"}]}),
        encoding="utf-8",
    )
    (tmp_path / "courses-carrefour.json").write_text(
        json.dumps({"commandes": [{"commande_le": "2026-11-23", "retrait": "2026-11-24", "total": 75.0}]}),
        encoding="utf-8",
    )


class TestCalendarWave2(unittest.TestCase):
    """Characterization tests for `build.calendar` weather, grid, week strip, tasks, and daily overview."""

    def test_weather_and_running_window(self) -> None:
        """Today's weather and the running window picked from the forecast."""
        orig_web = dict(calendar_mod.WEB_DATA)
        orig_day = dict(calendar_mod.DAY_DATA)
        try:
            calendar_mod.DAY_DATA["date"] = "2026-11-23"
            calendar_mod.WEB_DATA["meteo"] = {
                "ville": "Lyon",
                "releve_a": "08:00",
                "jours": [
                    {
                        "date": "2026-11-23",
                        "tmin": 8,
                        "tmax": 15,
                        "libelle": "Éclaircies",
                        "pluie_pct": 20,
                        "lever": "08:20",
                        "coucher": "17:25",
                        "heures": [
                            {"h": "08:00", "t": 10, "p": 10, "vent": 12},
                            {"h": "09:00", "t": 12, "p": 10, "vent": 12},
                            {"h": "14:00", "t": 14, "p": 5, "vent": 10},
                            {"h": "15:00", "t": 14, "p": 5, "vent": 10},
                        ],
                    },
                    {"date": "2026-11-24", "tmin": 6, "tmax": 12, "libelle": "Pluie", "pluie_pct": 80},
                ],
            }
            weather = calendar_mod.today_weather()
            self.assertIsNotNone(weather)
            assert weather is not None
            self.assertEqual(weather["ville"], "Lyon")
            self.assertEqual(weather["demain"]["pluie_pct"], 80)

            with (
                mock.patch.object(calendar_mod.datetime, "date", _FakeDate),
                mock.patch.object(calendar_mod.datetime, "datetime", _FakeDateTime),
            ):
                slot = calendar_mod.run_slot()
            self.assertIsNotNone(slot)
            assert slot is not None
            self.assertEqual(slot["ton"], "bon")
            self.assertIn("pluie", slot["texte"])
        finally:
            calendar_mod.WEB_DATA.clear()
            calendar_mod.WEB_DATA.update(orig_web)
            calendar_mod.DAY_DATA.clear()
            calendar_mod.DAY_DATA.update(orig_day)

    def test_match_and_mma_deduplication(self) -> None:
        marker = {"cat": "sport", "heure": "20:45", "titre": "Rennes - Lyon"}
        self.assertTrue(calendar_mod.same_match(marker, "20:45", "Stade Rennais - OL"))
        self.assertFalse(
            calendar_mod.same_match({"cat": "agenda", "heure": "20:45", "titre": "Dîner"}, "20:45", "A - B")
        )

        mma_ev = {
            "date": "2026-11-22",
            "debut": datetime.datetime(2026, 11, 22, 1, 0),
            "noms": ["ufc", "prochazka", "stirling"],
        }
        tv_marker = {"cat": "tv", "heure": "23:30", "titre": "📺 UFC Fight Night : Prochazka / Stirling"}
        self.assertTrue(calendar_mod.same_mma_evening(tv_marker, "2026-11-21", mma_ev))
        self.assertIn("2026-11-21", calendar_mod.mma_evening_days(mma_ev))
        self.assertIn("2026-11-22", calendar_mod.mma_evening_days(mma_ev))

    def test_grid_week_tasks_and_today_overview(self) -> None:
        """The calendar grid, the weekly tasks and today's overview from synthetic stores."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            agenda_cal = _agenda_calendar()
            _write_calendar_stores(tmp_path, agenda_cal)

            themes = _calendar_themes()

            def fake_store(name: str, **_kwargs: object) -> Path:
                return tmp_path / name

            with (
                mock.patch.object(calendar_mod.datetime, "date", _FakeDate),
                mock.patch.object(calendar_mod, "store_path", side_effect=fake_store),
                mock.patch.object(calendar_mod, "mma_agenda_evenings", return_value=[]),
                mock.patch.object(pacing_mod, "cached_pacing_state", return_value=None),
                mock.patch("build.health.treatments.treatments_state", return_value=None),
            ):
                grid = calendar_mod.agenda_grid(themes)
                day23 = next(d for d in grid if d["date"] == "2026-11-23")
                titles23 = [e["titre"] for e in day23["evenements"]]
                self.assertEqual(titles23.count("Anniversaire d’Alice"), 1)
                holiday23 = next(e for e in day23["evenements"] if e["titre"] == "Congés")
                self.assertTrue(holiday23.get("apres"))

                week = calendar_mod.week_overview(themes)
                self.assertEqual(len(week["jours"]), 7)
                self.assertEqual(week["jours"][0]["date"], "2026-11-23")

                kpis = calendar_mod.today_figures(themes)
                self.assertEqual(
                    [(k["theme"], k["libelle"], k["teinte"]) for k in kpis],
                    [("budget", "Épargne du mois dernier", "rk-vert")],
                )

                tasks = calendar_mod.week_tasks()
                if tasks is not None:
                    self.assertEqual(tasks["semaine_iso"], "2026-W48")

                today_card = calendar_mod.today_overview(themes)
                self.assertIn("rituels", today_card)
                ritual_keys = {r["cle"] for r in today_card["rituels"]}
                self.assertTrue({"pas", "maison", "boite"}.issubset(ritual_keys))

    def test_week_overview_and_today_deduplicate_program_workout_mirrored_in_agenda(self) -> None:
        from build import calendar as calendar_mod
        from build import pacing as pacing_mod
        from build.context import DAY_DATA

        class _FakeDate(datetime.date):
            @classmethod
            def today(cls) -> datetime.date:
                return cls(2026, 12, 14)

        themes = [
            {
                "id": "forme",
                "blocs": [
                    {
                        "type": "programme",
                        "aujourdhui": {
                            "libelle": "Fractionné",
                            "cat": "cardio",
                            "etat": "a_faire",
                            "texte": "2 séries de 6 × 200 m.",
                        },
                        "semaine": [
                            {
                                "date": "2026-12-14",
                                "seance": "Fractionné",
                                "cat": "cardio",
                                "fait": False,
                                "passe": False,
                            },
                            {
                                "date": "2026-12-16",
                                "seance": "Full body",
                                "cat": "muscu",
                                "fait": False,
                                "passe": False,
                            },
                        ],
                    }
                ],
            }
        ]
        agenda_payload = {
            "jours": [
                {
                    "date": "2026-12-14",
                    "evenements": [
                        {"titre": "Coupe premium", "heure": "15:00", "lieu": "tbc"},
                        {"titre": "Fractionné", "heure": "", "sport": True},
                    ],
                },
                {
                    "date": "2026-12-16",
                    "evenements": [
                        {
                            "titre": "Full body",
                            "heure": "18:30",
                            "fin": "19:30",
                            "lieu": "Salle du Parc",
                            "itineraire": "https://maps.example/gym",
                            "sport": True,
                        }
                    ],
                },
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "agenda.json").write_text(json.dumps(agenda_payload), encoding="utf-8")
            with (
                mock.patch.dict(DAY_DATA, {"date": "2026-12-14", "tuiles": []}, clear=False),
                mock.patch.object(calendar_mod.datetime, "date", _FakeDate),
                mock.patch.object(calendar_mod, "store_path", side_effect=lambda name, **_kw: tmp_path / name),
                mock.patch.object(calendar_mod, "read_agenda", return_value=agenda_payload),
                mock.patch.object(calendar_mod, "mma_agenda_evenings", return_value=[]),
                mock.patch.object(pacing_mod, "cached_pacing_state", return_value=None),
                mock.patch("build.health.treatments.treatments_state", return_value=None),
            ):
                week = calendar_mod.week_overview(themes)
                mon = next(d for d in week["jours"] if d["date"] == "2026-12-14")
                self.assertEqual([m["titre"] for m in mon["marques"]], ["Coupe premium", "Fractionné"])
                self.assertEqual(mon["marques"][1]["cat"], "cardio")
                self.assertEqual(mon["marques"][1]["detail"], "séance prévue")
                self.assertNotIn("fin", mon["marques"][1])
                self.assertNotIn("lien", mon["marques"][1])

                wed = next(d for d in week["jours"] if d["date"] == "2026-12-16")
                self.assertEqual(len(wed["marques"]), 1)
                self.assertEqual(wed["marques"][0]["titre"], "Full body")
                self.assertEqual(wed["marques"][0]["heure"], "18:30")
                self.assertEqual(wed["marques"][0]["detail"], "séance prévue · Salle du Parc")
                self.assertEqual(wed["marques"][0]["lien"], "https://maps.example/gym")

                today_card = calendar_mod.today_overview(themes)
                prio_titles = [p["titre"] for p in today_card["priorites"]]
                self.assertEqual(prio_titles.count("Fractionné"), 1)
                self.assertIn("Coupe premium", prio_titles)


if __name__ == "__main__":
    unittest.main()
