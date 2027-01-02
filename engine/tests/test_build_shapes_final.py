#!/usr/bin/env python3
"""Characterization of the build helpers whose hand-built dicts became typed shapes, and of the split functions.

Each case runs one builder on synthetic inputs (no network, no personal data) and the JSON of its output must stay
byte for byte the one recorded in `tests/golden/build_shapes_final.json` (key order included), before and after the
readability pass. Regenerate the golden file only from a commit whose behaviour is the reference:

    python3 -I tests/test_build_shapes_final.py --write-golden
    python3 -I tests/test_build_shapes_final.py
"""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import types
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import dates_fr  # noqa: E402
from core.dates_fr import date_fr as _date_fr  # noqa: E402

GOLDEN = ROOT / "tests" / "golden" / "build_shapes_final.json"

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {
    "sante": {"saisies": [], "course_objectif": {"distance_km": 10, "allure": "5:00"}},
    "sport": {"soccer": ["soccer", "foot"], "agenda": {"calendriers": []}},
    "foot": {
        "equipes": ["Stade Rennais"],
        "stades": {},
        "paris": {"actif": True, "seuil_value_pct": 5, "tolerance_pct": -4},
    },
    "themes": {"titres": {"sante": "Santé", "forme": "Forme"}},
}
_context.DAY_DATA = {"date": "2026-11-24", "themes": [], "tuiles": [], "paris_lecture": {}}
_context.WEB_DATA = {"tv": {"jours": []}}
_context.TITLES = {"sante": "Santé", "forme": "Forme"}
_context.INCIDENTS = []
_context.date_fr = _date_fr
_context.read_json = lambda name: {}
sys.modules.setdefault("build.context", _context)

from build import groceries, publishing, wealth  # noqa: E402
from build.admin import tiles as admin_tiles  # noqa: E402
from build.budget import bank as budget_bank  # noqa: E402
from build.budget.tracking import state as budget_tracking_state  # noqa: E402
from build.health import (  # noqa: E402
    health_daily,
    sports_agenda,
    sports_betting,
    theme_health,
    themes,
    workout_cards,
    workouts,
)
from core.models import serialize  # noqa: E402

TODAY = datetime.date(2026, 11, 24)


