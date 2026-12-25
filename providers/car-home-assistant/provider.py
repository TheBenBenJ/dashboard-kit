"""The last reading of a car, by the Home Assistant that already speaks to its maker.

Each brand names its readings its own way, in the language of the installation. They are recognised by their kind
(`device_class`), their unit and a few words of French and English; what is not found is left out, never guessed.
"""

import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from kit.contract import Context, ProviderError
from kit.homeassistant import ask
from kit.shapes import CarData
from kit.wording import SPACE

DOMAINS = ("sensor", "binary_sensor", "device_tracker", "lock", "climate")
# The readings of the devices that count a distance: a car is one of them, whatever its maker.
TEMPLATE = """{% set seen = namespace(devices=[], all=[]) %}
{% for state in states.sensor if state.attributes.get('device_class') == 'distance' %}
{% set seen.devices = seen.devices + [device_id(state.entity_id)] %}
{% endfor %}
{% for device in seen.devices | reject('none') | unique %}
{% for ident in device_entities(device) if ident.split('.')[0] in DOMAINS and states[ident] %}
{% set state = states[ident] %}
{% set seen.all = seen.all + [{'id': ident, 'name': state.name, 'state': state.state,
 'class': state.attributes.get('device_class') or '', 'unit': state.attributes.get('unit_of_measurement') or '',
 'lat': state.attributes.get('latitude'), 'lon': state.attributes.get('longitude'),
 'device': device_attr(device, 'name_by_user') or device_attr(device, 'name') or '',
 'read': (state.last_reported or state.last_updated).isoformat()}] %}
{% endfor %}{% endfor %}{{ seen.all | to_json }}""".replace("DOMAINS", json.dumps(DOMAINS))
KM_PER_MILE = 1.609344
MINUTES = {"s": 1 / 60, "min": 1, "h": 60, "d": 1440}
SILENT = ("unknown", "unavailable", "")
CHARGING = ("charging", "charge in progress", "in progress", "charging ac", "charging dc")
PLUGGED = ("plugged", "plugged in", "connected")
CLIMATE_OFF = (*SILENT, "off")
HIDDEN = "no"  # the choice that keeps the place of the car for its owner

MILEAGE = r"mileage|odometer|kilometrage|compteur"
FUEL = r"fuel|tank|carburant|essence|diesel|reservoir"
RANGE = r"range|autonom|empty"
FUEL_RANGE = rf"(?=.*({FUEL}))(?=.*({RANGE}))"
HEALTH = r"health|sante|\bsoh\b"
OTHER_RANGE = rf"{FUEL}|ideal|\best\b|estim|trip|trajet|since|depuis"
OTHER_LEVEL = rf"target|cible|limit|usable|arriv|{HEALTH}|service|\b12\b"


@dataclass(frozen=True, slots=True)
class Reading:
    """One entity of the car; `text` is its identifier then its name, in plain letters, without that of the car."""

    domain: str
    text: str
    kind: str
    unit: str
    state: str
    read_at: str
    place: tuple[float, float] | None

    @property
    def number(self) -> float | None:
        """Its value, None while the car does not answer."""
        try:
            return float(self.state)
        except ValueError:
            return None


def _plain(text: str) -> str:
    """Lower case, without accents nor signs."""
    letters = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", letters).split())


def _reading(entity: dict[str, Any]) -> Reading:
    domain, _, ident = entity["id"].partition(".")
    text, car = _plain(f"{ident} {entity['name']}"), _plain(entity["device"])
    lat, lon = entity["lat"], entity["lon"]
    return Reading(
        domain=domain,
        text=text.replace(car, " ") if car else text,  # a Range Rover has no more range than another
        kind=entity["class"],
        unit=entity["unit"],
        state=entity["state"],
        read_at=entity["read"],
        place=None if lat is None or lon is None else (float(lat), float(lon)),
    )


@dataclass(frozen=True, slots=True)
class Car:
    """The readings of one device, looked up by what they are."""

    name: str
    readings: tuple[Reading, ...]

    def find(self, domain: str, words: str = "", *, but: str = "", kind: str = "", unit: str = "") -> Reading | None:
        """The first reading that is all this, and answers."""
        for item in self.readings:
            is_kind = item.domain == domain and (not kind or item.kind == kind) and (not unit or item.unit == unit)
            is_named = re.search(words, item.text) and not (but and re.search(but, item.text))
            if is_kind and is_named and item.state not in SILENT:
                return item
        return None

    def distance(self, words: str, but: str = "") -> int | None:
        """A distance in kilometres."""
        found = self.find("sensor", words, but=but, kind="distance")
        if found is None or found.number is None:
            return None
        return round(found.number * (KM_PER_MILE if found.unit == "mi" else 1))

    def level(self, words: str, but: str = "", kind: str = "") -> int | None:
        """A level in percent."""
        found = self.find("sensor", words, but=but, kind=kind, unit="%")
        return None if found is None or found.number is None else round(found.number)

    def says(self, words: str, states: tuple[str, ...]) -> bool | None:
        """Whether a reading made of words, not of figures, is in one of these states."""
        told = [item for item in self.readings if item.domain == "sensor" and not item.unit and item.number is None]
        named = [_plain(item.state) for item in told if re.search(words, item.text) and item.state not in SILENT]
        return any(state in states for state in named) if named else None

    def is_on(self, words: str, kind: str = "", but: str = "") -> bool | None:
        """Whether something with two states is on."""
        found = self.find("binary_sensor", words, kind=kind, but=but)
        return None if found is None else found.state == "on"


