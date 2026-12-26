"""A car nobody described in `config/owner.json`: typed in the settings, or read by a service plugged in around."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api import state  # noqa: E402
from api.home import car as home_car  # noqa: E402
from core import followed_car as followed  # noqa: E402
from core.owner import Owner, OwnerCar  # noqa: E402

ZOE = {"voiture": {"nom": " Renault  Zoé R135 ", "immatriculation": "AB-123-CD", "km_achat": 12000, "achat": ""}}
READING = {"name": "Zoé", "battery": 64, "electric_range": 210, "plugged": True, "charging": True}
DESCRIBED = Owner(car=OwnerCar(name="Marque 1 GT", model="Marque 1", short="1"))


def _patched(case: unittest.TestCase, target: Any, name: str, value: Any) -> None:
    patch = mock.patch.object(target, name, value)
    patch.start()
    case.addCleanup(patch.stop)


class FollowedCarTests(unittest.TestCase):
    """Whose word names the car."""

    def setUp(self) -> None:
        _patched(self, followed, "owner", Owner)
        _patched(self, followed, "given", lambda _kind: None)

    def test_a_typed_name_is_split_like_the_owner_s_file(self) -> None:
        car = followed.followed_car(ZOE)
        self.assertEqual((car.name, car.model, car.short), ("Renault Zoé R135", "Renault Zoé", "Zoé"))
        self.assertEqual(followed.followed_car({"voiture": {"nom": "Titine"}}).short, "Titine")

    def test_there_is_no_car_until_somebody_names_it(self) -> None:
        for settings in ({}, {"voiture": {}}, {"voiture": {"nom": " "}}):
            self.assertFalse(followed.has_car(settings))
        self.assertTrue(followed.has_car(ZOE))

    def test_the_service_around_names_it_when_nobody_did(self) -> None:
        with mock.patch.object(followed, "given", lambda _kind: READING):
            self.assertTrue(followed.has_car({}))
            self.assertEqual(followed.followed_car({}).name, "Zoé")
            self.assertEqual(followed.followed_car(ZOE).name, "Renault Zoé R135")

    def test_the_owner_s_file_comes_first_and_leaves_nothing_to_type(self) -> None:
        self.assertIn("voiture", state.context_schemas({}))
        with mock.patch.object(followed, "owner", lambda: DESCRIBED):
            self.assertEqual(followed.followed_car(ZOE), DESCRIBED.car)
            self.assertTrue(followed.has_car({"voiture": {"documents": {}}}))
            self.assertFalse(followed.has_car({}))
            self.assertNotIn("voiture", state.context_schemas({}))

    def test_the_charges_of_the_car_are_marked_or_named(self) -> None:
        charges = [
            {"libelle": "Maif", "organisme": "Maif"},
            {"libelle": "Box internet", "organisme": None},
            {"libelle": "Recharge", "voiture": True},
        ]
        names = [
            [charge["libelle"] for charge in followed.car_charges(charges, {"voiture": {"prelevements": words}})]
            for words in ([], ["MAIF", " "])
        ]
        self.assertEqual(names, [["Recharge"], ["Maif", "Recharge"]])


class CarWithoutBridgeTests(unittest.TestCase):
    """GET /car and POST /car/logbook without the bridge of a maker."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.told: dict[str, Any] | None = None
        (self.folder / "routine-config.json").write_text(json.dumps(ZOE), encoding="utf-8")
        _patched(self, home_car, "config_path", lambda name: self.folder / name)
        _patched(self, home_car, "store_path", lambda name, ensure=False: self.folder / name)
        _patched(self, home_car, "CAR_BRIDGE_DIR", self.folder / "bridge")
        _patched(self, home_car, "CAR_MEMORY_FILE", self.folder / "voiture-releve.json")
        _patched(self, home_car, "CAR_STATE", {"remembered": None, "vin": None, "last_summary": None})
        _patched(self, home_car, "is_described", lambda: False)
        _patched(self, home_car, "given", lambda _kind: self.told)

    def test_a_car_kept_by_hand_asks_no_account(self) -> None:
        car = home_car.car_state()
        self.assertEqual((car["connexion"], car["commandes"], car["saisie"]), ("a_la_main", False, True))
        self.assertEqual(car["carnet"]["vehicule"], {"immatriculation": "AB-123-CD", "km_achat": 12000})

    def test_an_installed_bridge_still_asks_for_its_account(self) -> None:
        (self.folder / "bridge").mkdir()
        with mock.patch.object(home_car, "car_hosting", return_value=None):
            self.assertEqual(home_car.car_state()["connexion"], "a_connecter")

    def test_the_reading_of_a_service_takes_the_words_of_the_bridge_and_is_kept(self) -> None:
        self.told = {**READING, "charge_minutes": 95, "locked": False, "climate": True, "read_at": "2026-12-25T02:00"}
        car = home_car.car_state()
        expected = {"batterie": 64, "autonomie_elec": 210, "charge": "InProgress", "charge_reste": "PT95M"}
        self.assertEqual({key: car["etat"][key] for key in expected}, expected)
        self.assertEqual(
            (car["connexion"], car["etat"]["portes"], car["etat"]["clim"]), ("service", ["Unlocked"], "Enabled")
        )
        kept = json.loads((self.folder / "voiture-releve.json").read_text(encoding="utf-8"))
        self.assertEqual(kept["etat"]["batterie"], 64)

    def test_what_the_service_does_not_say_stays_unknown(self) -> None:
        self.told = {"battery": 50}
        known = {key: value for key, value in home_car.car_state()["etat"].items() if value is not None}
        self.assertEqual(known, {"batterie": 50})

    def test_a_due_date_is_added_moved_then_taken_away(self) -> None:
        due = home_car.car_logbook_write({"prevoir": {"titre": " Contrôle technique ", "date": "2027-03-01"}})[
            "echeances"
        ][0]
        self.assertEqual((due["titre"], due["date"], due["ajoutee"]), ("Contrôle technique", "2027-03-01", True))
        moved = home_car.car_logbook_write({"echeance": {"id": due["id"], "date": "2027-04-01"}})
        self.assertEqual(moved["echeances"][0]["date"], "2027-04-01")
        self.assertEqual(home_car.car_logbook_write({"oublier": due["id"]})["echeances"], [])

    def test_a_due_date_needs_a_title_and_a_day(self) -> None:
        for entry in ({"titre": "", "date": "2027-03-01"}, {"titre": "Vidange", "date": "bientôt"}):
            with self.assertRaises(ValueError):
                home_car.car_logbook_write({"prevoir": entry})


if __name__ == "__main__":
    unittest.main()
