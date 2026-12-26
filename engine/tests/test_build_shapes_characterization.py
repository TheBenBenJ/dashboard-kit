#!/usr/bin/env python3
"""Characterization test: freezes the wire dicts of the health, pacing and calendar builders, key order included.

The builders used to assemble these dicts by hand; they now go through dataclasses whose `to_dict()` must write
exactly the same keys, in the same order, with the same values. Every case runs on synthetic stores (no personal
data, no network) under a fixed clock (2026-11-24 08:30, Europe/Paris), and its JSON text (unsorted keys, so the
order counts) is compared with `tests/golden/build_shapes.json`, generated before the dataclasses replaced the dicts.
Regenerate deliberately with `python3 -I tests/test_build_shapes_characterization.py --update`.
"""

from __future__ import annotations

import atexit
import datetime
import json
import os
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

GOLDEN = ROOT / "tests" / "golden" / "build_shapes.json"
TODAY = datetime.date(2026, 11, 24)
NOW = datetime.datetime(2026, 11, 24, 8, 30)
HISTORY_DAYS = 45


_REAL_DATE, _REAL_DATETIME = datetime.date, datetime.datetime


class _DateMeta(type):
    """Keep `isinstance(x, datetime.date)` true for real dates while the class is patched."""

    def __instancecheck__(cls, instance: object) -> bool:
        return _REAL_DATE.__instancecheck__(instance)


class _DateTimeMeta(type):
    """Keep `isinstance(x, datetime.datetime)` true for real datetimes while the class is patched."""

    def __instancecheck__(cls, instance: object) -> bool:
        return _REAL_DATETIME.__instancecheck__(instance)


class _FixedDate(datetime.date, metaclass=_DateMeta):
    """`datetime.date` whose `today()` is the fixed test day."""

    @classmethod
    def today(cls) -> _FixedDate:
        return cls(TODAY.year, TODAY.month, TODAY.day)


