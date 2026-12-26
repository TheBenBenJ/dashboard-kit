"""Pure rules of the followed club's match card: which elevens can be drawn, and the squad shown otherwise."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

STARTING_ELEVEN = 11
MAX_OPEN_PLACES = 1
OPEN_PLACE = "?"
SIDES = ("domicile", "exterieur")
SQUAD_LINE_LABELS = ("Gardiens", "Défenseurs", "Milieux", "Attaquants")


@dataclass(slots=True)
class SquadLine:
    """One line of the club squad: its label and the called-up players."""

    label: str
    players: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys read by the match card."""
        return {"libelle": self.label, "joueurs": self.players}


def is_full_eleven(side: dict[str, Any] | None) -> bool:
    """Whether a side has eleven players, its system has ten outfield places, and at most one place is open."""
    players = (side or {}).get("joueurs") or []
    outfield = sum(int(count) for count in re.findall(r"\d+", str((side or {}).get("systeme") or "")))
    return (
        len(players) == STARTING_ELEVEN
        and outfield == STARTING_ELEVEN - 1
        and sum(str(player).strip() == OPEN_PLACE for player in players) <= MAX_OPEN_PLACES
    )


def drawable_probable(entry: dict[str, Any], club_side: str) -> dict[str, Any]:
    """The probable line-ups without the elevens that cannot be drawn (`joueurs` and `systeme` removed)."""
    probable = dict(entry.get("probable") or {})
    contradicted = bool((entry.get("groupe") or {}).get("joueurs")) and not probable.get("controle_groupe")
    for name in SIDES:
        side = probable.get(name)
        if side and (not is_full_eleven(side) or (name == club_side and contradicted)):
            probable[name] = without_eleven(side)
    return probable


def without_eleven(side: dict[str, Any]) -> dict[str, Any]:
    """The same side without its players, its system, and the note that commented them."""
    return {key: value for key, value in side.items() if key not in ("joueurs", "systeme", "note", "remplacants")}


def squad_lines(squad: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The club squad by position when its article separates the four lines, else in a single line."""
    lines = (squad or {}).get("lignes") or []
    if len(lines) == len(SQUAD_LINE_LABELS):
        return [SquadLine(label, names).to_dict() for label, names in zip(SQUAD_LINE_LABELS, lines, strict=True)]
    names = (squad or {}).get("joueurs") or []
    return [SquadLine("Groupe", names).to_dict()] if names else []