class _FixedDateTime(datetime.datetime):
    """`datetime.datetime.now()` pinned to the test day (10:00 UTC, naive in local use)."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> _FixedDateTime:
        base = cls(2026, 11, 24, 10, 0, tzinfo=datetime.UTC)
        return base.astimezone(tz) if tz else base.replace(tzinfo=None)


def _drive_orders() -> list[dict[str, Any]]:
    """Ten weekly Drive pickups with recurring, rare and hidden products."""
    orders = []
    for week in range(10):
        day = datetime.date(2026, 9, 12) + datetime.timedelta(days=7 * week + (week % 3))
        products = [{"nom": "Lait demi-écrémé bio 1L", "qte": 2 + week % 2}, {"nom": "Sac cabas réutilisable"}]
        if week % 2 == 0:
            products.append({"nom": "Pâtes complètes Panzani 500g", "qte": 1})
        if week in (0, 9):
            products.append({"nom": "Lessive liquide Ariel", "qte": 1})
        if week % 3 == 0:
            products.append({"nom": "Pommes Gala x6", "qte": 1})
        orders.append({"retrait": day.isoformat(), "produits": products})
    return orders


def _visible(name: str) -> bool:
    return "Sac" not in name


def case_drive_rhythm() -> Any:
    """`_compute_drive_rhythm_and_list` with a rhythm, with too few pickups, and without any order."""
    out = []
    for drive in (_drive_orders(), _drive_orders()[:2], []):
        last, rhythm, next_pickup, items = groceries._compute_drive_rhythm_and_list(
            drive, {"cadence_jours": 9, "retrait_jour": 5}, datetime.date(2026, 11, 23), TODAY, _visible
        )
        out.append([last, rhythm, next_pickup.isoformat(), serialize(items)])
    return out


def _health_window(weights: list[tuple[str, float]], rhr: list[int]) -> Any:
    days = []
    for offset in range(60, -1, -1):
        day = TODAY - datetime.timedelta(days=offset)
        entry: dict[str, Any] = {"date": day.isoformat()}
        if rhr:
            entry["fc_repos"] = rhr[offset % len(rhr)] + (4 if offset < 7 else 0)
        days.append(entry)
    for date, kg in weights:
        next(d for d in days if d["date"] == date)["poids_kg"] = kg
    return theme_health._HealthWindow(
        data={"jours": days},
        days=days,
        week_days=days[-7:],
        prev_days=days[-37:-7],
        sessions=[],
        today=TODAY,
    )


def case_resting_hr_and_weight() -> Any:
    """The resting heart rate and weight sections of the Santé reading (fresh, stale, single and no weigh-in)."""
    out = []
    for weights, rhr in (
        ([("2026-11-10", 72.4), ("2026-11-21", 71.9)], [52, 55, 53]),
        ([("2026-10-01", 73.0)], [50]),
        ([], []),
    ):
        acc = theme_health._HealthAccumulator()
        health_daily._add_resting_hr_section(_health_window(weights, rhr), acc)
        health_daily._add_weight_section(_health_window(weights, rhr), acc)
        out.append(serialize([acc.points, acc.kpis, acc.charts]))
    return out


def _run(date: str, km: float, minutes: float, **extra: Any) -> dict[str, Any]:
    return {"type": "Course", "date": date, "heure": "08:15", "distance_km": km, "duree_min": minutes, **extra}


def case_run_block_base() -> Any:
    """`_run_block_base` with and without a Garmin match and a place."""
    latest = _run(
        "2026-11-22",
        8.2,
        52.0,
        nom="Footing",
        fc_moy=139,
        energie_kcal=610,
        efforts=[{"nom": "1k", "s": 372}, {"nom": "Inconnu", "s": 9}],
        splits=[[1, 380]],
        lien="https://strava.example/1",
    )
    matched = {"fc_moy": 141, "fc_max": 165, "kcal": 620}
    return [
        workouts._run_block_base(latest, matched, 380.4, "dimanche matin", "Rennes"),
        workouts._run_block_base({**latest, "fc_moy": None}, None, 380.6, "dimanche", None),
    ]


def _week_days(today_index: int, plan: dict[int, str], done: set[int]) -> list[dict[str, Any]]:
    return [
        {
            "auj": index == today_index,
            "passe": index < today_index,
            "seance": plan.get(index),
            "cat": "muscu" if plan.get(index) == "Haut du corps" else "cardio" if plan.get(index) else None,
            "fait": index in done,
        }
        for index in range(7)
    ]


def case_today_card() -> Any:
    """`_build_today_card`: done, to do (adapted), rest with a next session, week over."""
    by_name = {
        "Haut du corps": {"cat": "muscu", "exercices": [{"nom": "Tractions"}, {"nom": "Pompes"}, {"nom": "Dips"}]},
        "Course facile": {"cat": "cardio", "detail": "30 min", "exercices": [{"nom": "6:30 à 6:45 min/km"}]},
    }
    plan = {1: "Haut du corps", 3: "Course facile"}
    adapted = _week_days(1, plan, set())
    adapted[1]["adapte"] = {"forme": "marche"}
    return [
        workouts._build_today_card(_week_days(1, plan, {1}), by_name),
        workouts._build_today_card(adapted, by_name),
        workouts._build_today_card(_week_days(2, plan, {1}), by_name),
        workouts._build_today_card(_week_days(5, plan, {1, 3}), by_name),
    ]


def case_session_plan() -> Any:
    """`session_plan` for a block session (bounds known and unknown) and a plan without steps."""
    sc = {
        "plan": {
            "etape": 5,
            "etapes": [
                {"nom": "Étape 1", "segments": [{"t": "echauffement", "min": 10}, {"t": "calme", "min": 5}]},
                {
                    "nom": "Étape 2",
                    "segments": [
                        {"t": "echauffement", "min": 10},
                        {"t": "bloc", "km": 1},
                        {"t": "pause", "min": 1.5},
                        {"t": "bloc", "km": 0.5},
                        {"t": "trot", "min": 4},
                        {"t": "calme", "min": 5},
                    ],
                },
            ],
        }
    }
    runs = [{"allure_s": 400, "fc": 140}, {"allure_s": 380, "fc": 150}, {"allure_s": 420, "fc": 200}]
    return [
        workout_cards.session_plan(sc, runs, [360, 375]),
        workout_cards.session_plan({"plan": {**sc["plan"], "etape": 0}}, [], None),
        workout_cards.session_plan({}, runs, None),
    ]


def case_session_summary_and_strength_meta() -> Any:
    """`_session_summary` and `_collect_strength_meta` of the session cards."""
    session = {"date": "2026-11-20", "duree_min": 45, "energie_kcal": 300, "nom": "Haut", "lien": "x"}
    exos = [
        {"cles": ["dos", "biceps"], "cles_secondaires": ["avant-bras", "dos"], "materiel": "Barre"},
        {"cles": ["pectoraux", "dos"], "cles_secondaires": ["triceps"], "materiel": "Barre"},
        {"cles": [], "materiel": "Élastique"},
    ]
    return [
        workout_cards._session_summary(session, {"kcal": 320, "fc_moy": 120, "te_libelle": "Base", "blocs": [1]}),
        workout_cards._session_summary(session, {}),
        workout_cards._collect_strength_meta(exos, 50),
        workout_cards._collect_strength_meta([], None),
    ]


def _health_theme() -> dict[str, Any]:
    point = {"ton": "info", "valeur": "1", "sous": "s", "texte": "t"}
    return {
        "id": "sante",
        "titre": "Santé",
        "resume": "r",
        "blocs": [
            {
                "type": "analyse",
                "sur_titre": "x",
                "titre": "y",
                "points": [{**point, "titre": t} for t in ("Pas.", "Course.", "Sommeil.", "Allure.", "Poids.")],
            },
            {
                "type": "kpis",
                "items": [
                    {"libelle": "Pas, moyenne 7 jours", "valeur": "8 000"},
                    {"libelle": "Calories actives, 7 jours", "valeur": "450"},
                    {"libelle": "Course, 4 semaines", "valeur": "42 km"},
                    {"libelle": "Entraînement, 7 jours", "valeur": "120 min"},
                ],
            },
            {"type": "journee", "titre": "Aujourd'hui"},
            {"type": "journee", "titre": "Hier", "note": "relevé ancien"},
            {"type": "deux", "blocs": [{"titre": "Pas par jour"}, {"titre": "Distance courue par jour"}]},
            {"type": "deux", "blocs": [{"titre": "Sommeil"}]},
            {
                "type": "programme",
                "aujourdhui": {"libelle": "Course facile", "etat": "a_faire", "cat": "cardio", "texte": "Footing."},
            },
            {"type": "note", "texte": "Sources."},
        ],
    }


def case_split_fitness() -> Any:
    """`split_fitness` with a program block, then without the KPIs that name the headline."""
    with (
        mock.patch.object(themes, "run_projection", return_value=None),
        mock.patch.object(themes, "run_slot", return_value=None),
    ):
        first = themes.split_fitness(_health_theme())
        bare = _health_theme()
        bare["blocs"] = [bare["blocs"][0], {"type": "kpis", "items": []}]
        second = themes.split_fitness(bare)
        none = themes.split_fitness(None)
    return [first, second, none]


def case_bet_item() -> Any:
    """`_build_bet_item` with a reading and the other operators' odds, then a bare proposal without odds."""
    prop = {
        "cle_match": 7,
        "titre": "Rennes - Lyon : Rennes gagne",
        "etiquette": "Cote favorable",
        "cote": 2.3,
        "operateur": "betclic",
        "marche": "1n2",
        "issue": "1",
        "cote_juste": 2.1,
        "ecart": 0.095,
        "p": 0.47,
        "puces": ["Confiance moyenne", "Forme"],
        "parties": [["Le pari", "Rennes à domicile"], ["Ce qui l'invaliderait", "Un carton rouge"]],
        "calcul": ["Source : Pinnacle sans marge"],
        "phrase_match": " Rennes reçoit Lyon. ",
        "a_verifier": "Les absents.",
        "source": "Betclic",
        "date": "2026-11-24",
        "lien": "https://example.org/p",
    }
    match = {"dom": "Rennes", "ext": "Lyon", "debut": "2026-11-24T21:00", "cotes": {"winamax": {"1n2": {"1": 2.25}}}}
    readings = {"7": {"analyse": "Premier.\n\nSecond.", "resume": "Lecture.", "a_verifier": "Gardien.", "sources": "L"}}
    bare = {**prop, "cle_match": 8, "cote": None, "etiquette": "Sans repère", "calcul": [], "puces": []}
    missing: list[str] = []
    return [
        sports_betting._build_bet_item(prop, readings, {7: match}, {}, missing),
        sports_betting._build_bet_item(bare, {}, {}, {}, missing),
        missing,
    ]


