"""Theme assembly stage: pacing state, live tabs and the configured theme order."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from build.admin.themes import theme_music, theme_trips
from build.budget.finances import theme_budget, theme_finances
from build.context import CONFIG, INCIDENTS, TITLES
from build.files import theme_files
from build.freelance import theme_freelance
from build.given_files import FILES, theme_given_files
from build.groceries import build_groceries_theme
from build.health.treatments import treatment_blocks, treatments_state
from build.health_fitness import (
    build_health_theme,
    day_conclusion,
    effort_recovery,
    enrich_garmin,
    morning_check,
    program_alone_theme,
    recovery_index,
    split_fitness,
)
from build.pacing import build_pacing_theme, refresh_pacing_state
from build.wealth import build_loan_theme, build_wealth_theme
from core.addons import gathered
from core.followed_car import followed_car, has_car
from core.given import given
from core.given_home import is_driven
from core.given_notes import written_lists
from core.models import SimpleBlock, Theme
from core.paths import store_path

from .common import BUILD_ERRORS, record_build_failure, say
from .shapes import ThemeDict

ThemeBuilder = Callable[[], Any]


@dataclass(slots=True)
class PacingState:
    """Pacing figures computed once per build and shared by the health themes."""

    pacing: Any = None
    effort_recovery: dict[str, Any] = field(default_factory=dict)
    recovery_day: dict[str, Any] | None = None


def compute_pacing_state() -> PacingState:
    """Compute shared pacing, easy-pace HR, and daily recovery once for all themes; nothing for who does not pace.

    A failing step keeps its neutral value and is reported in the build log and `incidents.json`.
    """
    state = PacingState()
    if not CONFIG.get("pacing"):
        return state
    try:
        state.pacing = refresh_pacing_state()
    except BUILD_ERRORS as exc:
        say(f"pacing : état non calculé, {exc}")
        record_build_failure("pacing", "Pacing : état non calculé", exc)
    try:
        state.effort_recovery = effort_recovery()
    except BUILD_ERRORS as exc:
        state.effort_recovery = {}
        say(f"forme : cœur à allure facile non calculé, {exc}")
        record_build_failure("forme", "Forme : cœur à allure facile non calculé", exc)
    try:
        if state.pacing:
            check, index = morning_check(state.pacing), recovery_index(state.pacing)
            state.recovery_day = {
                "check": check,
                "indice": index,
                "conclusion": day_conclusion(check, state.pacing, state.effort_recovery, index),
            }
    except BUILD_ERRORS as exc:
        state.recovery_day = None
        say(f"forme : indice de récupération non calculé, {exc}")
        record_build_failure("forme", "Forme : indice de récupération non calculé", exc)
    return state


def _home_only_theme() -> ThemeDict:
    """The devices and the scenes, for who has neither the Mac's batteries nor a connected car."""
    return Theme("maison", TITLES.get("maison", "Télécommande"), [SimpleBlock("maison", "Raccourcis Maison")]).to_dict()


def build_home_remote_theme() -> ThemeDict | None:
    """Build the live Maison / Voiture remote control tab; the home alone for a service plugged in around."""
    if not CONFIG.get("maison"):
        return _home_only_theme() if is_driven() else None
    return Theme(
        id="maison",
        title=TITLES.get("maison", "Télécommande"),
        summary=None,
        parts=[{"id": "maison", "titre": "Maison"}, {"id": "voiture", "titre": "Voiture"}],
        blocks=[
            SimpleBlock(
                "maison",
                "Raccourcis Maison",
                extra={"dossier": CONFIG["maison"].get("dossier", "Maison"), "partie": "maison"},
            ),
            SimpleBlock("batteries", "Batteries", extra={"partie": "maison"}),
            SimpleBlock("mode_jeu", "PC du salon", extra={"partie": "maison"}),
            SimpleBlock("voiture_commandes", followed_car(CONFIG).name, extra={"partie": "voiture"}),
        ],
    ).to_dict()


def build_car_theme() -> ThemeDict | None:
    """Build the live Voiture tab (all data fetched client-side via GET /car)."""
    if not has_car(CONFIG):
        return None
    return Theme(
        id="voiture",
        title=TITLES.get("voiture", "Voiture"),
        summary=None,
        blocks=[SimpleBlock("voiture_tete", followed_car(CONFIG).name)],
    ).to_dict()


