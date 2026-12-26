"""Shared paths, locks, whitelists, and runtime state for the Dashboard HTTP server.

Every route module imports from here, so the HTTP handler protocol and the exception family that
route boundaries turn into an error response live here once instead of being copied per module.
"""

from __future__ import annotations

import http.client
import subprocess
import threading
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from io import BufferedIOBase
from pathlib import Path
from typing import Any, Protocol

from api.settings_schemas import (
    ACTIVITY_SCHEMA,
    BIRTH_FIELD,
    CAR_SCHEMA,
    CLUB_FIELD,
    INVESTMENT_FIELDS,
    LOAN_SCHEMA,
    PROGRAM_SCHEMA,
    WEALTH_FIELDS,
)
from core.followed_car import is_described
from core.owner import is_club_told, owner
from core.pacing_plan import pacing_plan
from core.paths import ROOT as ROOT
from core.paths import output_path, store_path
from core.training_program import has_program_file

# Failures a request or a background worker may hit (disk, JSON, bad input, subprocess, network).
# Route boundaries catch exactly these to answer with an HTTP error or to keep a loop alive; any other
# exception is a programming error and propagates (http.server logs it and drops the connection).
RECOVERABLE_ERRORS = (
    OSError,  # includes urllib.error.URLError, PermissionError and TimeoutError
    EOFError,
    ImportError,
    LookupError,
    ValueError,  # includes json.JSONDecodeError and UnicodeError
    TypeError,
    AttributeError,
    ArithmeticError,
    AssertionError,
    RuntimeError,
    subprocess.SubprocessError,
    http.client.HTTPException,
    zipfile.BadZipFile,
)


class HeaderReader(Protocol):
    """Request headers: the only lookup the routes need."""

    def get(self, name: str, /) -> str | None:
        """Value of a request header, None when the client did not send it (names are case-insensitive)."""
        ...


class HttpHandler(Protocol):
    """The part of server.DashboardHandler the route functions use, so tests can pass a fake."""

    path: str

    @property
    def headers(self) -> HeaderReader:
        """Request headers of the current call."""
        ...

    @property
    def rfile(self) -> BufferedIOBase:
        """Request body stream, read by the POST routes."""
        ...

    @property
    def wfile(self) -> BufferedIOBase:
        """Response body stream, written after the status line and headers."""
        ...

    def reply(self, code: int, body: bytes, content_type: str = ...) -> None:
        """Send a complete response in one call (status, headers and body)."""
        ...

    def is_private(self) -> bool:
        """True for loopback or Tailscale clients with a known Host; every GET and POST route checks it first."""
        ...

    def send_response(self, code: int) -> None:
        """Write the HTTP status line; headers follow via send_header and end_headers."""
        ...

    def send_header(self, name: str, value: str) -> None:
        """Write one response header; must be called between send_response and end_headers."""
        ...

    def end_headers(self) -> None:
        """Close the header block; the body may be written to wfile afterwards."""
        ...


PAGE = output_path("brief.html")

RUNNING_REFRESH: dict[str, Any] = {"p": None}
REBUILD_STATE: dict[str, Any] = {"t": None, "origins": []}
CONTEXT_STATE: dict[str, bool] = {"en_cours": False}

SHARED_TICKS_FILE = store_path("coches-partagees.json")
EXCLUDED_TICK_PREFIXES = ("perso:mode", "perso:theme", "perso:scroll", "emprunt:")
PERSISTENT_ORDER_KEYS = ("perso:ordre:semaine", "perso:ordre:afaire")

GAME_MODE_RESPONSE = Path("/run/home-server/game-mode.json")

PACING_JOURNAL_FILE = store_path("pacing-journal.json")
SYMPTOMS = tuple(symptom.key for symptom in pacing_plan().symptoms)