def _store_dir(files: dict[str, Any]) -> tempfile.TemporaryDirectory[str]:
    folder = tempfile.TemporaryDirectory()
    for name, payload in files.items():
        (Path(folder.name) / name).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return folder


def case_betting_block() -> Any:
    """`betting_block` from a synthetic paris.json, with proposals and empty."""
    prop = {
        "cle_match": 7,
        "titre": "Rennes - Lyon : Rennes gagne",
        "etiquette": "Cote favorable",
        "cote": 2.3,
        "operateur": "betclic",
        "puces": [],
        "parties": [],
        "calcul": [],
        "phrase_match": "Rennes reçoit Lyon.",
        "a_verifier": "Les absents.",
        "source": "Betclic",
        "date": "2026-11-24",
        "lien": "l",
    }
    out = []
    for paris in (
        {"date": "2026-11-24", "niveau": "journee", "releve_a": "2026-11-24T09:30", "propositions": [prop]},
        {"date": "2026-11-25", "niveau": "demain", "releve_a": "2026-11-24T09:30", "vide": "Site injoignable."},
    ):
        with (
            _store_dir({"paris.json": paris}) as folder,
            mock.patch.object(sports_betting, "store_path", lambda name, base=Path(folder): base / name),
        ):
            out.append(sports_betting.betting_block("2026-11-24"))
    return out


