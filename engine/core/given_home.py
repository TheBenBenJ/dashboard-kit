"""The home driven by a service plugged in around this program (Home Assistant, Homebridge…), as `GET /home` says it.

The page knows a home as the shortcuts of a Mac: one to turn an accessory on, one to turn it off, one per scene, each
with its line in an index. The devices told around take that shape here, so the same screen drives them; what is on
changes at any time and is never written (`home.json` only says that a home is there).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from core.around import ask_around, tell_around
from core.clock import paris_now
from core.given import given

HOME = "home"
HOME_PATH, NOW_PATH = "/home", "/home/now"
NO_ANSWER = "l'accessoire ne répond pas"
EMPTY_TEXT = "Aucun accessoire pour l'instant : le service de ta maison n'en a donné aucun."
SCENE_PICTO = "accueil"
TURN_ON, TURN_OFF = "Allumer", "Éteindre"


@dataclass(frozen=True, slots=True)
class DeviceKind:
    """How the page calls a kind of device, its pictogram, and the words of its two gestures."""

    category: str
    picto: str
    on_word: str = TURN_ON
    off_word: str = TURN_OFF


KINDS = {
    "light": DeviceKind("lampe", "maison"),
    "plug": DeviceKind("prise", "prise"),
    "switch": DeviceKind("interrupteur", "prise"),
    "fan": DeviceKind("ventilateur", "sun"),
    "tv": DeviceKind("télé", "tv"),
    "lock": DeviceKind("serrure", "vt-cadenas", "Verrouiller", "Déverrouiller"),
}
OTHER_KIND = DeviceKind("prise", "prise")


@dataclass(frozen=True, slots=True)
class Gesture:
    """What a touch asks: a device on or off, or a scene."""

    id: str
    is_on: bool


@dataclass(slots=True)
class DrivenHome:
    """A home as the page reads it: the gestures by name, the index that files them, and the state of the devices."""

    gestures: dict[str, Gesture] = field(default_factory=dict)
    index: dict[str, dict[str, Any]] = field(default_factory=dict)
    rooms: list[str] = field(default_factory=list)
    states: dict[str, dict[str, Any]] = field(default_factory=dict)

    def state_wire(self) -> dict[str, Any]:
        """The state of the devices, as `GET /home/state` gives it."""
        return {"accessoires": self.states, "lu_a": paris_now().strftime("%H:%M")}

    def to_dict(self) -> dict[str, Any]:
        """The answer of `GET /home`."""
        return {
            "raccourcis": [{"nom": name} for name in self.gestures],
            "dossier": "",
            "etat": self.state_wire(),
            "index": {"raccourcis": self.index, "pieces": self.rooms},
            "ordre": {"scenes": [], "pieces": self.rooms},
            "vide": EMPTY_TEXT,
        }


def is_driven() -> bool:
    """Whether a service around this program drives a home."""
    return given(HOME) is not None


def _named(devices: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """Each device with a name of its own: its room when another one has the same, then a number."""
    shared = Counter(item["name"] for item in devices)
    seen: Counter[str] = Counter()
    named = []
    for item in devices:
        name = f"{item['name']} ({item['room']})" if shared[item["name"]] > 1 and item["room"] else item["name"]
        seen[name] += 1
        named.append((name if seen[name] == 1 else f"{name} {seen[name]}", item))
    return named


def _add_device(home: DrivenHome, name: str, device: dict[str, Any]) -> None:
    kind = KINDS.get(device["kind"], OTHER_KIND)
    for word, state in ((kind.on_word, "on"), (kind.off_word, "off")):
        home.gestures[f"{word} {name}"] = Gesture(device["id"], state == "on")
        home.index[f"{word} {name}"] = {
            "genre": "accessoire",
            "accessoire": name,
            "libelle": device["name"],
            "piece": device["room"],
            "etat": state,
            "categorie": kind.category,
            "picto": kind.picto,
        }
    if device["is_on"] is None:
        home.states[name] = {"etat": None, "erreur": NO_ANSWER}
    else:
        home.states[name] = {"etat": "on" if device["is_on"] else "off"}


def to_home(told: dict[str, Any]) -> DrivenHome:
    """The home of the page, from the devices and the scenes told around; the rooms keep the order of their service."""
    home = DrivenHome(rooms=list(dict.fromkeys(item["room"] for item in told["devices"] if item["room"])))
    for scene in told["scenes"]:
        name = f"Scène {scene['name']}"
        home.gestures[name] = Gesture(scene["id"], is_on=True)
        home.index[name] = {"genre": "scene", "libelle": scene["name"], "picto": SCENE_PICTO}
    for name, device in _named(told["devices"]):
        _add_device(home, name, device)
    return home


def ask_home() -> dict[str, Any]:
    """The answer of `GET /home`, as the home was last read: the page asks for its state just after."""
    return to_home(ask_around(HOME_PATH)).to_dict()


def ask_state() -> dict[str, Any]:
    """The state of every device at this moment."""
    return to_home(ask_around(NOW_PATH)).state_wire()


def find_gestures(*names: str) -> list[Gesture] | None:
    """What these names ask, None when one of them is not in the home any more."""
    known = to_home(ask_around(HOME_PATH)).gestures
    return [known[name] for name in names] if all(name in known for name in names) else None


def make_gesture(gesture: Gesture) -> None:
    """Have it done around; ValueError in the words of the service when it refuses."""
    tell_around(HOME_PATH, {"id": gesture.id, "on": gesture.is_on})
