"""Demo data of the captures: a demo day, without any personal data."""

from __future__ import annotations

import datetime
import importlib.util
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


# Demo figures, all invented: a month's spending by item, a week of activity, a trend, a week of recovery readings.
DEMO_SPEND_BY_ITEM_EUR = {"Courses": 520, "Maison": 410, "Loisirs": 320}
DEMO_WEEK_ACTIVITY_MINUTES = [35, 0, 45, 20, 0, 50, 30]
DEMO_TREND_TARGET_MINUTES = 120  # the reference line of the 4-week trend
DEMO_TREND_WEEKLY_MINUTES = [["S1", 110], ["S2", 135], ["S3", 125], ["S4", 140]]
DEMO_SESSION_MINUTES = [35, 45, 50]
DEMO_HRV_MS = [61, 64, 59, 66, 62, 65, 67]
DEMO_RESTING_HR_BPM = [49, 48, 50, 47, 48, 47, 47]
DEMO_SLEEP_HOURS = [6.8, 7.2, 6.5, 7.1, 6.9, 7.4, 6.5]
DEMO_REFERENCE_RESTING_HR_BPM = 50
DEMO_HRV_RANGE_MS = [55, 70]
DEMO_HRV_AVERAGE_MS = 62
DEMO_RECOVERY_SCORE = 72
# Demo treatments: (units left, days left).
DEMO_TREATMENT_A_UNITS_LEFT = 5
DEMO_TREATMENT_A_DAYS_LEFT = 6
DEMO_TREATMENT_B_UNITS_LEFT = 12
DEMO_TREATMENT_B_DAYS_LEFT = 13
DEMO_TREATMENT_C_UNITS_LEFT = 45
DEMO_TREATMENT_C_DAYS_LEFT = 46
DEMO_SPEND_COLORS = ("serie-1", "serie-3", "cat-4")  # names of CSS variables, as in the wire data


def _demo_spend_segments() -> list[dict[str, Any]]:
    """The ring/breakdown segments of the demo spending, in the wire shape (a fresh list each call)."""
    return [
        {"nom": name, "valeur": amount, "couleur": color}
        for (name, amount), color in zip(DEMO_SPEND_BY_ITEM_EUR.items(), DEMO_SPEND_COLORS, strict=True)
    ]


def _demo_shared_charts() -> dict[str, Any]:
    deux_synthese = {
        "type": "deux",
        "blocs": [
            {
                "type": "anneau",
                "titre": "Répartition du mois",
                "sous_titre": "Données de démonstration",
                "unite": "€",
                "centre": "1 250 €",
                "centre_sous": "sur 1 800 €",
                "segments": _demo_spend_segments(),
                "note": "Exemple de bloc anneau dans une grille .deux.",
            },
            {
                "type": "barres",
                "titre": "Activité sur 7 jours",
                "sous_titre": "Données de démonstration",
                "unite": "min",
                "categories": ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"],
                "series": [{"nom": "Minutes", "couleur": "serie-1", "valeurs": list(DEMO_WEEK_ACTIVITY_MINUTES)}],
            },
        ],
    }
    return deux_synthese


def _demo_revenue_rings() -> dict[str, Any]:
    """The two ring shapes of the Freelance tab: a progress on its track and a breakdown in four parts."""
    return {
        "type": "deux",
        "blocs": [
            {
                "type": "anneau",
                "titre": "Avancement de démonstration",
                "unite": "€",
                "total": 50000,
                "centre": "88 %",
                "centre_sous": "de l'année",
                "segments": [
                    {"nom": "Facturé", "valeur": 44000, "couleur": "serie-1"},
                    {"nom": "Reste prévu", "valeur": 6000, "couleur": "surface-2"},
                ],
            },
            {
                "type": "repartition",
                "titre": "Où partent 100 € de démonstration",
                "unite": "€",
                "segments": [
                    {"nom": "Revenu net", "valeur": 56, "couleur": "cat-3"},
                    {"nom": "Charges sociales", "valeur": 25, "couleur": "cat-1"},
                    {"nom": "Impôt", "valeur": 17, "couleur": "cat-2"},
                    {"nom": "CFE", "valeur": 2, "couleur": "cat-4"},
                ],
            },
        ],
    }


