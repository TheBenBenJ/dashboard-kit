"""Synthetic fixtures of test_brief_data_baseline.py: config, day, web data and stores (not a test module).

Everything is made up (no personal data, no network). The day, the web data and the stores are the files of
`fixtures/stores/`, the same ones `tools/dev_data.py` installs in a worktree: one set of fixtures for the tests and
for development. Import it only AFTER the baseline test has pointed
DASHBOARD_DATA at a temporary folder, because `core` resolves its paths at import time.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import core.budget_categories

FIXTURE_STORES = Path(__file__).resolve().parent.parent / "fixtures" / "stores"


def _synthetic_budget_config() -> dict[str, Any]:
    """Return synthetic budget and market lines config."""
    return {
        "seuil_alerte_jour_pct": 2.5,
        "lignes": [
            {"nom": "MSCI World", "symbole": "CW8.PA", "classe": "ETF", "mensualite": 350, "devise": "EUR"},
            {"nom": "Bitcoin", "symbole": "BTC-EUR", "classe": "Crypto", "mensualite": 150, "devise": "EUR"},
        ],
        "budget": {
            "annonces": {"total": 1400, "Logement": 900},
            "postes": [
                {
                    "libelle": "Loyer synthétique",
                    "groupe": "Logement",
                    "jour": 5,
                    "montant": 900,
                    "organisme": "Bailleur",
                },
                {"libelle": "Électricité", "groupe": "Logement", "jour": 12, "montant": 95, "organisme": "EDF"},
                {
                    "libelle": "Internet fibre",
                    "groupe": "Abonnements",
                    "jour": 18,
                    "montant": 35,
                    "organisme": "Orange",
                },
                {
                    "libelle": "Mutuelle santé",
                    "groupe": "Santé et bien-être",
                    "jour": 26,
                    "montant": 65,
                    "organisme": "Alan",
                },
                {
                    "libelle": "Épargne mensuelle",
                    "groupe": "Épargne Revolut",
                    "jour": 2,
                    "montant": 300,
                    "hors_total": True,
                    "motif": "épargne",
                },
            ],
            "suivi": {
                "depuis": "2026-10-01",
                "enveloppes": [
                    {"nom": "Courses", "mois": 400, "categories": ["Alimentation"]},
                    {"nom": "Sorties et loisirs", "mois": 160, "categories": ["Loisirs"]},
                    {"nom": "Shopping", "mois": 100, "categories": ["Achats"], "sans_limite": False},
                ],
                "categories_hors": ["Impôts", "Virements internes"],
                "exclus": ["Virement interne"],
            },
        },
    }


def _synthetic_wealth_and_loans_config() -> tuple[dict[str, Any], dict[str, Any]]:
    """Return synthetic loan and wealth configs."""
    loan = {
        "debut": "2023-06",
        "jour_echeance": 5,
        "banque": "Crédit Agricole",
        "operation": {"total": 220000, "apport": 30000},
        "prets": [
            {
                "nom": "Prêt principal",
                "court": "Principal",
                "capital": 150000,
                "taux": 2.9,
                "duree": 240,
                "couleur": "serie-1",
            },
            {
                "nom": "Prêt palier",
                "court": "Palier 15 ans",
                "capital": 70000,
                "taux": 2.2,
                "duree": 180,
                "couleur": "serie-3",
            },
        ],
    }
    wealth = {
        "immobilier": {
            "libelle": "Appartement synthétique",
            "valeur": 260000,
            "fourchette": [245000, 275000],
            "source": "MeilleursAgents",
            "date": "2026-10-15",
            "surface_m2": 62,
            "prix_m2": 4194,
            "fiabilite": "bonne",
        },
        "epargne": {"libelle": "Livrets synthétiques", "valeur": 32000},
        "placements": {"libelle": "PEA et crypto", "valeur": 18500},
        "biens_usage": [{"nom": "Peugeot 208", "valeur": 14000}],
        "benchmark": {
            "tranche": "30-39 ans",
            "patrimoine_median": 55000,
            "patrimoine_moyen": [95000, 125000],
            "epargne_mediane": 14000,
            "source": "INSEE synthétique",
        },
    }
    return loan, wealth


def _synthetic_config_themes() -> dict:
    """Fixture entry `themes` of `synthetic_config`."""
    return {
        "ordre": [
            "a-traiter",
            "finances",
            "freelance",
            "missions",
            "budget",
            "foot",
            "actu",
            "sante",
            "forme",
            "pacing",
            "courses",
            "patrimoine",
            "emprunt",
            "papiers",
            "maison",
            "voiture",
            "deplacements",
            "musique",
            "notes",
        ],
        "titres": {
            "a-traiter": "À traiter",
            "finances": "Finances",
            "freelance": "Freelance",
            "missions": "Missions",
            "budget": "Budget",
            "foot": "Sport",
            "actu": "Actu",
            "sante": "Santé",
            "forme": "Forme",
            "pacing": "Pacing",
            "courses": "Courses",
            "patrimoine": "Patrimoine",
            "emprunt": "Emprunt",
            "papiers": "Papiers",
            "maison": "Maison",
            "voiture": "Voiture",
            "deplacements": "Déplacements",
            "musique": "Musique",
            "notes": "Notes",
        },
    }


def _synthetic_config_groceries() -> dict:
    """Fixture entry `courses` of `synthetic_config`."""
    return {
        "carrefour": {
            "rythme_j": 7,
            "commander_avant": "15:00",
            "lien": "https://example.test/drive",
            "exclus": [],
        },
        "hellofresh": {"actif": False, "depuis": "2026-11-15", "prix_box": 45.0},
        "prepmymeal": {"prix_repas": 9.5},
    }


def synthetic_config(icloud_dir: Path) -> dict[str, Any]:
    """Build a 100% synthetic CONFIG dict covering every Dashboard theme."""
    loan, wealth = _synthetic_wealth_and_loans_config()
    cfg: dict[str, Any] = {
        "page": {"jours_archives": 7},
        "themes": _synthetic_config_themes(),
        "mails": {"traites_jours": 21, "traites": [], "ignores": []},
        "freelance": {
            "titre": "Suivi Freelance Synthétique",
            "onglet": "2026",
            "lien": "https://example.test/sheet",
        },
        "missions": {"tjm_actuel": 550},
        "finances": _synthetic_budget_config(),
        "emprunt": loan,
        "patrimoine": wealth,
        "foot": {
            "clubs_suivis": ["Stade Rennais", "Arsenal"],
            "stades": {},
            "paris": {"seuil_value_pct": 3, "tolerance_pct": -5},
        },
        "pacing": {
            "plafond_fc": 140,
            "palier": "1",
            "palier_depuis": "2026-11-01",
            "seuil_charge_min": 30,
            "seuil_ecran_h": 7,
            "jours_palier": 21,
            "fenetre_jours": 2,
        },
        "sante": {
            "traitements": {
                "alerte_pharmacie_j": 10,
                "alerte_medecin_j": 21,
                "rdv": [{"date": "2026-12-03", "qui": "Dr Synthétique", "motif": "Renouvellement"}],
            }
        },
        "sport": {"jours_repos_hebdo": 2},
        "courses": _synthetic_config_groceries(),
        "papiers": {"racine": str(icloud_dir), "index_minutes": 10},
        "maison": {"dossier": "Maison"},
        "voiture": {"modele": "Peugeot 208"},
        "taches_semaine": {"items": [{"cle": "demo-t1", "libelle": "Faire un point budget"}]},
    }
    core.budget_categories.normalize_fixed_charges(cfg["finances"]["budget"]["postes"])
    core.budget_categories.add_shared_health_envelope(
        core.budget_categories.drop_removed_envelopes(cfg["finances"]["budget"]["suivi"])
    )
    return cfg


def _fixture(name: str) -> Any:
    """One store of `fixtures/stores/`, as written on the anchor day (the baseline test runs on that day)."""
    return json.loads((FIXTURE_STORES / name).read_text(encoding="utf-8"))


def synthetic_day() -> dict[str, Any]:
    """The day written by write_brief.py (`jour.json` of the fixtures)."""
    return _fixture("jour.json")


def synthetic_web_data() -> dict[str, Any]:
    """Quotes, feeds, weather and TV guide (`web-data.json` of the fixtures)."""
    return _fixture("web-data.json")


def write_stores(stores: Path) -> None:
    """Copy every store of the fixtures into `stores` unchanged (the same files `tools/dev_data.py` installs)."""
    stores.mkdir(parents=True, exist_ok=True)
    for fixture in sorted(FIXTURE_STORES.iterdir()):
        shutil.copyfile(fixture, stores / fixture.name)
