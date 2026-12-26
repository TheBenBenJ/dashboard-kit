"""The settings without which a screen has nothing to show: the placements, the loan, what is owned, the months billed,
the sessions of a training week, the football club, the car.

They were typed in the settings file; here somebody fills them from the page. Same description of a field as
`CONTEXT_SCHEMAS` (`api/state.py`), whose sections they complete, with more types: `lignes` (a list of things,
`api/settings_rows.py`), `date`, `mois` and `jours` (days of the week, `api/settings_week.py`).
"""

from __future__ import annotations

from typing import Any

from core.clubs import club_choices

MAX_AMOUNT_EUR = 100_000_000
MAX_LOAN_MONTHS = 480
MAX_DAILY_RATE_EUR = 5000
MAX_MILEAGE_KM = 2_000_000

INVESTMENT_FIELDS: list[dict[str, Any]] = [
    {
        "cle": "finances.lignes",
        "libelle": "Tes placements",
        "type": "lignes",
        "ajout": "Ajouter un placement",
        "aide": (
            "Le symbole est celui de Yahoo Finance (CW8.PA, BTC-EUR, AAPL…) : c'est lui qui donne le cours. "
            "Sans valeur, le cours est suivi seul."
        ),
        "colonnes": [
            {"cle": "nom", "libelle": "Nom", "type": "texte", "requis": True},
            {"cle": "symbole", "libelle": "Symbole", "type": "texte", "requis": True},
            {
                "cle": "classe",
                "libelle": "Genre",
                "type": "choix",
                "requis": True,
                "options": [["ETF", "ETF"], ["Actions", "Actions"], ["Crypto", "Crypto"]],
            },
            {"cle": "valeur", "libelle": "Valeur (€)", "type": "nombre", "min": 0, "max": MAX_AMOUNT_EUR},
            {"cle": "plus_value", "libelle": "Plus-value (€)", "type": "nombre"},
            {"cle": "mensualite", "libelle": "Versé par mois (€)", "type": "nombre", "min": 0, "max": MAX_AMOUNT_EUR},
        ],
    },
    {
        "cle": "finances.portefeuille_date",
        "libelle": "Valeurs lues le",
        "type": "date",
        "aide": "À partir de ce jour, chaque valeur suit son cours.",
    },
]

LOAN_SCHEMA: dict[str, Any] = {
    "titre": "Emprunt",
    "aide": "L'échéancier est calculé au centime depuis ces chiffres, ceux de ton offre de prêt.",
    "apres": [],
    "champs": [
        {"cle": "emprunt.debut", "libelle": "Mois de la première échéance", "type": "mois"},
        {"cle": "emprunt.jour_echeance", "libelle": "Jour du prélèvement", "type": "nombre", "min": 1, "max": 28},
        {
            "cle": "emprunt.prets",
            "libelle": "Tes prêts",
            "type": "lignes",
            "ajout": "Ajouter un prêt",
            "colonnes": [
                {"cle": "nom", "libelle": "Nom", "type": "texte", "requis": True},
                {
                    "cle": "capital",
                    "libelle": "Emprunté (€)",
                    "type": "nombre",
                    "min": 1,
                    "max": MAX_AMOUNT_EUR,
                    "requis": True,
                },
                {
                    "cle": "duree",
                    "libelle": "Durée (mois)",
                    "type": "nombre",
                    "min": 1,
                    "max": MAX_LOAN_MONTHS,
                    "requis": True,
                },
                {"cle": "taux", "libelle": "Taux (%)", "type": "nombre", "min": 0, "max": 30},
            ],
        },
    ],
}

WEALTH_FIELDS: list[dict[str, Any]] = [
    {
        "cle": "patrimoine.epargne.valeur",
        "libelle": "Épargne et trésorerie (€)",
        "type": "nombre",
        "min": 0,
        "max": MAX_AMOUNT_EUR,
        "aide": "À 0, la somme des comptes d'épargne que ta banque annonce.",
    },
    {
        "cle": "patrimoine.immobilier.valeur",
        "libelle": "Valeur estimée du logement (€)",
        "type": "nombre",
        "min": 0,
        "max": MAX_AMOUNT_EUR,
        "aide": "Ce qu'il reste à rembourser en est retiré, d'après l'écran Emprunt.",
    },
    {
        "cle": "patrimoine.biens_usage",
        "libelle": "Ce que tu possèdes d'autre",
        "type": "lignes",
        "ajout": "Ajouter un bien",
        "colonnes": [
            {"cle": "nom", "libelle": "Nom", "type": "texte", "requis": True},
            {
                "cle": "valeur",
                "libelle": "Valeur (€)",
                "type": "nombre",
                "min": 0,
                "max": MAX_AMOUNT_EUR,
                "requis": True,
            },
        ],
    },
]

# Enough to compare with the households of the same age, for who gave no figures (`build/wealth/benchmark.py`).
BIRTH_FIELD: dict[str, Any] = {
    "cle": "patrimoine.naissance",
    "libelle": "Ton année de naissance",
    "type": "nombre",
    "min": 1900,
    "max": 2025,
    "aide": "Pour te situer parmi les ménages de ton âge (INSEE, début 2024). Sans elle, rien n'est comparé.",
}

