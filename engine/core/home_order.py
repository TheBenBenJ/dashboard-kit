"""Order of the « Raccourcis Maison » remote: the one of Apple's Home app.

The shortcuts of the « Maison » folder come in the Shortcuts app's order, which is not the Home app's;
`routine-config.json` (`maison.ordre`) writes the Home app's order once (scenes, then each room and its accessories),
and `order_shortcuts` sorts the shortcut names by it before `GET /maison` sends them. The page draws the scenes and each
room's accessories in the order it receives them. Pure: no file, no clock.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Any

UNLISTED = 10**6  # rank of a scene, room or accessory the order does not name: after the named ones


def _comparable(text: Any) -> str:
    """NFC, case-folded and trimmed, so that « Séjour » typed by hand matches the HomeKit name."""
    return unicodedata.normalize("NFC", str(text or "")).casefold().strip()


@dataclass(slots=True)
class HomeOrder:
    """The Home app's order: scene names, then room names, each with its accessory names as Home shows them."""

    scenes: list[str] = field(default_factory=list)
    rooms: dict[str, list[str]] = field(default_factory=dict)

    @classmethod
    def from_config(cls, raw: Any) -> HomeOrder:
        """Read `maison.ordre`: `scenes` a list, `pieces` an object whose key order is the room order."""
        if not isinstance(raw, dict):
            return cls()
        scenes = [str(name) for name in raw.get("scenes") or [] if isinstance(name, str)]
        rooms_raw = raw.get("pieces")
        if not isinstance(rooms_raw, dict):
            rooms_raw = {}
        rooms = {
            str(room): [str(name) for name in names if isinstance(name, str)]
            for room, names in rooms_raw.items()
            if isinstance(names, list)
        }
        return cls(scenes=scenes, rooms=rooms)

    def names(self, room: Any, *candidates: Any) -> bool:
        """Whether the order lists one of `candidates` in `room`: the Mac's generator shows every accessory it names."""
        accessories = next((names for name, names in self.rooms.items() if _comparable(name) == _comparable(room)), [])
        return _rank(accessories, *candidates) != UNLISTED

    def to_dict(self) -> dict[str, Any]:
        """Wire shape of `GET /maison` `ordre`: `pieces` is the room order the page follows."""
        return {"scenes": list(self.scenes), "pieces": list(self.rooms)}


@dataclass(slots=True)
class StandHome:
    """The accessories the stand (« Socle ») offers, as Home names them: its desk buttons, and « Je rentre »'s lamps."""

    desk: list[str] = field(default_factory=list)
    coming_home: list[str] = field(default_factory=list)

    @classmethod
    def from_config(cls, raw: Any) -> StandHome:
        """Read `config/stand.json`: `bureau` and `retour`, two lists of names."""
        if not isinstance(raw, dict):
            return cls()
        return cls(desk=_names(raw.get("bureau")), coming_home=_names(raw.get("retour")))

    def to_dict(self) -> dict[str, Any]:
        """Wire shape of `GET /home` `socle`."""
        return {"bureau": list(self.desk), "retour": list(self.coming_home)}


def _names(raw: Any) -> list[str]:
    """The texts of a configured list; anything else is left out."""
    return [name for name in raw if isinstance(name, str)] if isinstance(raw, list) else []


def _rank(names: list[str], *candidates: Any) -> int:
    """Position of the first candidate found in `names`, else UNLISTED."""
    wanted = [_comparable(name) for name in names]
    for candidate in candidates:
        key = _comparable(candidate)
        if key and key in wanted:
            return wanted.index(key)
    return UNLISTED


def _sort_key(order: HomeOrder, meta: Any) -> tuple[int, int]:
    """(room rank, rank inside its group) of a shortcut from its index entry; unknown ones keep their place last."""
    if not isinstance(meta, dict):
        return (UNLISTED, UNLISTED)
    if meta.get("genre") == "scene":
        return (0, _rank(order.scenes, meta.get("libelle"), meta.get("groupe")))
    if meta.get("genre") == "accessoire":
        room = meta.get("piece")
        room_rank = _rank(list(order.rooms), room)
        accessories = next((names for name, names in order.rooms.items() if _comparable(name) == _comparable(room)), [])
        return (room_rank, _rank(accessories, meta.get("libelle"), meta.get("accessoire")))
    return (UNLISTED, UNLISTED)


def order_shortcuts(names: list[str], index: dict[str, Any], order: HomeOrder) -> list[str]:
    """The shortcut names sorted by the Home app's order; a stable sort, so ties keep the Shortcuts app's order.

    Scenes sort among scenes and accessories inside their room: the page groups them, only their relative order
    matters. `index` maps an NFC shortcut name to its entry of `maison-index.json`.
    """
    if not order.scenes and not order.rooms:
        return list(names)
    return sorted(names, key=lambda name: _sort_key(order, index.get(unicodedata.normalize("NFC", name))))
