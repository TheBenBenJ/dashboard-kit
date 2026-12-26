"""Media themes: music and trips."""

from __future__ import annotations

from typing import Any

from build.context import TITLES
from core import music, trips_store
from core.given import given_music, is_run_inside
from core.models import SimpleBlock, Theme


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


def theme_trips() -> dict[str, Any] | None:
    """Return the Déplacements tab skeleton (location history is fetched live, never baked into HTML).

    None while travel is disabled.
    """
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
