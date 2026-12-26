"""Constants of the mail triage: families, priorities, webmail domains and sender brands."""

from __future__ import annotations

import re

from core.owner import owner

NO_ACTION_FAMILIES = {"information", "publicite", "notification", "connexion", "travail"}

DISCARD_LABELS = {
    "publicite": "publicités et newsletters",
    "notification": "notifications",
    "connexion": "codes de connexion",
    "information": "informations sans geste",
    "travail": "travail",
    "achat": "achats sans geste",
}

_WORK_WORDS = (*(re.escape(name) for name in owner().employers), "teams", "jira", "confluence", "atlassian")
WORK_PATTERN = re.compile(rf"\b(?:{'|'.join(_WORK_WORDS)})\b", re.I)

PRIORITY_RANK = {"haute": 0, "moyenne": 1, "basse": 2}


def priority_rank(priority: str) -> int:
    """Sort rank of a mail priority (0 is the most urgent)."""
    return PRIORITY_RANK[priority]


WEBMAIL_PATTERN = re.compile(
    r"^(?:gmail|googlemail|hotmail|outlook|live|msn|yahoo|icloud|me|mac|orange|wanadoo|free|sfr|laposte|neuf|bbox|protonmail|proton|gmx)\."
)

BRAND_LABELS = {
    "linkedin": "LinkedIn",
    "hellofresh": "HelloFresh",
    "prepmymeal": "PrepMyMeal",
    "chronofresh": "Chronofresh",
    "chronopost": "Chronopost",
    "facebook": "Meta",
    "doctolib": "Doctolib",
    "amazon": "Amazon",
    "france-identite": "France Identité",
    "runpod": "RunPod",
    "github": "GitHub",
    "free-work": "Free-Work",
    "ubereats": "Uber Eats",
    "uber": "Uber",
    "carrefour": "Carrefour",
    "laposte": "La Poste",
    "colissimo": "Colissimo",
    "ovh": "OVHcloud",
    "ovhcloud": "OVHcloud",
}

CERTAIN_NO_ACTION_PATTERN = re.compile(
    r"cr[ée]ez? (?:votre|un) compte|cr[ée]er (?:votre|un) compte|replay|webinai?re|newsletter|"
    r"t[ée]l[ée]chargez l.app|profitez|d[ée]couvrez|donnez votre avis|laissez un avis|review|"
    r"votre avis compte|préparez votre rendez-vous|offre (?:spéciale|exclusive)|jusqu.à -\d+ ?%",
    re.I,
)

CERTAIN_ACTION_RULES = [
    (
        re.compile(
            r"colis[^.]{0,40}(?:disponible|à retirer|en attente de retrait)|avis de passage|point de retrait", re.I
        ),
        "colis",
        "moyenne",
    ),
    (
        re.compile(
            r"paiement[^.]{0,30}(?:échoué|refusé|rejeté)|payment[^.]{0,30}declined|impayée?|prélèvement[^.]{0,20}(?:rejeté|refusé)",
            re.I,
        ),
        "paiement",
        "haute",
    ),
]