def _demo_home_theme(shared_charts: dict[str, Any]) -> dict[str, Any]:
    accueil = {
        "id": "accueil",
        "titre": "Accueil",
        "resume": None,
        "blocs": [
            {
                "type": "kpis",
                "items": [
                    {"libelle": "Semaine", "valeur": "3 séances", "note": "objectif atteint"},
                    {"libelle": "Budget", "valeur": "69 %", "note": "1 250 / 1 800 €"},
                    {"libelle": "À traiter", "valeur": "2 éléments", "note": "aucune urgence"},
                ],
            },
            {
                "type": "analyse",
                "sur_titre": "Synthèse",
                "titre": "Aperçu de démonstration",
                "points": [
                    {
                        "ton": "positif",
                        "titre": "Rythme régulier",
                        "texte": "Trois créneaux calmes cette semaine, sans pic de charge.",
                        "ico": "ok",
                        "teinte": "bleu",
                    },
                    {
                        "ton": "neutre",
                        "titre": "Rappel",
                        "texte": "Vérifier le rendu à 1440 px et 390 px, en mode clair et sombre.",
                        "ico": "info",
                        "teinte": "gris",
                    },
                ],
            },
            shared_charts,
            _demo_revenue_rings(),
            {
                "type": "items",
                "titre": "À traiter",
                "note": "Exemples fictifs",
                "items": [
                    {
                        "cle": "demo-1",
                        "titre": "Valider la maquette du tableau",
                        "meta": "Aujourd'hui",
                        "priorite": "haute",
                    },
                    {"cle": "demo-2", "titre": "Relire le compte-rendu", "meta": "Demain", "priorite": "normale"},
                ],
            },
            {"type": "note", "texte": "Page générée avec --demo-jour (aucune donnée personnelle)."},
        ],
    }
    return accueil


def _demo_fitness_theme(shared_charts: dict[str, Any]) -> dict[str, Any]:
    forme = {
        "id": "forme",
        "titre": "Forme",
        "resume": None,
        "blocs": [
            {
                "type": "kpis",
                "items": [
                    {"libelle": "Distance", "valeur": "18,4 km", "note": "sur 7 jours"},
                    {"libelle": "Séances", "valeur": "3", "note": "2 courses · 1 renfo"},
                    {"libelle": "Repos", "valeur": "48 h", "note": "fenêtre respectée"},
                ],
            },
            shared_charts,
            {
                "type": "deux",
                "blocs": [
                    {
                        "type": "lignes",
                        "titre": "Tendance 4 semaines",
                        "sous_titre": "Minutes actives",
                        "repere": DEMO_TREND_TARGET_MINUTES,
                        "series": [
                            {
                                "nom": "Semaine",
                                "couleur": "serie-1",
                                "points": [list(point) for point in DEMO_TREND_WEEKLY_MINUTES],
                            }
                        ],
                    },
                    {
                        "type": "barres",
                        "titre": "Séances par jour",
                        "sous_titre": "Minutes",
                        "unite": "min",
                        "categories": ["Lun", "Mer", "Sam"],
                        "series": [{"nom": "Durée", "couleur": "serie-1", "valeurs": list(DEMO_SESSION_MINUTES)}],
                    },
                ],
            },
        ],
    }
    return forme


def _demo_budget_theme() -> dict[str, Any]:
    budget = {
        "id": "budget",
        "titre": "Budget",
        "resume": None,
        "blocs": [
            {
                "type": "kpis",
                "items": [
                    {"libelle": "Dépensé", "valeur": "1 250 €", "note": "mois en cours"},
                    {"libelle": "Reste", "valeur": "550 €", "note": "sur 1 800 €"},
                ],
            },
            {
                "type": "deux",
                "blocs": [
                    {
                        "type": "table",
                        "titre": "Postes principaux",
                        "colonnes": [{"libelle": "Catégorie"}, {"libelle": "Montant"}, {"libelle": "Part"}],
                        "lignes": [
                            ["Courses", "520 €", "42 %"],
                            ["Maison", "410 €", "33 %"],
                            ["Loisirs", "320 €", "25 %"],
                        ],
                    },
                    {
                        "type": "repartition",
                        "decimales": 0,
                        "titre": "Part par poste",
                        "sous_titre": "Mois en cours",
                        "unite": "€",
                        "segments": _demo_spend_segments(),
                        "note": "Exemple de bloc répartition.",
                    },
                ],
            },
        ],
    }
    return budget


def _demo_pacing_day() -> dict[str, Any]:
    return {
        "type": "pacing_jour",
        "titre": "Ton énergie aujourd'hui",
        "feu": "vert",
        "pourquoi": "Exemple synthétique",
        "conseil": "Séance possible : celle du programme, pas plus, sous ton plafond de cœur.",
        "marqueurs": [],
        "tendances": {
            "noms": ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."],
            "vfc": list(DEMO_HRV_MS),
            "fc": list(DEMO_RESTING_HR_BPM),
            "sommeil": list(DEMO_SLEEP_HOURS),
            "fc_ref": DEMO_REFERENCE_RESTING_HR_BPM,
            "vfc_plage": list(DEMO_HRV_RANGE_MS),
            "vfc_moyenne": DEMO_HRV_AVERAGE_MS,
            "score": DEMO_RECOVERY_SCORE,
            "bb": [],
            "bb_dernier": None,
        },
        "fenetre": None,
        "jours3": [],
    }


