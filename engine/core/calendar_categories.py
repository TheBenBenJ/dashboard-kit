"""Google Calendar color code: one color per kind of event.

The owner reads their Google Calendar at a glance: workouts stay Tangerine, and every other event gets the color of its
kind instead of one catch-all Peacock. The rules read the event title only, as whole words of the normalized title
(lower-case ASCII padded with spaces, see `collectors.calendar_workouts.normalize_title`), so they stay pure and
testable offline. The order matters: the first matching category wins.

`RULES_VERSION` is stored with the backfill state: raising it re-colors past and upcoming events with the new rules
(only those whose color still comes from the automation, never a color chosen by hand).
"""

from __future__ import annotations

from dataclasses import dataclass

# raise when a rule changes, so the next refresh re-applies the color code to the backfill window
RULES_VERSION = 1

# Google Calendar event color ids (https://developers.google.com/calendar/api/v3/reference/colors)
FLAMINGO = "4"
BANANA = "5"
TANGERINE = "6"
PEACOCK = "7"
GRAPHITE = "8"
BLUEBERRY = "9"
BASIL = "10"
GRAPE = "3"


@dataclass(slots=True, frozen=True)
class CalendarCategory:
    """One kind of event: its stable key, its French label for the refresh journal, its Google color id."""

    key: str
    label: str
    color_id: str
    words: tuple[str, ...] = ()

    def matches(self, normalized: str) -> bool:
        """Whether one of the words (or phrases) appears as whole words in the normalized title."""
        return any(f" {word} " in normalized for word in self.words)


SCREEN = CalendarCategory(
    "screen",
    "TV et matchs",
    GRAPE,
    ("match", "matchs", "f1", "formule 1", "grand prix", "ufc", "mma", "ligue 1", "ligue des champions", "psg"),
)
HEALTH = CalendarCategory(
    "health",
    "Santé",
    FLAMINGO,
    (
        "medecin", "docteur", "dr", "generaliste", "dentiste", "orthodontiste", "kine", "kinesitherapeute",
        "osteo", "osteopathe", "psy", "psychologue", "psychiatre", "therapeute", "therapie", "sophrologue",
        "ophtalmo", "ophtalmologue", "dermato", "dermatologue", "cardiologue", "neurologue", "orl", "gyneco",
        "podologue", "orthophoniste", "ergotherapeute", "acupuncture", "naturopathe", "radio", "radiographie",
        "irm", "scanner", "echographie", "prise de sang", "analyses", "laboratoire", "labo", "pharmacie",
        "hopital", "clinique", "vaccin", "sante", "consultation", "ordonnance", "medical", "medicale",
    ),
)  # fmt: skip
WORKOUT = CalendarCategory("workout", "Sport", TANGERINE)
ADMIN = CalendarCategory(
    "admin",
    "Démarches et maison",
    BANANA,
    (
        "impots", "impot", "banque", "notaire", "assurance", "mairie", "prefecture", "caf", "cpam", "urssaf",
        "france travail", "avocat", "comptable", "declaration", "papiers", "passeport", "carte d identite",
        "permis", "garage", "controle technique", "vidange", "pneus", "entretien voiture", "entretien chaudiere",
        "plombier", "electricien", "chauffagiste", "artisan", "travaux", "demenagement", "livraison", "colis",
        "courses", "menage", "edf", "resiliation", "loyer", "syndic", "copropriete",
    ),
)  # fmt: skip
TRAVEL = CalendarCategory(
    "travel",
    "Voyages",
    BLUEBERRY,
    (
        "vol", "avion", "aeroport", "train", "tgv", "sncf", "ouigo", "eurostar", "gare", "hotel", "airbnb",
        "voyage", "vacances", "sejour", "check in", "checkin", "location voiture", "road trip", "croisiere",
        "ferry", "flixbus", "blablacar", "navette",
    ),
)  # fmt: skip
WORK = CalendarCategory(
    "work",
    "Travail",
    GRAPHITE,
    (
        "reunion", "meeting", "call", "visio", "teams", "zoom", "client", "mission", "freelance", "entretien",
        "standup", "stand up", "daily", "demo", "atelier", "formation", "webinar", "webinaire", "onboarding",
        "rdv pro", "devis", "facture", "conference", "presentation", "travail", "boulot", "bureau", "sprint",
        "retro", "kickoff", "comite",
    ),
)  # fmt: skip
SOCIAL = CalendarCategory(
    "social",
    "Sorties et proches",
    BASIL,
    (
        "anniversaire", "anniv", "diner", "dejeuner", "dej", "brunch", "apero", "aperitif", "soiree", "fete",
        "resto", "restaurant", "bar", "verre", "cafe", "mariage", "bapteme", "famille", "maman", "papa",
        "parents", "amis", "potes", "copains", "concert", "cinema", "cine", "theatre", "spectacle", "festival",
        "expo", "exposition", "musee", "bowling", "karaoke", "noel", "reveillon", "nouvel an", "cremaillere",
        "sortie",
    ),
)  # fmt: skip
OTHER = CalendarCategory("other", "Autres", PEACOCK)

# checked in this order after the TV mark and the workout rules: the first match wins
WORD_CATEGORIES = (ADMIN, TRAVEL, WORK, SOCIAL)
ALL_CATEGORIES = (SCREEN, HEALTH, WORKOUT, *WORD_CATEGORIES, OTHER)
# colors the first version of the automation wrote: still "ours" when found on an event it handled
LEGACY_AUTOMATIC_COLORS = frozenset({TANGERINE, PEACOCK})


def categorize(normalized: str, *, workout: bool, tv_mark: bool) -> CalendarCategory:
    """Pick the category of one event from its normalized title.

    TV wishes and matches come first (a « Match PSG » is watched, never played), then health (a « Kiné dos » is care
    even though « dos » is a strength word), then the workout verdict computed by the caller from the sport rules.
    """
    if tv_mark or SCREEN.matches(normalized):
        return SCREEN
    if HEALTH.matches(normalized):
        return HEALTH
    if workout:
        return WORKOUT
    return next((category for category in WORD_CATEGORIES if category.matches(normalized)), OTHER)