def build_notes_theme() -> ThemeDict | None:
    """Build the live Notes tab: those of the services plugged in around this program, else Google Keep when
    `notes-etat.json` exists."""
    lists = written_lists()
    if lists is not None:
        return Theme("notes", TITLES.get("notes", "Notes"), [SimpleBlock("notes", extra={"listes": lists})]).to_dict()
    state_path = store_path("notes-etat.json")
    if not state_path.exists():
        return None
    error = json.loads(state_path.read_text(encoding="utf-8")).get("erreur")
    if error:
        INCIDENTS.append(("notes", error))
    return Theme(id="notes", title=TITLES.get("notes", "Notes"), summary=None, blocks=[SimpleBlock("notes")]).to_dict()


def treatments_only_theme() -> ThemeDict | None:
    """The Traitement tab of who follows a treatment without pacing: the medicines, then what to show a doctor."""
    blocks = [block for block in treatment_blocks(treatments_state()) if block]
    return Theme("pacing", TITLES.get("pacing", "Traitement"), blocks).to_dict() if blocks else None


def safe_pacing_theme() -> ThemeDict | None:
    """Build the Pacing tab; a failure leaves the tab out and is reported as an incident."""
    try:
        return build_pacing_theme() if CONFIG.get("pacing") else treatments_only_theme()
    except BUILD_ERRORS as exc:
        say(f"pacing : rubrique non construite, {exc}")
        record_build_failure("pacing", "Pacing : rubrique non construite", exc)
        return None


def build_files_theme() -> ThemeDict | None:
    """The files of the drives plugged in around this program, else those of the folder of the settings."""
    told = given(FILES)
    return theme_files() if told is None else theme_given_files(told)


def build_health_and_fitness() -> dict[str, ThemeDict | None]:
    """Build the Santé and Forme tabs together, then enrich them with Garmin data when possible."""
    pair = dict(zip(("sante", "forme"), split_fitness(build_health_theme())))
    if pair["forme"] is None:
        pair["forme"] = program_alone_theme()
    try:
        enrich_garmin(pair.get("sante"), pair.get("forme"))
    except BUILD_ERRORS as exc:
        say(f"garmin : enrichissement impossible, {exc}")
        record_build_failure("sante", "Garmin : enrichissement impossible", exc)
    return pair


def _append_auto_themes(themes: list[ThemeDict], settled: set[str]) -> None:
    """Append the media tabs and those of the added modules, unless the settings placed or hid them (`settled`)."""
    own: tuple[tuple[str, ThemeBuilder], ...] = (("deplacements", theme_trips), ("musique", theme_music))
    for ident, builder in own:
        built = builder() if ident not in settled else None
        if built:
            themes.append(built)
    for ident, added in gathered("themes", "THEMES").items():
        if ident not in settled:
            themes.extend(added())


def assemble_themes(free_themes: dict[str, ThemeDict]) -> list[ThemeDict]:
    """Build all configured themes in order plus auto-enabled server/media/admin tabs."""
    themes: list[ThemeDict] = []
    health_pair: dict[str, ThemeDict | None] | None = None
    hidden = set(CONFIG["themes"].get("masques") or [])
    order = [ident for ident in CONFIG["themes"]["ordre"] if ident not in hidden]
    single_builders: dict[str, ThemeBuilder] = {
        "finances": theme_finances,
        "freelance": theme_freelance,
        "budget": theme_budget,
        "maison": build_home_remote_theme,
        "voiture": build_car_theme,
        "pacing": safe_pacing_theme,
        "papiers": build_files_theme,
        "notes": build_notes_theme,
        "patrimoine": build_wealth_theme,
        "emprunt": build_loan_theme,
        "courses": build_groceries_theme,
        "deplacements": theme_trips,
        "musique": theme_music,
    }

    added_builders = gathered("themes", "THEMES")
    for ident in order:
        if ident in added_builders:
            themes.extend(added_builders[ident]())
        elif ident in ("sante", "forme"):
            if health_pair is None:
                health_pair = build_health_and_fitness()
            health_theme = health_pair.get(ident)
            if health_theme:
                themes.append(health_theme)
        elif ident in single_builders:
            built = single_builders[ident]()
            if built:
                themes.append(built)
        elif ident in free_themes:
            theme = free_themes[ident]
            theme["titre"] = TITLES[ident]
            themes.append(theme)

    _append_auto_themes(themes, hidden.union(order))
    return themes