def _club(name: str, score: int | None = None) -> dict[str, Any]:
    return {"court": name, "logo": f"https://logos.example/{name}.png", "score": score}


def case_ligue1_block() -> Any:
    """`ligue1_block` with a standings table, then without one."""
    matches = [
        {
            "journee": 13,
            "etat": "fullTime",
            "debut": "2026-11-22T14:00:00Z",
            "domicile": _club("Rennes", 2),
            "exterieur": _club("Lyon", 1),
            "chaines": ["DAZN"],
        },
        {
            "journee": 13,
            "etat": "live",
            "en_direct": True,
            "minute": 63,
            "debut": "2026-11-24T19:00:00Z",
            "domicile": _club("Lens", 0),
            "exterieur": _club("Nice", 0),
        },
        {
            "journee": 14,
            "etat": "preMatch",
            "debut": "2026-11-29T20:00:00Z",
            "domicile": _club("Lille"),
            "exterieur": _club("Rennes"),
        },
    ]
    table = [
        {
            "rang": 1,
            "club": _club("Rennes"),
            "points": 28,
            "joues": 13,
            "v": 9,
            "n": 1,
            "d": 3,
            "buts": 25,
            "encaisses": 12,
            "diff": 13,
            "forme": "VVNVD",
        },
        {"rang": 2, "club": _club("Lens"), "points": 26, "joues": 12, "diff": 9, "forme": "VVVVV"},
    ]
    official = {"releve_a": "2026-11-24T09:00", "journees": 34, "matchs": matches, "classement": table}
    out = []
    for payload in (official, {**official, "classement": []}):
        with (
            _store_dir({"foot-l1.json": payload}) as folder,
            mock.patch.object(sports_agenda, "store_path", lambda name, base=Path(folder): base / name),
            mock.patch.object(datetime, "datetime", _FixedDateTime),
        ):
            out.append(sports_agenda.ligue1_block())
    return out


def case_reconnect_tile() -> Any:
    """The Outlook reconnection tile."""
    return admin_tiles._reconnect_tile()


def case_outlook_tiles() -> Any:
    """`outlook_tiles`: the expired session tile, then the mails to check with their sheet."""
    when = datetime.datetime(2026, 11, 24, 9, 20)
    rows = [
        {
            "folder": "junk",
            "verdict": "garder",
            "subject": "Facture",
            "sender": "EDF",
            "since": "lun. 23 nov.",
            "order": "2026-11-23T10:00",
            "confidence": 0.8,
            "reason": "facture",
        },
        {
            "folder": "inbox",
            "verdict": "spam",
            "subject": None,
            "sender": None,
            "since": None,
            "order": "",
            "confidence": None,
            "reason": None,
        },
    ]
    out = []
    for state in ({"echec": "Session Outlook expirée", "a_verifier": 0}, {"a_verifier": 3}):
        with (
            mock.patch.object(
                admin_tiles, "_freshest_outlook_state", return_value=(state, when, Path("/tmp/outlook/state.json"))
            ),
            mock.patch.object(admin_tiles, "outlook_waiting", return_value=([dict(r) for r in rows], when)),
            mock.patch.object(datetime, "datetime", _FixedDateTime),
        ):
            out.append(admin_tiles.outlook_tiles())
    return out


def case_direct_mail_item() -> Any:
    """`_direct_mail_item` of a reminder and of a parcel."""
    from build_pipeline import inbox

    reminder = {
        "categorie": "relance",
        "quand": "2026-11-23T08:00",
        "de": "Impots.gouv",
        "adresse": "a@b.fr",
        "objet": "Relance : votre déclaration " * 6,
        "lien": "https://mail.example/1",
    }
    parcel = {
        "categorie": "colis",
        "quand": "2026-11-22T18:00",
        "de": "Colissimo",
        "adresse": "c@d.fr",
        "objet": "Votre colis arrive",
    }
    return [inbox._direct_mail_item(reminder, "impots.gouv", 3), inbox._direct_mail_item(parcel, "colissimo", 12)]