class _FixedDateTime(datetime.datetime, metaclass=_DateTimeMeta):
    """`datetime.datetime` whose `now()` is the fixed test instant (naive, Paris wall clock)."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> _FixedDateTime:  # type: ignore[override]
        return cls(NOW.year, NOW.month, NOW.day, NOW.hour, NOW.minute)


def _iso(offset: int) -> str:
    """ISO date `offset` days before the fixed day."""
    return (TODAY - datetime.timedelta(days=offset)).isoformat()


def _garmin_day(offset: int) -> dict[str, Any]:
    """One synthetic Garmin day; the values move with the offset so every marker zone shows up."""
    wave = offset % 5
    day: dict[str, Any] = {
        "date": _iso(offset),
        "fc_repos": 52 + wave,
        "fc_sommeil": 55.0 + wave,
        "hrv_nuit": 78 - 3 * wave,
        "hrv_bas": 70,
        "hrv_haut": 90,
        "hrv_semaine": 80,
        "sommeil_h": 7.5 - 0.4 * wave,
        "sommeil_profond_h": 1.2 - 0.1 * wave,
        "sommeil_leger_h": 4.0,
        "sommeil_rem_h": 1.5,
        "score_sommeil": 82 - 4 * wave,
        "bb_recharge": 60 - 6 * wave,
        "body_battery_max": 90 - 5 * wave,
        "body_battery_min": 20 + wave,
        "body_battery_actuel": 70 - 8 * wave,
        "stress_sommeil": 14.0 + 2 * wave,
        "stress_moyen": 28 + wave,
        "resp_sommeil": 14.5 + 0.3 * wave,
        "min_plafond": [5, 12, 35, 0, 22][wave],
        "minutes_intenses": 20 + 7 * wave,
        "pas": 6000 + 900 * wave,
        "energie_kcal": 420 + 30 * wave,
        "energie_repos_kcal": 1650,
        "coucher": f"23:{10 + 7 * wave:02d}",
        "lever": f"07:{5 + 6 * wave:02d}",
        "besoin_sommeil_min": 480,
        "bb_courbe": [["01:00", 30 + wave], ["05:00", 60], ["09:00", 70 - wave]],
        "fc_2min": [["08:00", 70], ["08:02", 95 + wave], ["08:04", 142]],
        "fc_max": 150 + wave,
        "stress_heures": [["08:00", 20 + wave], ["09:00", 35], ["10:00", 41 - wave]],
        "spo2_moy": 95.4,
        "spo2_min": 89,
        "bb_depense": 55 + wave,
    }
    return day


def _garmin_store() -> dict[str, Any]:
    """Garmin store: the synthetic days (today without its Body Battery recharge), fitness figures and records."""
    days = {_iso(offset): _garmin_day(offset) for offset in range(HISTORY_DAYS)}
    days[_iso(0)].pop("bb_recharge")
    return {
        "jours": days,
        "forme": {
            "vo2max": 44,
            "pred_5k_s": 1690,
            "pred_10k_s": 3540,
            "pred_semi_s": 7900,
            "pred_marathon_s": 16800,
            "zones_fc": [0, 100, 120, 140, 160, 180],
        },
        "records": [
            {"type": "5 km", "valeur": 1720, "date": "2026-05-02"},
            {"type": "10 km", "valeur": 3600, "date": "2026-06-14"},
            {"type": "Plus longue sortie", "valeur": 12400, "date": "2026-07-01", "activite": "Sortie longue"},
        ],
        "activites": [],
    }


def _journal_store() -> dict[str, Any]:
    """Pacing journal: symptoms, a PEM day and notes on a few past days."""
    return {
        "jours": {
            _iso(1): {"fatigue": 2, "brouillard": 1, "ecran_h": 5},
            _iso(3): {"fatigue": 1, "mpe": True, "note": "lourd"},
            _iso(6): {"dos": 3, "tete": 2},
            _iso(9): {"fatigue": 0},
        }
    }


def _run_history_store() -> dict[str, Any]:
    """Runs every 3 days over 4 months, some cut short by stops, some near the heart-rate ceiling."""
    runs = []
    for k in range(40):
        meters = 4000 + 250 * (k % 9)
        moving = meters / 1000 * (375 + 3 * (k % 7))
        runs.append(
            {
                "id": f"r{k}",
                "date": _iso(3 * k + 1),
                "m": meters,
                "s": moving,
                "s_tot": moving * (1.15 if k % 6 == 0 else 1.02),
                "deniv": 10 * (k % 4),
                "fc": 132 + (k % 8),
            }
        )
    return {"courses": runs}


def _strength_store() -> dict[str, Any]:
    """Strength history: eight sessions four days apart, with their sets as text."""
    return {
        "seances": [
            {
                "id": f"m{k}",
                "date": _iso(4 * k + 2),
                "heure": "18:00",
                "nom": "Musculation",
                "duree_min": 30 + k,
                "kcal": 150 + 5 * k,
                "fc_moy": 110,
                "description": "x3 10RM squat 40kg\nx4 8RM rowing 30kg",
            }
            for k in range(8)
        ]
    }


def _treatments_store() -> dict[str, Any]:
    """Treatments store: a prescription, treatments, reminders, documents and the doctor dossier."""
    return {
        "maj": _iso(1),
        "alertes": {"pharmacie_j": 10, "medecin_j": 21},
        "pharmacie": {"nom": "Pharmacie du centre"},
        "dossier": {"titre": "Dossier", "sections": [{"titre": "Contexte", "points": ["p"]}], "rdv": {"points": ["q"]}},
        "reference": "REF-1",
        "rdv_motifs": ["médecin"],
        "ordonnances": [
            {
                "id": "o1",
                "prescripteur": "Dr A",
                "role": "généraliste",
                "date": "2026-09-01",
                "fin": _iso(-10),
                "renouvellements": 2,
                "delivrances": ["2026-09-02"],
                "detail": "3 mois",
            }
        ],
        "traitements": [
            {
                "id": "t1",
                "nom": "Remède alpha 10 mg",
                "classe": "classe A",
                "posologie": "1 le soir",
                "par_jour": 1,
                "ordonnance": "o1",
                "preparation_j": 2,
                "vigilance": "Pas d'alcool",
                "stock": {"le": _iso(5), "reste": 9},
            },
            {
                "id": "t2",
                "nom": "Remède beta",
                "classe": "classe B",
                "posologie": "2 par jour",
                "boite_jours": 30,
                "stock": {"le": _iso(2), "fraction": 0.5},
            },
            {"id": "t3", "nom": "Remède gamma", "classe": "C", "posologie": "au besoin", "stock": {}},
        ],
        "rappels": [
            {"id": "r1", "titre": "Appeler le cabinet", "court": "Cabinet", "a_partir_du": _iso(3)},
            {"id": "r2", "titre": "Envoyer le dossier", "fait": TODAY.isoformat(), "mail": "x@example.org"},
        ],
    }


def _agenda_store() -> dict[str, Any]:
    """Agenda store with one doctor's appointment five days ahead, travel time included."""
    event = {
        "titre": "Rendez-vous chez le médecin",
        "heure": "9:30",
        "lieu": "Cabinet",
        "trajet_min": 12,
        "depart": "09:10",
        "itineraire": "https://maps.example.org/?daddr=48.11,-1.68",
    }
    return {"genere_a": "2026-11-20T07:00:00", "jours": [{"date": _iso(-5), "evenements": [event]}]}