ALLOWED_POST_PATHS = (
    "/refresh",
    "/screens",
    "/tick",
    "/ticks",
    "/tasks",
    "/home",
    "/context",
    "/tv-wish",
    "/weekly-workout",
    "/pacing",
    "/treatments",
    "/notes",
    "/budget",
    "/budget-envelope",
    "/expense-deferral",
    "/expense-visibility",
    "/expense-refund",
    "/expense-category",
    "/car",
    "/car/logbook",
    "/music/command",
    "/music/add",
    "/music/like",
    "/music/dismiss",
    "/music/genre",
    "/trips/import",
    "/outlook-decision",
    "/game-mode",
    "/section-chat",
)

LOCK_TICKS = threading.Lock()
LOCK_CONFIG = threading.Lock()
LOCK_REBUILD = threading.Lock()
LOCK_BUILD = threading.Lock()
LOCK_PACING = threading.Lock()
LOCK_TREATMENTS = threading.Lock()

TASKS_SYNC_EVENT = threading.Event()

# Editable context settings per section (menu "..." on a card): whitelist of keys in
# routine-config.json grouped by theme id. `apres` lists collectors to rerun before construire.py.
CONTEXT_SCHEMAS: dict[str, dict[str, Any]] = {
    "missions": {
        "titre": "Missions",
        "aide": (
            "Ce que collecte-missions.py cherche sur Free-Work toutes les deux heures, sans IA : "
            "une recherche par mot-clé, offres freelance de moins de 30 jours, "
            f"100 % télétravail{' ou ' + owner().region if owner().region else ''} d'abord."
        ),
        "apres": ["collectors/missions.py"],
        "champs": [
            {
                "cle": "missions.mots_cles",
                "libelle": "Mots-clés recherchés",
                "type": "liste",
                "aide": "Un mot-clé = une recherche Free-Work : php, symfony, IA, prompt engineer, manager…",
                "defaut": ["php", "symfony", "laravel"],
            },
            {
                "cle": "missions.profil",
                "libelle": "Ton profil",
                "type": "long",
                "aide": "Lu par la routine du matin pour sa lecture des missions.",
            },
            {
                "cle": "missions.tjm_actuel",
                "libelle": "Ton TJM actuel (€ par jour)",
                "type": "nombre",
                "min": 0,
                "max": 5000,
            },
            {"cle": "missions.plafond", "libelle": "Offres affichées au plus", "type": "nombre", "min": 1, "max": 30},
        ],
    },
    "foot": {
        "titre": "Sport",
        "aide": (
            "Équipes suivies dans le calendrier, les compos et les paris ; "
            "affiches et sports retenus dans le programme TV."
        ),
        "apres": ["collectors/football.py", "collectors/web.py"],
        "champs": [
            {"cle": "foot.equipes", "libelle": "Équipes suivies", "type": "liste"},
            {
                "cle": "tv.vedettes",
                "libelle": "Affiches à ne pas manquer à la TV",
                "type": "liste",
                "aide": "Un mot du titre suffit (Bleus, Grand Prix…). Programme relu une fois par jour.",
            },
            {
                "cle": "tv.sports",
                "libelle": "Sports retenus à la TV",
                "type": "liste",
                "aide": "Programme relu une fois par jour.",
            },
        ],
    },
    "courses": {
        "titre": "Courses",
        "apres": [],
        "champs": [
            {
                "cle": "courses.carrefour.exclus",
                "libelle": "Produits jamais affichés",
                "type": "liste",
                "aide": "Un produit dont le nom contient l'un de ces mots n'apparaît pas.",
            },
            {"cle": "courses.carrefour.magasin", "libelle": "Magasin du Drive", "type": "texte"},
            {"cle": "courses.carrefour.creneau", "libelle": "Créneau de retrait habituel", "type": "texte"},
            {"cle": "courses.prepmymeal.repas", "libelle": "Repas couverts par PrepMyMeal", "type": "semaine"},
            {"cle": "courses.hellofresh.repas", "libelle": "Repas couverts par HelloFresh", "type": "semaine"},
        ],
    },
    "actu": {
        "titre": "Actu",
        "apres": [],
        "champs": [
            {"cle": "actu.plafond_france", "libelle": "Titres France au plus", "type": "nombre", "min": 1, "max": 15},
            {"cle": "actu.plafond_monde", "libelle": "Titres Monde au plus", "type": "nombre", "min": 1, "max": 15},
        ],
    },
    "sante": {
        "titre": "Santé",
        "apres": [],
        "champs": [
            {
                "cle": "sante.objectif_pas",
                "libelle": "Objectif de pas par jour",
                "type": "nombre",
                "min": 1000,
                "max": 50000,
            },
            {"cle": "sante.taille_cm", "libelle": "Taille (cm)", "type": "nombre", "min": 100, "max": 250},
        ],
    },
    "forme": {
        "titre": "Forme",
        "aide": (
            "Ton programme jour par jour : une séance de programme-sport.json ou repos. "
            "Appliqué dès la reconstruction de la page."
        ),
        "apres": [],
        "champs": [
            {"cle": "sport.plan.lun", "libelle": "Lundi", "type": "choix", "options_de": "seances"},
            {"cle": "sport.plan.mar", "libelle": "Mardi", "type": "choix", "options_de": "seances"},
            {"cle": "sport.plan.mer", "libelle": "Mercredi", "type": "choix", "options_de": "seances"},
            {"cle": "sport.plan.jeu", "libelle": "Jeudi", "type": "choix", "options_de": "seances"},
            {"cle": "sport.plan.ven", "libelle": "Vendredi", "type": "choix", "options_de": "seances"},
            {"cle": "sport.plan.sam", "libelle": "Samedi", "type": "choix", "options_de": "seances"},
            {"cle": "sport.plan.dim", "libelle": "Dimanche", "type": "choix", "options_de": "seances"},
            {
                "cle": "sante.course_objectif.distance_km",
                "libelle": "Objectif de course (km)",
                "type": "nombre",
                "min": 1,
                "max": 100,
            },
            {
                "cle": "sante.course_objectif.allure",
                "libelle": "Allure visée (min:s par km)",
                "type": "texte",
                "aide": "Par exemple 5:25.",
            },
        ],
    },
    "a-traiter": {
        "titre": "À traiter",
        "apres": [],
        "champs": [
            {
                "cle": "mails.exclusions",
                "libelle": "Expéditeurs ou mots ignorés",
                "type": "liste",
                "aide": "Pris en compte par la routine du matin.",
            },
        ],
    },
    "finances": {
        "titre": "Finances",
        "apres": ["collectors/web.py"],
        "champs": [
            *INVESTMENT_FIELDS,
            {
                "cle": "finances.seuil_alerte_jour_pct",
                "libelle": "Alerte au-delà de (% sur la journée)",
                "type": "nombre",
                "min": 0,
                "max": 50,
            },
        ],
    },
    "emprunt": LOAN_SCHEMA,
    "patrimoine": {"titre": "Patrimoine", "apres": [], "champs": WEALTH_FIELDS},
    "papiers": {
        "titre": "Fichiers",
        "apres": [],
        "champs": [
            {"cle": "papiers.dossiers_exclus", "libelle": "Dossiers iCloud ignorés", "type": "liste"},
            {"cle": "papiers.drive.dossiers_exclus", "libelle": "Dossiers Google Drive ignorés", "type": "liste"},
            {"cle": "papiers.extensions", "libelle": "Extensions affichées", "type": "liste"},
        ],
    },
    "maison": {
        "titre": "Télécommande",
        "apres": [],
        "champs": [
            {"cle": "maison.exclus", "libelle": "Raccourcis à ne pas afficher", "type": "liste"},
            {
                "cle": "batteries.seuil",
                "libelle": "Batterie : alerte à partir de (%)",
                "type": "nombre",
                "min": 5,
                "max": 50,
                "defaut": 20,
            },
            {
                "cle": "batteries.critique",
                "libelle": "Batterie : à recharger d'urgence à partir de (%)",
                "type": "nombre",
                "min": 1,
                "max": 30,
                "defaut": 10,
            },
            {
                "cle": "batteries.sans_alerte",
                "libelle": "Appareils sans alerte de batterie",
                "type": "liste",
                "aide": "Le nom exact, tel qu'il s'affiche dans le bloc Batteries.",
            },
        ],
    },
    "pacing": {
        "titre": "Pacing",
        "aide": (
            "Ton seuil cardiaque, la durée au-dessus qui rend une journée chargée, et ton palier. "
            "Les minutes sont recalculées au prochain passage de la collecte Garmin (20 min au plus)."
        ),
        "apres": [],
        "champs": [
            {
                "cle": "pacing.plafond_fc",
                "libelle": "Seuil de fréquence cardiaque (bpm)",
                "type": "nombre",
                "min": 80,
                "max": 200,
                "defaut": 140,
                "aide": (
                    "140 = haut de la zone 2 de ta montre, calé sur tes données. "
                    "À remplacer par ton seuil mesuré si tu fais un test d'effort sur deux jours."
                ),
            },
            {
                "cle": "pacing.palier",
                "libelle": "Palier en cours",
                "type": "choix",
                "options": [
                    ["1", "Palier 1 · Stabiliser"],
                    ["2", "Palier 2 · Élargir"],
                    ["3", "Palier 3 · Consolider"],
                ],
                "defaut": "1",
            },
            {
                "cle": "pacing.palier_depuis",
                "libelle": "Début du palier (AAAA-MM-JJ)",
                "type": "texte",
                "aide": "Les 21 jours sans malaise se comptent à partir de cette date.",
            },
            {
                "cle": "pacing.seuil_charge_min",
                "libelle": "Journée chargée à partir de (min au-dessus du seuil)",
                "type": "nombre",
                "min": 5,
                "max": 240,
                "defaut": 30,
            },
            {
                "cle": "pacing.seuil_ecran_h",
                "libelle": "Journée chargée au-delà de (heures d'écran)",
                "type": "nombre",
                "min": 1,
                "max": 16,
                "defaut": 7,
            },
        ],
    },
}