def _cars(entities: Iterable[dict[str, Any]]) -> list[Car]:
    """The devices that count the kilometres of a car: a phone counts those of its owner under another name."""
    devices: dict[str, list[Reading]] = {}
    for entity in entities:
        devices.setdefault(entity["device"], []).append(_reading(entity))
    cars = [Car(name, tuple(readings)) for name, readings in devices.items()]
    return [car for car in cars if car.distance(MILEAGE) is not None]


def _is_charging(car: Car) -> bool | None:
    told = car.is_on("", kind="battery_charging")
    return car.says("charg", CHARGING) if told is None else told


def _is_plugged(car: Car) -> bool | None:
    for told in (car.is_on("", kind="plug"), car.is_on("charg.*cable|cable.*charg")):
        if told is not None:
            return told
    return car.says(r"\bplug|branch|charg.*(connection|connexion|cable)", PLUGGED)


def _charge_minutes(car: Car) -> int | None:
    left = car.find("sensor", "charg", but="last|since|depuis", kind="duration")
    if left is None or not left.number:
        return None
    return round(left.number * MINUTES.get(left.unit, 1)) or None


def _is_locked(car: Car) -> bool | None:
    lock = car.find("lock", but="cable|port|charg|trunk|coffre|hayon")
    if lock is not None:
        return {"locked": True, "unlocked": False}.get(lock.state)
    is_open = car.is_on("", kind="lock")
    return None if is_open is None else not is_open


def _is_air_on(car: Car) -> bool | None:
    air = car.find("climate", but="overheat|surchauffe")
    if air is not None:
        return air.state not in CLIMATE_OFF
    return car.is_on("hvac|climat|precond", but="overheat|surchauffe|enabled")


def _temperature(car: Car) -> int | None:
    outside = car.find("sensor", "outside|outdoor|exterieur", kind="temperature")
    return None if outside is None or outside.number is None else round(outside.number)


def _place(car: Car) -> tuple[float, float] | None:
    return next((item.place for item in car.readings if item.domain == "device_tracker" and item.place), None)


def _described(car: Car, *, is_placed: bool) -> CarData:
    """The reading as the page wants it."""
    battery = car.level("batter|charge", but=f"{OTHER_LEVEL}|{FUEL}", kind="battery")
    electric, fuel = car.distance(RANGE, OTHER_RANGE), car.distance(FUEL_RANGE)
    if battery is None and fuel is None:
        electric, fuel = None, electric  # a car without a battery only says « range »
    place = _place(car) if is_placed else None
    is_charging = _is_charging(car)
    return CarData(
        name=car.name,
        battery=battery,
        electric_range=electric,
        fuel=car.level(FUEL),
        fuel_range=fuel,
        mileage=car.distance(MILEAGE),
        plugged=_is_plugged(car) or is_charging,
        charging=is_charging,
        charge_minutes=_charge_minutes(car) if is_charging else None,
        locked=_is_locked(car),
        climate=_is_air_on(car),
        temperature=_temperature(car),
        battery_health=car.level(HEALTH),
        lat=place[0] if place else None,
        lon=place[1] if place else None,
        read_at=max(item.read_at for item in car.readings),
    )


def _chosen(context: Context) -> Car:
    """The car of the settings, or the only one."""
    cars, wanted = _cars(ask(context, TEMPLATE)), _plain(context.text("car"))
    if not cars:
        raise ProviderError(
            "Home Assistant ne suit aucune voiture : ajoutes-y d'abord l'intégration de sa marque, "
            "et vérifie qu'elle donne le kilométrage"
        )
    named = [car for car in cars if wanted in _plain(car.name)] if wanted else cars
    if len(named) != 1:
        names = ", ".join(car.name for car in cars)
        raise ProviderError(f"écris le nom de ta voiture, comme Home Assistant la nomme ({names})")
    return named[0]


def collect(context: Context) -> CarData:
    """The last reading: nothing here wakes the car, Home Assistant follows the rhythm its maker allows."""
    return _described(_chosen(context), is_placed=context.text("place") != HIDDEN)


def test(context: Context) -> str:
    """Say what is read, so that a missing figure is seen before the page is opened."""
    car = collect(context)
    facts = (
        (car.battery, "% de batterie"),
        (car.electric_range, "km électriques"),
        (car.fuel, "% de carburant"),
        (car.fuel_range, "km de carburant"),
        (car.mileage, "km au compteur"),
    )
    told = ", ".join(f"{value:,}{SPACE}{unit}".replace(",", SPACE) for value, unit in facts if value is not None)
    return f"{car.name} : {told}."