# The club, for who has none described in `config/owner.json` (`core/clubs.py`).
CLUB_FIELD: dict[str, Any] = {
    "cle": "foot.club",
    "libelle": "Ton club",
    "type": "choix",
    "options": [["", "Aucun"], *club_choices()],
    "aide": "Son prochain match, ses compositions et ses articles passent devant.",
}

# The sessions of the week, for who has no programme file (`core/training_program.py`).
PROGRAM_SCHEMA: dict[str, Any] = {
    "titre": "Forme",
    "aide": "Les séances de ta semaine, si tu en suis.",
    "apres": ["collectors/exercises.py"],  # the pictures and the muscles of a new exercise
    "champs": [
        {
            "cle": "sport.seances",
            "libelle": "Tes séances",
            "type": "lignes",
            "ajout": "Ajouter une séance",
            "colonnes": [
                {"cle": "nom", "libelle": "Nom", "type": "texte", "requis": True},
                {
                    "cle": "cat",
                    "libelle": "Genre",
                    "type": "choix",
                    "options": [["muscu", "Musculation"], ["cardio", "Cardio"]],
                    "requis": True,
                },
                {"cle": "jours", "libelle": "Jours", "type": "jours", "requis": True},
                {
                    "cle": "exercices",
                    "libelle": "Exercices",
                    "type": "liste",
                    "aide": "Un nom courant (squat, tractions, gainage…) amène ses photos. "
                    "Pour une course : sa distance, son allure.",
                },
            ],
        },
    ],
}

# The car, for who has none described in `config/owner.json` (`core/followed_car.py`).
CAR_SCHEMA: dict[str, Any] = {
    "titre": "Voiture",
    "aide": "Son nom suffit : les échéances et les interventions se notent ensuite sur l'écran Voiture.",
    "apres": [],
    "champs": [
        {
            "cle": "voiture.nom",
            "libelle": "Ta voiture",
            "type": "texte",
            "aide": "La marque, le modèle, puis la version : Renault Zoé R135.",
        },
        {"cle": "voiture.immatriculation", "libelle": "Immatriculation", "type": "texte"},
        {"cle": "voiture.achat", "libelle": "Achetée le", "type": "date"},
        {
            "cle": "voiture.km_achat",
            "libelle": "Compteur à l'achat (km)",
            "type": "nombre",
            "min": 0,
            "max": MAX_MILEAGE_KM,
        },
        {
            "cle": "voiture.prelevements",
            "libelle": "Ses prélèvements",
            "type": "liste",
            "aide": "Un mot du nom de chacun, tel que ton budget l'écrit : maif, crédit auto.",
        },
    ],
}

# The year of a freelance, for who has no Sheet to read it from (`build/activity.py`).
ACTIVITY_SCHEMA: dict[str, Any] = {
    "titre": "Freelance",
    "aide": (
        "Un montant par mois suffit. Avec tes taux, le Dashboard calcule ce qu'il te reste "
        "et ce qui part à chaque déclaration."
    ),
    "apres": [],
    "champs": [
        {
            "cle": "freelance.mois",
            "libelle": "Tes mois",
            "type": "lignes",
            "ajout": "Ajouter un mois",
            "aide": "Les mois à venir comptent comme prévus. Sans montant : tes jours, à ton tarif.",
            "colonnes": [
                {"cle": "mois", "libelle": "Mois", "type": "mois", "requis": True},
                {"cle": "ht", "libelle": "Facturé hors taxes (€)", "type": "nombre", "min": 0, "max": MAX_AMOUNT_EUR},
                {"cle": "jours", "libelle": "Jours", "type": "nombre", "min": 0, "max": 31},
            ],
        },
        {
            "cle": "freelance.tarif_jour",
            "libelle": "Ton tarif par jour (€)",
            "type": "nombre",
            "min": 0,
            "max": MAX_DAILY_RATE_EUR,
        },
        {
            "cle": "freelance.charges_pct",
            "libelle": "Cotisations (% du facturé)",
            "type": "nombre",
            "min": 0,
            "max": 100,
            "aide": "Le taux de ton statut, écrit sur ta dernière déclaration.",
        },
        {
            "cle": "freelance.impots_pct",
            "libelle": "Impôt (% du facturé)",
            "type": "nombre",
            "min": 0,
            "max": 100,
        },
        {
            "cle": "freelance.cfe",
            "libelle": "CFE de l'année (€)",
            "type": "nombre",
            "min": 0,
            "max": MAX_AMOUNT_EUR,
        },
        {
            "cle": "freelance.declaration",
            "libelle": "Déclaration à l'URSSAF",
            "type": "choix",
            "options": [["", "Ne pas la suivre"], ["trimestre", "Chaque trimestre"]],
        },
        {
            "cle": "freelance.tva",
            "libelle": "TVA",
            "type": "choix",
            "options": [["", "Je n'en facture pas"], ["oui", "J'en facture (20 %)"]],
        },
    ],
}