def _write_stores(data_dir: Path) -> None:
    """Write every synthetic store the builders read into `data_dir/stores`."""
    stores = data_dir / "stores"
    (stores / "jour.json").write_text(json.dumps({"date": TODAY.isoformat()}), encoding="utf-8")
    (stores / "garmin.json").write_text(json.dumps(_garmin_store()), encoding="utf-8")
    (stores / "pacing-journal.json").write_text(json.dumps(_journal_store()), encoding="utf-8")
    (stores / "sante.json").write_text(json.dumps({"jours": [], "seances": []}), encoding="utf-8")
    (stores / "courses-historique.json").write_text(json.dumps(_run_history_store()), encoding="utf-8")
    (stores / "muscu-historique.json").write_text(json.dumps(_strength_store()), encoding="utf-8")
    (stores / "traitements.json").write_text(json.dumps(_treatments_store()), encoding="utf-8")
    (stores / "agenda.json").write_text(json.dumps(_agenda_store()), encoding="utf-8")
    orders = {"commandes": [{"commande_le": f"{_iso(1)}T10:00:00", "retrait": _iso(-2), "total": 84.5}]}
    (stores / "courses-carrefour.json").write_text(json.dumps(orders), encoding="utf-8")


def _bootstrap() -> None:
    """Point DASHBOARD_DATA at a temporary tree of synthetic stores before `build.context` is imported."""
    if "build.context" in sys.modules:
        return
    boot = tempfile.TemporaryDirectory()
    atexit.register(boot.cleanup)
    data_dir = Path(boot.name) / "data"
    for sub in ("stores", "cache", "logs", "output"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    os.environ["DASHBOARD_DATA"] = str(data_dir)
    _write_stores(data_dir)


_bootstrap()

import build.pacing as pacing  # noqa: E402
from build.health import easy_hr, energy, garmin_enrich, post_run, recovery, running, strength, treatments  # noqa: E402


def _pacing_state() -> dict[str, Any]:
    """The pacing state recomputed from the synthetic stores."""
    pacing.reset_pacing_state()
    return pacing.refresh_pacing_state()


def _run_sessions() -> list[dict[str, Any]]:
    """Two earlier runs at a comparable pace and the run of two days ago, with kilometre splits."""
    splits = [{"m": 1000, "s": 380 + 4 * k, "fc": 128 + 3 * k} for k in range(6)]
    return [
        {"type": "Course", "date": _iso(20), "distance_km": 5.0, "duree_min": 32.0, "fc_moy": 131, "splits": splits},
        {"type": "Course", "date": _iso(9), "distance_km": 6.0, "duree_min": 39.0, "fc_moy": 134, "splits": splits},
        {"type": "Course", "date": _iso(2), "distance_km": 6.0, "duree_min": 39.5, "fc_moy": 139, "splits": splits},
    ]


def _run_block() -> dict[str, Any]:
    """One run of two days ago as the post-run reading receives it."""
    return {"date": _iso(2), "allure_s": 395, "fc_moy": 139, "te_libelle": "Base", "zones_fc_s": [0, 600, 900, 700]}


def _fitness_and_health_case() -> dict[str, Any]:
    """`enrich_garmin` on bare Health and Fitness themes, once the recovery day of an earlier case is dropped."""
    recovery.RECOVERY_DAY = None
    health: dict[str, Any] = {"blocs": [{"type": "kpis", "items": []}]}
    fitness: dict[str, Any] = {"blocs": [{"type": "analyse", "points": []}, {"type": "note", "texte": "n"}]}
    garmin_enrich.enrich_garmin(health, fitness)
    return {"sante": health, "forme": fitness}


def _conclusion_cases() -> dict[str, Any]:
    """`day_conclusion` for each heart state, then without an index (journal, window, heart), then with one."""
    state = _pacing_state()
    check = recovery.morning_check(state)
    index = recovery.recovery_index(state)
    latest = {"date": _iso(2), "estime": 150}
    out = {}
    for hr_state in ("vert", "ambre", "rouge"):
        effort = {"etat": hr_state, "derniere": latest, "base": 140, "verdict": "Pas récupéré"}
        out[hr_state] = recovery.day_conclusion(check, state, effort, index)
    no_index = {**index, "valeur": None}
    for journal in ("", "malaise noté hier"):
        for window in (None, {"depuis": _iso(1), "fin": _iso(-1), "cause": "effort"}):
            ix = {**no_index, "journal": journal}
            key = f"sans-indice:{journal or '-'}:{'fenetre' if window else '-'}"
            out[key] = recovery.day_conclusion(check, {**state, "fenetre": window}, {}, ix)
    for hr_state in ("ambre", "rouge"):
        effort = {"etat": hr_state, "derniere": latest, "base": 140, "verdict": "Pas récupéré"}
        ix = {**no_index, "journal": ""}
        out[f"sans-indice:coeur:{hr_state}"] = recovery.day_conclusion(check, {**state, "fenetre": None}, effort, ix)
    window = {"depuis": TODAY.isoformat(), "fin": _iso(-2), "cause": "effort"}
    for tone in ("vert", "ambre"):
        ix = {**index, "valeur": 85, "etat": tone, "plafond": None, "conclusion": "Journée normale"}
        out[f"indice:{tone}"] = recovery.day_conclusion(check, {**state, "fenetre": None}, {}, ix)
        out[f"indice:{tone}:fenetre"] = recovery.day_conclusion(check, {**state, "fenetre": window}, {}, ix)
    return out


def _adaptation_cases() -> dict[str, Any]:
    """`day_adaptation` for each running mode of the day."""
    base = {"ton": "ambre", "texte": "t", "raison": "r"}
    return {
        mode: recovery.day_adaptation({**base, "course": mode}, "Séance course facile")
        for mode in ("marche", "prudent", "raccourcie", None)
    }


def _health_cases() -> dict[str, Callable[[], Any]]:
    """Cases of `build/health`: post-run reading and recovery grid, morning check, index, conclusion, Garmin."""
    km_splits = [{"m": 1000, "s": 370 + 5 * k, "fc": 125 + 4 * k} for k in range(7)]
    flat_splits = [{"m": 1000, "s": 380, "fc": 130} for _ in range(7)]
    load_ctx = post_run._RunLoadContext(140, 30, 25, 25, False, pacing.PACING_STAGES["1"], {}, pacing)

    return {
        "post_run.drift": lambda: post_run._build_drift_point(km_splits),
        "post_run.no_drift": lambda: post_run._build_drift_point(flat_splits),
        "post_run.heart": lambda: post_run._build_heart_point(_run_block(), _run_sessions(), km_splits),
        "post_run.short_pace": lambda: post_run._build_base_pace_point(_run_block(), km_splits[:2], load_ctx),
        "post_run.tolerance": lambda: post_run._build_tolerance_point(
            _run_block(), _run_sessions(), _pacing_state(), load_ctx
        ),
        "post_run.symptom_cells": lambda: [
            post_run._symptom_cell(
                post_run._RecoveryContext(TODAY, TODAY, 3, {}, {}, None, {}, pacing),
                entry,
            )
            for entry in ({}, {"fatigue": 1}, {"fatigue": 3, "tete": 2})
        ],
        "post_run.pem_cells": lambda: [
            post_run._pem_cell({"mpe": True}, True),
            post_run._pem_cell({}, True),
            post_run._pem_cell({}, False),
        ],
        "post_run.run_reading": lambda: (
            _pacing_state(),
            post_run.run_reading(_run_block(), _run_sessions()),
        )[1],
        "post_run.recovery_block": lambda: (_pacing_state(), post_run.recovery_block(_iso(2)))[1],
        "recovery.morning_check": lambda: recovery.morning_check(_pacing_state()),
        "recovery.recovery_index": lambda: recovery.recovery_index(_pacing_state()),
        "recovery.conclusions": _conclusion_cases,
        "recovery.adaptations": _adaptation_cases,
        "easy_hr.pace_heart": lambda: [
            easy_hr.easy_pace_heart(session)
            for session in (
                {"distance_km": 1.0, "duree_min": 8},
                {"distance_km": 5.0, "duree_min": 32},
                {"distance_km": 5.0, "duree_min": 25, "fc_moy": 160},
                {"distance_km": 5.0, "duree_min": 40, "fc_moy": 130},
                {"distance_km": 5.0, "duree_min": 33, "fc_moy": 140},
                {"distance_km": 6.0, "duree_min": 39, "fc_moy": 139, "splits": km_splits},
            )
        ],
        "easy_hr.block": lambda: easy_hr.easy_heart_block(
            {"base": 140, "seuils": [146, 156], "etat": "vert"},
            {"check": {"etat": "repose"}, "conclusion": {"ton": "vert"}, "indice": {"valeur": 90}},
        ),
        "garmin_enrich.forme_and_health": _fitness_and_health_case,
    }


def _health_more_cases() -> dict[str, Callable[[], Any]]:
    """Cases of `build/health`: running index and records, strength, monthly energy, treatments."""

    def treatment_cases() -> dict[str, Any]:
        state = treatments.treatments_state()
        blocks = treatments.treatment_blocks(json.loads(json.dumps(state)))
        return {"state": state, "blocks": blocks}

    return {
        "running.index": running.running_index_block,
        "running.records": lambda: running.running_records_block(_run_sessions()),
        "strength.block": strength.strength_block,
        "strength.kcal_per_session": strength.kcal_per_session,
        "energy.monthly": lambda: energy.monthly_energy_spend(_garmin_store()["jours"]),
        "energy.estimated_days": lambda: energy.estimated_energy_days(
            [{"date": _iso(k), "pas": 8000 + 100 * k, "appareil_pas": "iphone"} for k in range(1, 6)],
            _run_sessions(),
            [_iso(k) for k in range(1, 6)],
        ),
        "treatments": treatment_cases,
    }


def _pacing_cases() -> dict[str, Callable[[], Any]]:
    """Cases of `build/pacing/__init__.py`: the whole pacing state, night baselines and markers, the post-effort
    window."""
    garmin_days = _garmin_store()["jours"]

    def window_cases() -> list[Any]:
        state = _pacing_state()
        return [pacing._active_post_effort_window(state["jours"], days) for days in (1, 2, 4, 6)]

    return {
        "pacing.state": _pacing_state,
        "pacing.night_baselines": lambda: [pacing.night_baselines(garmin_days, _iso(k)) for k in (0, 10, 40)],
        "pacing.morning_markers": lambda: (
            [
                pacing.morning_markers(garmin_days[_iso(k)], 54.0, pacing.night_baselines(garmin_days, _iso(k)))
                for k in range(5)
            ]
            + [pacing.morning_markers({**garmin_days[_iso(1)], "bb_recharge": None}, None, {})]
        ),
        "pacing.windows": window_cases,
        "pacing.trends_empty": lambda: pacing._build_recovery_trends({}, None, TODAY),
    }


def _weather() -> dict[str, Any]:
    """Weather of Rennes for today and tomorrow, hour by hour."""
    hours = [{"h": f"{h:02d}:00", "t": 6 + h // 3, "p": (h * 7) % 60, "vent": 10 + h % 15} for h in range(6, 23)]
    day = {"tmin": 3, "tmax": 11, "libelle": "Averses", "pluie_pct": 60, "lever": "08:12", "coucher": "17:05"}
    return {
        "ville": "Lyon",
        "releve_a": "07:40",
        "jours": [
            {"date": TODAY.isoformat(), **day, "heures": hours},
            {"date": _iso(-1), **day, "tmax": 9, "heures": hours},
        ],
    }


def _home_figure_themes() -> list[dict[str, Any]]:
    """Pacing, Health, Budget and Wealth KPIs of the home banner, with a same-label decoy in Fitness."""
    bars = {
        "type": "barres",
        "vals": [70, 74, 86],
        "titre": "Indice de récupération, 14 jours",
        "titres": ["a", "b", "c"],
    }
    return [
        {"id": "forme", "blocs": [{"type": "kpis", "items": [{"libelle": "FC au repos", "valeur": "99 bpm"}]}]},
        {
            "id": "pacing",
            "blocs": [
                {
                    "type": "kpis",
                    "items": [
                        {
                            "libelle": "Récupération",
                            "valeur": "86 / 100",
                            "note": "n",
                            "ico": "rk-lever",
                            "teinte": "d-energie",
                            "visuel": bars,
                        }
                    ],
                }
            ],
        },
        {
            "id": "sante",
            "blocs": [{"type": "kpis", "items": [{"libelle": "FC au repos", "valeur": "53 bpm", "teinte": "d-coeur"}]}],
        },
        {
            "id": "budget",
            "blocs": [
                {
                    "type": "kpis",
                    "items": [
                        {"libelle": "Épargne du mois dernier", "valeur": "4 087 €", "note": "n", "teinte": "rk-vert"}
                    ],
                }
            ],
        },
        {
            "id": "patrimoine",
            "blocs": [
                {
                    "type": "kpis",
                    "items": [
                        {
                            "libelle": "Patrimoine net",
                            "valeur": "134 080 €",
                            "teinte": "rk-c-violet",
                            "sans_visuel": True,
                        }
                    ],
                }
            ],
        },
    ]


def _calendar_kpi_themes() -> list[dict[str, Any]]:
    """Budget, Health, Fitness, Groceries and Freelance themes carrying the figures the calendar picks."""
    return [
        {
            "id": "budget",
            "blocs": [{"type": "kpis", "items": [{"libelle": "Marge par jour", "valeur": "12 €", "note": "n"}]}],
        },
        {
            "id": "sante",
            "blocs": [
                {
                    "type": "kpis",
                    "items": [
                        {"libelle": "Pas, moyenne 7 jours", "valeur": "7 000"},
                        {"libelle": "Body Battery", "valeur": "60", "note": "matin"},
                    ],
                }
            ],
        },
        {
            "id": "forme",
            "blocs": [{"type": "kpis", "items": [{"libelle": "Course facile", "valeur": "6:30", "note": "x"}]}],
        },
        {
            "id": "courses",
            "blocs": [
                {
                    "type": "jalons",
                    "items": [{"titre": "Drive (samedi)", "quand": "samedi", "etat": "ok", "date": _iso(-4)}],
                }
            ],
        },
        {
            "id": "freelance",
            "blocs": [{"type": "analyse", "points": [{"titre": "Avancement.", "texte": "3 sur 5, bien. Suite ici"}]}],
        },
    ]


def _calendar_cases() -> dict[str, Callable[[], Any]]:
    """Cases of `build/calendar/__init__.py`: weather, run slot and projection, weekly tasks, figures, home card,
    strip."""
    import build.calendar as calendar

    tasks_cfg = {
        "items": [
            {"cle": "courses", "libelle": "Courses", "auto": "carrefour"},
            {"cle": "t-1", "libelle": "Papiers", "ponctuelle_semaine": "2026-W48"},
            {"cle": "t-2", "libelle": "Dossier", "jusqua_fait": True, "echeance": "2026-12-01"},
            {"cle": "t-3", "libelle": "Sans date", "jusqua_fait": True},
        ]
    }
    mails_cfg = {"traites": [{"cle": "tache:2026-W48:t-1"}]}
    kpi_themes = _calendar_kpi_themes()

    def with_context(build: Callable[[], Any]) -> Callable[[], Any]:
        def run() -> Any:
            config = {**calendar.CONFIG, "taches_semaine": tasks_cfg, "mails": mails_cfg, "prenom": "Ben"}
            config["sante"] = {**config.get("sante", {}), "course_objectif": {"distance_km": 10, "allure": "5:45"}}
            with (
                mock.patch.object(calendar, "WEB_DATA", {"meteo": _weather()}),
                mock.patch.object(calendar, "CONFIG", config),
                mock.patch.object(calendar, "DAY_DATA", {"date": TODAY.isoformat()}),
            ):
                return build()

        return run

    blocks = {theme["id"]: theme["blocs"] for theme in kpi_themes}
    return {
        "calendar.today_weather": with_context(calendar.today_weather),
        "calendar.run_projection": with_context(calendar.run_projection),
        "calendar.week_tasks": with_context(calendar.week_tasks),
        "calendar.today_figures": with_context(lambda: calendar.today_figures(kpi_themes + _home_figure_themes())),
        "calendar.daily_figure": with_context(
            lambda: [calendar._pick_daily_figure(blocks, TODAY + datetime.timedelta(days=k)) for k in range(4)]
        ),
        "calendar.today_overview": with_context(lambda: calendar.today_overview(kpi_themes)),
        "calendar.week_overview": with_context(lambda: calendar.week_overview(kpi_themes)),
    }


def _sport_agenda_france() -> dict[str, Any]:
    """France national team: two coming matches, three past ones (scores as numbers, as texts, missing)."""
    return {
        "a_venir": [
            {"debut": "2026-11-27T19:45:00Z", "domicile": "France", "exterieur": "Spain", "competition": "x"},
            {"debut": "2026-12-03T20:00:00Z", "domicile": "Germany", "exterieur": "France", "ville": "Munich"},
        ],
        "derniers": [
            {"debut": "2026-11-15T20:00:00Z", "domicile": "France", "exterieur": "Italy", "score": [2, 1]},
            {"debut": "2026-11-10T20:00:00Z", "domicile": "Norway", "exterieur": "France", "score": ["1", "1"]},
            {"debut": "2026-11-05T20:00:00Z", "domicile": "France", "exterieur": "Peru", "score": []},
        ],
    }


def _sport_agenda_f1() -> dict[str, Any]:
    """Formula 1: three grands prix, the last one with its podium, and the drivers' standings."""
    return {
        "courses": [
            {
                "nom": "Abu Dhabi Grand Prix",
                "debut": "2026-12-06T13:00:00Z",
                "manche": 24,
                "drapeau": "ae.png",
                "circuit": "Yas Marina",
                "ville": "Abu Dhabi",
                "seances": [{"nom": "Qualifications", "debut": "2026-12-05T14:00:00Z"}],
            },
            {"nom": "Qatar Grand Prix", "debut": "2026-11-29T16:00:00Z", "manche": 23},
            {"nom": "Las Vegas Grand Prix", "debut": "2026-11-22T04:00:00Z", "manche": 22},
        ],
        "dernier": {
            "nom": "Las Vegas Grand Prix",
            "debut": "2026-11-22T04:00:00Z",
            "manche": 22,
            "podium": ["Max Verstappen", "Lando Norris", "Pierre Gasly"],
        },
        "classement": {
            "manche": 22,
            "pilotes": [{"nom": f"P{k}", "points": 300 - 10 * k} for k in range(8)]
            + [{"nom": "Pierre Gasly", "francais": True, "points": 50}],
        },
    }


def _sport_agenda_mma() -> dict[str, Any]:
    """MMA: a coming evening with a title fight and a past one with its results (one fighter object reused)."""
    fighter = {"nom": "Jean Dupont", "court": "Dupont", "drapeau": "fr.png", "francais": True, "pays": "France"}
    rival = {"nom": "John Smith", "court": "Smith", "drapeau": "us.png", "pays": "United States", "vainqueur": True}
    return {
        "suivis": ["Jean Dupont"],
        "evenements": [
            {
                "org": "UFC",
                "nom": "UFC 330: Dupont vs. Smith",
                "debut": "2026-11-29T03:00:00Z",
                "ville": "Paris",
                "combats": [
                    {
                        "debut": "2026-11-29T05:00:00Z",
                        "categorie": "Lightweight",
                        "titre": True,
                        "principal": True,
                        "combattants": [rival, fighter],
                    },
                    {
                        "debut": "2026-11-29T04:30:00Z",
                        "categorie": "Women's Flyweight",
                        "combattants": [fighter, rival],
                    },
                ],
            },
        ],
        "resultats": [
            {
                "nom": "UFC Fight Night: A vs. B",
                "debut": "2026-11-16T02:00:00Z",
                "combats": [
                    {
                        "categorie": "Welterweight",
                        "resultat": {"methode": "KO/TKO", "detail": "Punches", "reprise": 2, "temps": "3:12"},
                        "combattants": [fighter, rival],
                    },
                    {
                        "resultat": {"methode": "Decision - Unanimous", "reprise": 3, "temps": "5:00"},
                        "combattants": [{**fighter}, {**rival, "vainqueur": False}],
                    },
                    {"resultat": {}, "combattants": [fighter, rival]},
                ],
            },
        ],
    }


def _sport_agenda() -> dict[str, Any]:
    """Synthetic ESPN/Jolpica agenda: France matches, grands prix with a podium and standings, MMA evenings."""
    return {"bleus": _sport_agenda_france(), "f1": _sport_agenda_f1(), "mma": _sport_agenda_mma()}


def _sport_cases() -> dict[str, Callable[[], Any]]:
    """Cases of `build/health/sports_agenda.py`: the France, Formula 1 and MMA blocks and their KPIs."""
    from build.health import sports_agenda

    now = datetime.datetime(2026, 11, 24, 7, 30, tzinfo=datetime.UTC)
    agenda = _sport_agenda()
    return {
        "sports.bleus": lambda: sports_agenda.bleus_agenda_block(agenda["bleus"], now),
        "sports.f1": lambda: sports_agenda.f1_agenda_block(agenda["f1"], now),
        "sports.f1_past_only": lambda: sports_agenda.f1_agenda_block({**agenda["f1"], "courses": []}, now),
        "sports.mma": lambda: sports_agenda.mma_agenda_block(agenda["mma"], now),
    }


def _cases() -> dict[str, Callable[[], Any]]:
    """Every case of every builder family, by name."""
    return {**_health_cases(), **_health_more_cases(), **_pacing_cases(), **_calendar_cases(), **_sport_cases()}


def _run_case(case: Callable[[], Any]) -> str:
    """Run one case under the fixed clock and return its JSON text, key order kept."""
    with (
        mock.patch("datetime.date", _FixedDate),
        mock.patch("datetime.datetime", _FixedDateTime),
        mock.patch.object(pacing, "paris_now", return_value=NOW),
    ):
        return json.dumps(case(), ensure_ascii=False, indent=1)


def _actual() -> dict[str, str]:
    """JSON text of every case, by name."""
    return {name: _run_case(case) for name, case in _cases().items()}


class BuildShapesCharacterizationTests(unittest.TestCase):
    """Every builder case compared with its golden JSON text, key order included."""

    def test_every_case_matches_the_golden_json_text(self) -> None:
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        actual = _actual()
        self.assertEqual(sorted(actual), sorted(golden))
        for name, text in actual.items():
            with self.subTest(case=name):
                self.assertEqual(text, golden[name])


if __name__ == "__main__":
    if "--update" in sys.argv:
        GOLDEN.write_text(json.dumps(_actual(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        sys.stdout.write(f"wrote {GOLDEN}\n")
    else:
        unittest.main()
