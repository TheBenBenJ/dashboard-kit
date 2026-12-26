"""The former French route names, still accepted next to the English ones.

A page left open on the phone, the car plugin of Homebridge, the Siri assistants and the deployment's
health check call the server by names it does not control. Each request is renamed once, before the
access checks and the dispatch, so the route modules only know the English names. Every caller of an
old name is logged once a day: a silent journal is what allows removing this module.
"""

from __future__ import annotations

import datetime
import logging

from api.state import HttpHandler
from core.clock import paris_today

logger = logging.getLogger(__name__)

LEGACY_ROUTES: dict[str, str] = {
    "/etat": "/status",
    "/actualiser": "/refresh",
    "/actualisations": "/refresh-runs",
    "/coche": "/tick",
    "/coches": "/ticks",
    "/taches": "/tasks",
    "/contexte": "/context",
    "/maison": "/home",
    "/maison/etat": "/home/state",
    "/mode-jeu": "/game-mode",
    "/voiture": "/car",
    "/voiture/carnet": "/car/logbook",
    "/deplacements": "/trips",
    "/deplacements/jour": "/trips/day",
    "/deplacements/import": "/trips/import",
    "/systeme": "/system",
    "/systeme/activite": "/system/activity",
    "/systeme/activite/jour": "/system/activity/day",
    "/systeme/activite/groupe": "/system/activity/group",
    "/systeme/lancer": "/system/run",
    "/systeme/agent-cloud": "/system/cloud-agent",
    "/systeme/reconnexion": "/system/sign-in",
    "/problemes": "/problems",
    "/notifications/groupe": "/notifications/group",
    "/musique": "/music",
    "/musique/lecture": "/music/now-playing",
    "/musique/likes": "/music/likes",
    "/musique/commande": "/music/command",
    "/musique/ajouter": "/music/add",
    "/musique/liker": "/music/like",
    "/musique/ecarter": "/music/dismiss",
    "/musique/genre": "/music/genre",
    "/tv-souhait": "/tv-wish",
    "/tv-souhaits": "/tv-wishes",
    "/seance-semaine": "/weekly-workout",
    "/traitements": "/treatments",
    "/budget-enveloppe": "/budget-envelope",
    "/depense-report": "/expense-deferral",
    "/depense-masque": "/expense-visibility",
    "/depense-categorie": "/expense-category",
    "/depense-remboursement": "/expense-refund",
}

# Routes followed by a file name or an identifier, kept as it is.
LEGACY_PREFIXES: dict[str, str] = {
    "/systeme/reconnexion/": "/system/sign-in/",
    "/papiers/": "/documents/",
    "/exercices/": "/exercises/",
    "/logos-entreprises/": "/company-logos/",
    "/cartes/": "/map-tiles/",
    "/bureau/": "/office/",
}

CALLER_MAX_CHARS = 80
SEEN_CALLS_MAX = 500  # bounds the memory whatever the callers send as User-Agent

_SEEN_CALLS: set[tuple[datetime.date, str, str]] = set()


def english_path(raw_path: str) -> tuple[str, str | None]:
    """The current name of a request path (query kept), and the old route it used, None when already current."""
    path, mark, query = raw_path.partition("?")
    if path in LEGACY_ROUTES:
        return LEGACY_ROUTES[path] + mark + query, path
    for old, new in LEGACY_PREFIXES.items():
        if path.startswith(old):
            return new + raw_path[len(old) :], old
    return raw_path, None


def adopt_english_path(handler: HttpHandler) -> None:
    """Rename the request's path in place when it uses an old name, and log its caller once a day."""
    handler.path, legacy_route = english_path(handler.path)
    if legacy_route and handler.is_private():
        _log_legacy_call(legacy_route, str(handler.headers.get("User-Agent") or "unknown")[:CALLER_MAX_CHARS])


def _log_legacy_call(route: str, caller: str) -> None:
    """One line per day, route and caller: the open page polls, a line per request would drown the journal."""
    call = (paris_today(), route, caller)
    if call in _SEEN_CALLS:
        return
    if len(_SEEN_CALLS) >= SEEN_CALLS_MAX:
        _SEEN_CALLS.clear()
    _SEEN_CALLS.add(call)
    logger.warning("legacy route %s called by %r", route, caller)