def case_daily_knowledge() -> Any:
    """`_daily_knowledge`: a complete file, a file without date or source, a missing file."""
    from build_pipeline import tiles

    out = []
    for payload in ({"date": "2026-11-24", "items": [{"titre": "Savoir"}], "source": "Wikipédia"}, {}, None):
        with (
            _store_dir({} if payload is None else {"savoir.json": payload}) as folder,
            mock.patch.object(tiles, "store_path", lambda name, base=Path(folder): base / name),
        ):
            out.append(tiles._daily_knowledge())
    return out


def case_month_choices() -> Any:
    """Deferral month options of a December movement, with and without a recorded deferral."""
    return [
        budget_tracking_state._month_choices({"id": "a1", "date": "2026-12-03"}, {"a1": "2027-01"}),
        budget_tracking_state._month_choices({"date": "2026-06-30"}, {}),
    ]


def case_bank_shapes() -> Any:
    """`monthly_recurrence_since` and the parsed fallback of `_resolve_raw_movement`."""
    tx = {"date": "2026-11-05", "montant": -12.99, "libelle": "NETFLIX.COM"}
    past = [
        {"date": "2026-10-05", "montant": -12.99, "libelle": "NETFLIX.COM"},
        {"date": "2026-09-04", "montant": -12.99, "libelle": "NETFLIX.COM"},
        {"date": "2026-08-01", "montant": -12.99, "libelle": "NETFLIX.COM"},
    ]
    item = {
        "libelle": "Carrefour · Courses",
        "compte": "Courant (Boursorama)",
        "montant": -45.2,
        "quand": "lun. 3 nov.",
    }
    used: set[int] = set()
    return [
        budget_bank.monthly_recurrence_since(tx, past, datetime.date(2026, 1, 1)),
        budget_bank.monthly_recurrence_since(tx, past, datetime.date(2026, 9, 1)),
        budget_bank.monthly_recurrence_since(tx, [], datetime.date(2026, 1, 1)),
        budget_bank._resolve_raw_movement(item, [], used, TODAY),
        budget_bank._resolve_raw_movement({"libelle": "Virement"}, [], used, TODAY),
    ]


def case_light_version() -> Any:
    """`light_version` keeps the public themes and only the Missions part of Freelance."""
    day = {
        "date": "2026-11-24",
        "genere_a": "2026-11-24T08:00",
        "jour_libelle": "mardi 24 novembre",
        "sources": ["Gmail", "L'Équipe"],
        "themes": [
            {"id": "foot", "titre": "Foot", "resume": "x", "blocs": [{"type": "liens", "titre": "A lire"}]},
            {"id": "budget", "titre": "Budget", "blocs": []},
            {
                "id": "freelance",
                "titre": "Freelance",
                "resume": "y",
                "blocs": [{"type": "table", "partie": "missions"}, {"type": "kpis", "partie": "factures"}],
            },
        ],
    }
    return publishing.light_version(day)


def case_amortization() -> Any:
    """`build_amortization_schedule` of a deferred loan, a zero-rate loan and a plain loan."""
    return [
        wealth.build_amortization_schedule(
            {"capital": 10000, "taux": 1.2, "duree": 24, "differe": 6, "capital_differe": 50}
        ),
        wealth.build_amortization_schedule({"capital": 1200, "taux": 0.0, "duree": 12}),
        wealth.build_amortization_schedule({"capital": 5000, "taux": 3.5, "duree": 10}),
    ]


CASES: dict[str, Callable[[], Any]] = {
    name.removeprefix("case_"): value for name, value in dict(globals()).items() if name.startswith("case_")
}


def snapshot() -> dict[str, Any]:
    """Every case's output, as JSON-ready data."""
    with mock.patch.object(dates_fr, "paris_today", return_value=TODAY):
        return {name: json.loads(json.dumps(run(), ensure_ascii=False, default=str)) for name, run in CASES.items()}


class BuildShapesFinalTests(unittest.TestCase):
    def test_every_case_matches_the_golden_output(self) -> None:
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        current = snapshot()
        self.assertEqual(sorted(golden), sorted(current))
        for name, expected in golden.items():
            with self.subTest(case=name):
                self.assertEqual(
                    json.dumps(current[name], ensure_ascii=False), json.dumps(expected, ensure_ascii=False)
                )


if __name__ == "__main__":
    if "--write-golden" in sys.argv:
        GOLDEN.write_text(json.dumps(snapshot(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        sys.exit(0)
    unittest.main()
