"""The car this installation follows, whoever says it.

`config/owner.json` describes the owner's car, read through the bridge of its maker (`api/home/car.py`). Without it, the
car is the one typed in the settings of Voiture: its name, its plate, the day it was bought, the fixed charges that are
hers. A service plugged in around this program (Home Assistant…) may add its reading (`car.json`,
docs/workflows/given.md), and its name when nobody typed one.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

from core.car_records import car_name
from core.given import given
from core.given_records import records_of
from core.owner import OwnerCar, owner
from core.paths import config_path

SETTINGS_FILE, SECTION = "routine-config.json", "voiture"
CAR = "car"
MODEL_WORDS = 2  # « Renault Zoé R135 »: the maker, the model, then the version
VEHICLE_KEYS = ("immatriculation", "achat", "km_achat")  # the lasting facts, as the logbook names them


def is_described() -> bool:
    """Whether the owner's file describes the car: the person then has nothing to type."""
    return owner().car != OwnerCar()


def _typed(settings: Mapping[str, Any]) -> dict[str, Any]:
    section = settings.get(SECTION)
    return section if isinstance(section, dict) else {}


def _told_name(settings: Mapping[str, Any]) -> str:
    """The name typed, else the one of its papers, else the one the service plugged in around gives, else nothing."""
    name = _typed(settings).get("nom") or car_name(records_of(CAR, "car")) or (given(CAR) or {}).get("name") or ""
    return " ".join(str(name).split())


def followed_car(settings: Mapping[str, Any]) -> OwnerCar:
    """The identity of the car: the owner's file, else the name told, else the neutral one."""
    name = _told_name(settings)
    if is_described() or not name:
        return owner().car
    words = name.split()
    return OwnerCar(name=name, model=" ".join(words[:MODEL_WORDS]), short=" ".join(words[1:MODEL_WORDS]) or name)


def has_car(settings: Mapping[str, Any]) -> bool:
    """Whether there is a car to show."""
    return bool(settings.get(SECTION)) if is_described() else bool(_told_name(settings) or records_of(CAR))


def read_followed_car() -> OwnerCar:
    """The identity of the car, for the page server: the settings change while it runs."""
    return followed_car(json.loads(config_path(SETTINGS_FILE).read_text(encoding="utf-8")))


def typed_vehicle(settings: Mapping[str, Any]) -> dict[str, Any]:
    """The lasting facts typed in the settings, under the names of the logbook."""
    typed = _typed(settings)
    return {key: typed[key] for key in VEHICLE_KEYS if typed.get(key)}


def car_charges(charges: Iterable[dict[str, Any]], settings: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The fixed charges of the budget that are the car's: marked so, or named by a word of the settings."""
    words = [str(word).lower() for word in _typed(settings).get("prelevements") or [] if str(word).strip()]
    return [
        charge
        for charge in charges
        if charge.get(SECTION)
        or any(word in f"{charge.get('libelle')} {charge.get('organisme')}".lower() for word in words)
    ]
