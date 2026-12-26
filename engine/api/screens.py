"""GET and POST /screens: the screens of the menu, and those the person leaves out of it.

The choice is the `masques` of the settings, which the page is built from. The screen that shows the switches is the one
of the program around this one (dashboard-kit). A screen with nothing to show yet is not in the menu: it is listed apart
when its settings (`context_schemas`) can fill it, for the page to open them (`#regler-<id>`).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from api.state import LOCK_CONFIG, context_schemas
from core.addons import gathered
from core.json_store import write_text_atomic
from core.paths import config_path, output_path

SETTINGS_FILE, PAGE_FILE = "routine-config.json", "brief-data.json"
# The screens that come by themselves when there is something to show: the settings may give them no title.
OWN_TITLES = {"deplacements": "Déplacements", "musique": "Musique"}
# What somebody types is enough to have these.
FILLED_BY_HAND = ("finances", "patrimoine", "emprunt", "freelance", "missions", "forme", "voiture")
INSIDE_ANOTHER = {"maison": "emprunt", "missions": "missions"}  # part of a screen -> the screen it is when alone


@dataclass(frozen=True, slots=True)
class MenuScreen:
    """A screen, whether the menu leads to it; `is_settable` when it has settings, `is_empty` with nothing to show.

    Wire keys in order: id, titre, montre, reglable, vide.
    """

    id: str
    title: str
    is_shown: bool
    is_settable: bool
    is_empty: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "id": self.id,
            "titre": self.title,
            "montre": self.is_shown,
            "reglable": self.is_settable,
            "vide": self.is_empty,
        }


def _inside_another(themes: list[dict[str, Any]]) -> set[str]:
    """The screens that are now a part of another one: the loan in what is owned, the missions in the activity."""
    parts = {part["id"] for theme in themes for part in theme.get("parties") or []}
    return {screen for part, screen in INSIDE_ANOTHER.items() if part in parts}


def _own_titles() -> dict[str, str]:
    """The titles of these screens, those of the added modules included."""
    return {**OWN_TITLES, **gathered("themes", "OWN_TITLES")}


def menu_screens(themes: list[dict[str, Any]], settings: Mapping[str, Any]) -> list[MenuScreen]:
    """The screens of the page last built, in its order, those left out, then those that wait for their settings."""
    menu, settable = settings["themes"], context_schemas(settings)
    left_out = list(menu.get("masques") or [])
    titles = {**_own_titles(), **menu.get("titres", {})}
    shown = [theme for theme in themes if theme["id"] not in {*left_out, *gathered("themes", "SHOWN_WITH")}]
    known = {*(theme["id"] for theme in themes), *_inside_another(themes), *left_out}
    return [
        *(MenuScreen(theme["id"], theme["titre"], True, theme["id"] in settable) for theme in shown),
        *(MenuScreen(ident, titles.get(ident, ident), False, ident in settable) for ident in left_out),
        *(
            MenuScreen(ident, titles.get(ident, ident), False, is_settable=True, is_empty=True)
            for ident in FILLED_BY_HAND
            if ident in settable and ident not in known
        ),
    ]


def _settings() -> dict[str, Any]:
    settings: dict[str, Any] = json.loads(config_path(SETTINGS_FILE).read_text(encoding="utf-8"))
    return settings


def read_screens() -> dict[str, Any]:
    """The answer of GET /screens."""
    today = json.loads(output_path(PAGE_FILE).read_text(encoding="utf-8"))["briefs"][0]
    return {"ecrans": [screen.to_dict() for screen in menu_screens(today["themes"], _settings())]}


def show_screen(body: dict[str, Any]) -> None:
    """Put a screen in the menu or leave it out; ValueError for one that does not exist."""
    ident, is_shown = body.get("id"), body.get("montre")
    with LOCK_CONFIG:
        settings = _settings()
        themes = settings["themes"]
        if ident not in {*themes["ordre"], *_own_titles()} or not isinstance(is_shown, bool):
            raise ValueError("cet écran n'existe pas")
        others = [item for item in themes.get("masques") or [] if item != ident]
        themes["masques"] = others if is_shown else [*others, ident]
        text = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
        write_text_atomic(config_path(SETTINGS_FILE), text)
