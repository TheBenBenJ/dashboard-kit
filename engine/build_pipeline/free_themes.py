"""Free themes stage: normalize the themes written into `jour.json` and attach the calendar agenda."""

from __future__ import annotations

from typing import Any

from build.calendar import read_agenda
from build.context import DAY_DATA, INCIDENTS
from build.formatters import attach_images, sort_tables_by_date
from build.mail_reading import FAILURE_PATTERN, without_failures
from core.models import AgendaBlock

from .shapes import ThemeDict

SPORT_SECTIONS = ("sport", "foot", "f1", "match")
AGENDA_EMPTY_TEXT = "Rien de prévu sur les prochains jours."
AGENDA_MAC_NOTE = (
    "Lu dans l'app Calendrier du Mac. Les événements récurrents sont dépliés par le script : "
    "une occurrence annulée à la main peut encore apparaître."
)


def _incident_entry(incident: Any) -> tuple[str, str]:
    """Convert one incident of `jour.json` (dict or text) to a `(category, text)` pair."""
    if not isinstance(incident, dict):
        return ("routine", str(incident))
    category = incident.get("rubrique") or incident.get("source") or "routine"
    return (category, incident.get("detail") or incident.get("texte") or str(incident))


def _is_kept_tile(tile: dict[str, Any]) -> bool:
    """True for a tile that is neither a source failure nor a sport tile (sport has its own block)."""
    failure_text = str(tile.get("titre", "")) + " " + str(tile.get("motif", ""))
    return (
        not FAILURE_PATTERN.search(failure_text)
        and tile.get("theme") != "foot"
        and str(tile.get("rubrique", "")).lower() not in SPORT_SECTIONS
    )


def prepare_free_themes() -> dict[str, ThemeDict]:
    """Normalize AI-generated themes from jour.json and strip technical failures."""
    free_themes = {t["id"]: t for t in DAY_DATA["themes"]}
    for theme in free_themes.values():
        attach_images(theme["blocs"])
        sort_tables_by_date(theme["blocs"])

    for incident in DAY_DATA.get("incidents") or []:
        INCIDENTS.append(_incident_entry(incident))
    without_failures(free_themes)
    DAY_DATA["tuiles"] = [x for x in DAY_DATA.get("tuiles", []) if _is_kept_tile(x)]
    return free_themes


def attach_calendar_block(free_themes: dict[str, ThemeDict]) -> None:
    """Attach the Apple Calendar agenda block to the 'a-traiter' theme."""
    agenda = read_agenda()
    if not agenda or "a-traiter" not in free_themes:
        return
    blocks = [b for b in free_themes["a-traiter"]["blocs"] if b["type"] != "agenda"]
    blocks.append(
        AgendaBlock(
            title="Agenda",
            days=agenda["jours"],
            empty_text=AGENDA_EMPTY_TEXT,
            note=None if agenda.get("source") == "eventkit" else AGENDA_MAC_NOTE,
        ).to_dict()
    )
    free_themes["a-traiter"]["blocs"] = blocks
    if agenda.get("perime"):
        INCIDENTS.append(("a-traiter", agenda["perime"]))