PLAN_KEYS = "sport.plan."  # the day of each session of the programme's file


def _with_club(sport: dict[str, Any]) -> dict[str, Any]:
    """The settings of Sport with the club to choose, whose line-ups are then looked for."""
    teams, *others = sport["champs"]
    fields = [CLUB_FIELD, {**teams, "libelle": "Autres équipes suivies"}, *others]
    return {**sport, "apres": [*sport["apres"], "collectors/lineups.py"], "champs": fields}


def context_schemas(settings: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The sections somebody can set, with what the page only asks for when the settings or a file do not say it."""
    typed: dict[str, dict[str, Any]] = {}
    if not (settings.get("freelance") or {}).get("spreadsheet_id"):
        typed["freelance"] = ACTIVITY_SCHEMA
    if not has_program_file():
        goal = [field for field in CONTEXT_SCHEMAS["forme"]["champs"] if not field["cle"].startswith(PLAN_KEYS)]
        typed["forme"] = {**PROGRAM_SCHEMA, "champs": [*PROGRAM_SCHEMA["champs"], *goal]}
    if not (settings.get("patrimoine") or {}).get("benchmark"):
        typed["patrimoine"] = {**CONTEXT_SCHEMAS["patrimoine"], "champs": [*WEALTH_FIELDS, BIRTH_FIELD]}
    if not is_described():
        typed["voiture"] = CAR_SCHEMA
    if not is_club_told():
        typed["foot"] = _with_club(CONTEXT_SCHEMAS["foot"])
    return {**CONTEXT_SCHEMAS, **typed}


@dataclass(frozen=True, slots=True)
class RefreshScope:
    """One page refresh button: the label shown in the journal and the collectors that feed the page."""

    label: str
    scripts: list[str]


# Page refresh button scopes: collectors feeding each page before construire.py.
REFRESH_SCOPES: dict[str, RefreshScope] = {
    "sante": RefreshScope("Santé", ["collectors/garmin.py", "collectors/health.py"]),
    "forme": RefreshScope("Forme", ["collectors/garmin.py", "collectors/strava.py", "collectors/health.py"]),
    "missions": RefreshScope("Missions", ["collectors/missions.py"]),
    "courses": RefreshScope("Courses", ["collectors/groceries.py"]),
    "deplacements": RefreshScope("Déplacements", ["collectors/trips.py"]),
    "freelance": RefreshScope("Freelance", ["collectors/freelance.py"]),
}
