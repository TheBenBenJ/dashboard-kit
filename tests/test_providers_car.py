"""The car read through Home Assistant: each maker names its readings its own way."""

import json
import unittest
from typing import Any

from kit.contract import Context, ProviderError
from kit.shapes import CarData
from tests.support import NOW, ZONE, KitTest, provider

READ = "2026-12-24T18:30:00+00:00"


def plugged(**settings: str) -> Context:
    """The context of a saved service."""
    return Context({"url": "http://ha.local:8123/", "token": "long", **settings}, NOW, ZONE, connection="c1")


def entity(device: str, ident: str, name: str, state: str, kind: str = "", unit: str = "") -> dict[str, Any]:
    """One line of the answer of Home Assistant."""
    told = {"id": ident, "name": f"{device} {name}", "state": state, "class": kind, "unit": unit}
    return {**told, "lat": None, "lon": None, "device": device, "read": READ}


def placed(device: str, ident: str) -> dict[str, Any]:
    """The place where a device was last seen."""
    return {**entity(device, ident, "Emplacement", "not_home"), "lat": 47.2, "lon": -1.55}


# The names Renault, Tesla and Volvo have in Home Assistant, the first in French.
ZOE = [
    entity("Zoé", "sensor.zoe_batterie", "Batterie", "64", "battery", "%"),
    entity("Zoé", "sensor.zoe_autonomie_de_la_batterie", "Autonomie de la batterie", "210", "distance", "km"),
    entity("Zoé", "sensor.zoe_kilometrage", "Kilométrage", "41230.4", "distance", "km"),
    entity("Zoé", "sensor.zoe_etat_de_charge", "État de charge", "charge_in_progress", "enum"),
    entity("Zoé", "sensor.zoe_temps_de_charge_restant", "Temps de charge restant", "95", "duration", "min"),
    entity("Zoé", "sensor.zoe_etat_de_la_prise", "État de la prise", "plugged", "enum"),
    entity("Zoé", "binary_sensor.zoe_en_charge", "En charge", "on", "battery_charging"),
    entity("Zoé", "binary_sensor.zoe_branchee", "Branchée", "on", "plug"),
    entity("Zoé", "sensor.zoe_temperature_exterieure", "Température extérieure", "9.4", "temperature", "°C"),
    placed("Zoé", "device_tracker.zoe_emplacement"),
]
TESLA = [
    entity("Model 3", "sensor.model_3_charge_limit", "Charge limit", "80", "battery", "%"),
    entity("Model 3", "sensor.model_3_battery_level", "Battery level", "55", "battery", "%"),
    entity("Model 3", "sensor.model_3_ideal_battery_range", "Ideal battery range", "300", "distance", "mi"),
    entity("Model 3", "sensor.model_3_battery_range", "Battery range", "200", "distance", "mi"),
    entity("Model 3", "sensor.model_3_odometer", "Odometer", "10000", "distance", "mi"),
    entity("Model 3", "sensor.model_3_charging", "Charging", "stopped", "enum"),
    entity("Model 3", "sensor.model_3_charger_power", "Charger power", "0", "power", "kW"),
    entity("Model 3", "binary_sensor.model_3_charge_cable", "Charge cable", "off", "connectivity"),
    entity("Model 3", "lock.model_3_charge_cable_lock", "Charge cable lock", "unlocked"),
    entity("Model 3", "lock.model_3_lock", "Lock", "locked"),
    entity("Model 3", "climate.model_3_cabin_overheat_protection", "Cabin overheat protection", "cool"),
    entity("Model 3", "climate.model_3_climate", "Climate", "off"),
]
ROVER = [
    entity("Range Rover", "sensor.range_rover_odometer", "Odometer", "88000", "distance", "km"),
    entity("Range Rover", "sensor.range_rover_empty_tank", "Distance to empty tank", "540", "distance", "km"),
    entity("Range Rover", "sensor.range_rover_fuel_level", "Fuel level", "72", "", "%"),
    entity("Range Rover", "binary_sensor.range_rover_lock", "Lock", "on", "lock"),
]
PHONE = [
    entity("Téléphone", "sensor.telephone_distance", "Distance", "5200", "distance", "m"),
    entity("Téléphone", "sensor.telephone_batterie", "Batterie", "80", "battery", "%"),
]


class HomeAssistantCar(KitTest):
    """`car-home-assistant`."""

    module = provider("car-home-assistant")

    def read(self, entities: list[dict[str, Any]], **settings: str) -> CarData:
        self.web(lambda _: json.dumps(entities))
        data: CarData = self.module.collect(plugged(**settings))
        return data

    def test_a_car_read_in_french(self) -> None:
        self.assertEqual(
            self.read([*PHONE, *ZOE]),
            CarData(
                name="Zoé",
                battery=64,
                electric_range=210,
                mileage=41230,
                plugged=True,
                charging=True,
                charge_minutes=95,
                temperature=9,
                lat=47.2,
                lon=-1.55,
                read_at=READ,
            ),
        )

    def test_a_car_read_in_english_and_in_miles(self) -> None:
        car = self.read(TESLA)
        self.assertEqual((car.battery, car.electric_range, car.mileage), (55, 322, 16093))
        self.assertEqual((car.charging, car.plugged, car.locked, car.climate), (False, False, True, False))

    def test_the_name_of_the_car_is_not_a_reading(self) -> None:
        car = self.read(ROVER)
        self.assertEqual((car.electric_range, car.fuel_range, car.fuel, car.mileage), (None, 540, 72, 88000))
        self.assertIs(car.locked, False)

    def test_a_range_alone_is_that_of_the_fuel_without_a_battery(self) -> None:
        petrol = [ROVER[0], entity("Range Rover", "sensor.range_rover_range", "Range", "430", "distance", "km")]
        car = self.read(petrol)
        self.assertEqual((car.electric_range, car.fuel_range), (None, 430))

    def test_a_silent_car_says_nothing_rather_than_a_guess(self) -> None:
        silent = [{**item, "state": "unavailable"} if "kilometrage" not in item["id"] else item for item in ZOE]
        car = self.read(silent, place="no")
        self.assertEqual(car, CarData(name="Zoé", mileage=41230, read_at=READ))

    def test_the_place_is_left_out_when_the_person_says_so(self) -> None:
        self.assertIsNone(self.read(ZOE, place="no").lat)

    def test_among_several_cars_the_person_names_theirs(self) -> None:
        self.assertEqual(self.read([*ZOE, *TESLA], car="zoe").name, "Zoé")
        with self.assertRaisesRegex(ProviderError, r"écris le nom de ta voiture.*Zoé, Model 3"):
            self.read([*ZOE, *TESLA])

    def test_a_home_without_a_car_is_told_what_to_add(self) -> None:
        with self.assertRaisesRegex(ProviderError, "aucune voiture"):
            self.read(PHONE)

    def test_the_trial_says_what_is_read(self) -> None:
        self.web(lambda _: json.dumps(ZOE))
        said = "Zoé : 64\u00a0% de batterie, 210\u00a0km électriques, 41\u00a0230\u00a0km au compteur."
        self.assertEqual(self.module.test(plugged()), said)


if __name__ == "__main__":
    unittest.main()
