

from __future__ import annotations

from typing import Any

from build.context import TITLES
from core import music, trips_store
from core.given import given_music, is_run_inside
from core.models import SimpleBlock, Theme


def theme_system() -> list[dict[str, Any]]:
    """Return the server admin screens (Système, Routines, Workflows, Journaux d'activité)."""
    from panels import system as system_panel

    if not system_panel.available():
        return []
    screens = [
        Theme(
            id="systeme",
            title=TITLES.get("systeme", "Système"),
            summary=None,
            admin=True,
            blocks=[
                SimpleBlock("systeme_chiffres"),
                SimpleBlock("systeme_ensemble"),
            ],
        ),
        Theme(
            id="routines",
            title="Routines",
            summary=None,
            admin=True,
            blocks=[SimpleBlock("systeme_routines", "Routines")],
        ),
        Theme(
            id="workflows",
            title="Workflows",
            summary=None,
            admin=True,
            blocks=[SimpleBlock("systeme_workflows", "Workflows")],
        ),
        Theme(
            id="activite",
            title="Journaux d’activité",
            summary=None,
            admin=True,
            blocks=[SimpleBlock("systeme_activite", "Journal d’activité")],
        ),
    ]
    return [screen.to_dict() for screen in screens]


def theme_music() -> dict[str, Any] | None:
    """Return the Musique tab skeleton (all library & playback state is fetched live by the page)."""
    if is_run_inside() and not music.has_library():
        return _theme_plugged_music()
    return Theme(
        id="musique",
        title=TITLES.get("musique", "Musique"),
        summary=None,
        blocks=[
            SimpleBlock("musique_lecteur", "Lecture"),
            SimpleBlock("musique_chiffres", "Ta bibliothèque"),
            SimpleBlock("musique_verifier", "À vérifier"),
            SimpleBlock("musique_playlists", "Tes playlists"),
            SimpleBlock("musique_suggestions", "À découvrir"),
        ],
    ).to_dict()


def _theme_plugged_music() -> dict[str, Any] | None:
    """The tab of the services plugged in around this program: the remote for those that have one, then the lists."""
    told = given_music()
    if told is None:
        return None
    blocks = [
        SimpleBlock("musique_lecteur", "Lecture") if told.has_player else None,
        SimpleBlock("musique_ecoutes", "Écoutes") if told.tells_what_is_heard else None,
    ]
    return Theme(
        id="musique",
        title=TITLES.get("musique", "Musique"),
        summary=None,
        blocks=[block for block in blocks if block],
    ).to_dict()


def theme_tickets() -> dict[str, Any] | None:

    from panels import tickets as tickets_panel

    if not tickets_panel.available():
        return None
    return Theme(
        id="tickets",
        title=TITLES.get("tickets", "Tickets"),
        summary=None,
        admin=True,
        questions=tickets_panel.questions(),
        blocks=[SimpleBlock("tickets_kanban")],
    ).to_dict()


def theme_notifications() -> dict[str, Any] | None:
    """Return the admin Notifications & Problems screen when installed on this host."""
    from panels import notifications as notifications_panel
    from panels import problems as problems_panel

    has_groups, has_problems = notifications_panel.available(), problems_panel.available()
    if not (has_groups or has_problems):
        return None
    blocks = [SimpleBlock("problemes", "Problèmes")] if has_problems else []
    if has_groups:
        blocks.append(SimpleBlock("notifications_groupes"))
    return Theme(
        id="notifications",
        title=TITLES.get("notifications", "Notifications"),
        summary=None,
        admin=True,
        problems=problems_panel.count() if has_problems else 0,
        blocks=blocks,
    ).to_dict()


def theme_trips() -> dict[str, Any] | None:
    """Return the Déplacements tab skeleton (location history is fetched live, never baked into HTML)."""
    if not trips_store.TRIPS_ENABLED:
        return None
    return Theme(
        id="deplacements",
        title=TITLES.get("deplacements", "Déplacements"),
        summary=None,
        blocks=[
            SimpleBlock("deplacements_chiffres", "Tes déplacements"),
            SimpleBlock("deplacements_jour", "Jour par jour"),
            SimpleBlock("deplacements_semaines", "Kilomètres par semaine"),
            SimpleBlock("deplacements_lieux", "Lieux fréquents"),
        ],
    ).to_dict()