def _demo_pacing_treatments() -> dict[str, Any]:
    return {
        "type": "pacing_traitements",
        "titre": "Traitements et ordonnances",
        "meds": [
            {
                "id": "demo-a",
                "nom": "Traitement A",
                "court": "Traitement A",
                "dose": "10 mg · 1 par jour",
                "reste": DEMO_TREATMENT_A_UNITS_LEFT,
                "jours": DEMO_TREATMENT_A_DAYS_LEFT,
                "estime": False,
                "dernier": "2026-11-28",
                "dernier_txt": "sam. 28 nov.",
                "unite": "comprimé",
                "etat": "bientot",
                "teinte": "d-vfc",
            },
            {
                "id": "demo-b",
                "nom": "Traitement B",
                "court": "Traitement B",
                "dose": "20 mg · 1 le matin",
                "reste": DEMO_TREATMENT_B_UNITS_LEFT,
                "jours": DEMO_TREATMENT_B_DAYS_LEFT,
                "estime": False,
                "dernier": "2026-12-05",
                "dernier_txt": "sam. 5 déc.",
                "unite": "comprimé",
                "etat": "ok",
                "teinte": "d-coeur",
            },
            {
                "id": "demo-c",
                "nom": "Traitement C",
                "court": "Traitement C",
                "dose": "200 mg · 2 par jour",
                "reste": DEMO_TREATMENT_C_UNITS_LEFT,
                "jours": DEMO_TREATMENT_C_DAYS_LEFT,
                "estime": True,
                "dernier": "2027-01-08",
                "dernier_txt": "ven. 8 janv.",
                "unite": "comprimé",
                "etat": "ok",
                "teinte": "rk-bleu",
            },
        ],
        "pharmacie": {"nom": "Pharmacie Démo", "tel": "00 00 00 00 00"},
        "alertes": [],
        "ordonnances": [],
        "note": "Données synthétiques de démonstration.",
    }


def _demo_pacing_theme() -> dict[str, Any]:
    pacing = {
        "id": "pacing",
        "titre": "Pacing",
        "resume": None,
        "blocs": [
            {
                "type": "kpis",
                "items": [
                    {"libelle": "Feu du jour", "valeur": "Vert", "note": "données de démonstration"},
                    {"libelle": "Réserve", "valeur": "12 jours", "note": "traitements fictifs"},
                ],
            },
            {
                "type": "deux",
                "blocs": [
                    _demo_pacing_day(),
                    _demo_pacing_treatments(),
                ],
            },
        ],
    }
    return pacing


def demo_themes() -> list[dict[str, Any]]:
    """Build synthetic themes covering the canonical Dashboard blocks without personal data."""
    shared_charts = _demo_shared_charts()
    home = _demo_home_theme(shared_charts)
    fitness = _demo_fitness_theme(shared_charts)
    budget = _demo_budget_theme()
    pacing = _demo_pacing_theme()
    return [home, pacing, fitness, budget]


def demo_admin_themes(questions: int | list[Any]) -> list[dict[str, Any]]:
    """The screens of the admin module, where it is installed."""
    if importlib.util.find_spec("capture_demo_admin") is None:
        return []
    themes: list[dict[str, Any]] = importlib.import_module("capture_demo_admin").admin_themes(questions)
    return themes


def demo_day(questions: int | list[Any], rich: bool = False) -> dict[str, Any]:
    """Build a personal-data-free day (empty home or rich demo themes) plus live admin screens."""
    from core.owner import Owner

    now = datetime.datetime.now()
    admin = demo_admin_themes(questions)
    themes = demo_themes() if rich else [{"id": "accueil", "titre": "Accueil", "resume": None, "blocs": []}]
    return {
        "proprietaire": Owner(first_name="Camille", city="Rennes").to_page(),
        "briefs": [
            {
                "date": now.date().isoformat(),
                "genere_a": now.isoformat(timespec="minutes"),
                "themes": themes + admin,
                "donnees_a": now.isoformat(timespec="minutes"),
                "taches_semaine": {
                    "items": [
                        {
                            "cle": "demo-tache-1",
                            "libelle": "Préparer la présentation",
                            "fait": False,
                            "auto": False,
                            "supprimable": True,
                            "ponctuelle": True,
                        },
                        {
                            "cle": "demo-tache-2",
                            "libelle": "Relire le budget",
                            "fait": True,
                            "auto": False,
                            "supprimable": True,
                            "ponctuelle": True,
                        },
                        {
                            "cle": "demo-tache-3",
                            "libelle": "Ménage",
                            "fait": True,
                            "auto": False,
                            "supprimable": True,
                            "ponctuelle": False,
                        },
                    ],
                },
            }
        ],
    }
