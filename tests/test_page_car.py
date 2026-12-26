"""The screen « Voiture », from what a service reads and what the papers of the car say."""

import unittest
from datetime import datetime
from typing import Any

from kit.merge import merge
from kit.page.car import car_blocks, car_tiles
from kit.shapes import CarData, to_wire

NOW = datetime(2026, 12, 25, 9, 0)
ZOE = to_wire(CarData(name="Zoé", battery=64, mileage=12_400, charging=True, charge_minutes=95, locked=True))
CLIO = {"name": "Renault Clio", "plate": "AB-123-CD", "km": 58_900, "km_day": "2026-12-01"}


def record(kind: str, **values: Any) -> dict[str, Any]:
    """A record as the page receives it, named after its place in the test."""
    return {"id": f"{kind}-{values['name']}", "kind": kind, "values": values, "said": {}}


def data(*records: dict[str, Any], reading: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the services and the person give of their cars."""
    written = {"records": list(records), "about": "", "settings": {}}
    return merge("car", [*([reading] if reading else []), written])


class TheScreen(unittest.TestCase):
    """Its cards."""

    def block(self, *records: dict[str, Any], reading: dict[str, Any] | None = None) -> dict[str, Any]:
        """The cards, without the summary and the documents around."""
        return car_blocks(data(*records, reading=reading), NOW)[1]

    def dues(self, *records: dict[str, Any], reading: dict[str, Any] | None = None) -> list[tuple[str, str, str]]:
        """What is due: its title, its day and its distance."""
        block = self.block(*records, reading=reading)
        return [(due["titre"], due["date"] or "", due["distance"]) for due in block["echeances"]]

    def test_nothing_is_shown_before_a_first_record_or_service(self) -> None:
        self.assertEqual(car_blocks(data(), NOW), [])

    def test_a_reading_goes_to_the_record_of_the_same_car(self) -> None:
        (car,) = self.block(record("car", name="Renault Zoé", plate="ZO-123-ES"), reading=ZOE)["voitures"]
        self.assertEqual((car["nom"], car["connexion"]), ("Renault Zoé", "service"))
        self.assertEqual(car["carnet"]["vehicule"]["immatriculation"], "ZO-123-ES")
        shown = {key: car["etat"][key] for key in ("km", "batterie", "charge", "charge_reste", "portes")}
        self.assertEqual(
            shown,
            {"km": 12_400, "batterie": 64, "charge": "InProgress", "charge_reste": "PT95M", "portes": ["Locked"]},
        )

    def test_two_cars_are_told_apart(self) -> None:
        cars = self.block(record("car", **CLIO), record("car", name="Tesla Model 3"), reading=ZOE)["voitures"]
        self.assertEqual([car["nom"] for car in cars], ["Renault Clio", "Tesla Model 3", "Zoé"])

    def test_a_car_nobody_reads_says_the_last_mileage_written(self) -> None:
        (car,) = self.block(record("car", **CLIO))["voitures"]
        self.assertEqual(
            (car["connexion"], car["etat"]["km"], car["etat"]["releve"]), ("a_la_main", 58_900, "2026-12-01")
        )

    def test_a_distance_is_counted_from_the_mileage_known(self) -> None:
        belt = record("due", name="Courroie", km=60_000)
        self.assertEqual(self.dues(record("car", **CLIO), belt), [("Courroie", "", "dans 1\u202f100 km")])
        self.assertEqual(self.dues(belt), [("Courroie", "", "à 60\u202f000 km")])
        late = record("due", name="Courroie", km=58_000)
        self.assertEqual(self.dues(record("car", **CLIO), late), [("Courroie", "", "dépassé de 900 km")])

    def test_the_first_inspection_comes_four_years_after_the_first_registration(self) -> None:
        self.assertEqual(
            self.dues(record("car", name="Clio", first="2024-02-29")), [("Contrôle technique", "2028-02-28", "")]
        )
        self.assertEqual(self.dues(record("car", name="Clio", first="2015-03-01")), [])

    def test_the_next_inspection_comes_two_years_after_the_last_one(self) -> None:
        car = record("car", name="Clio", first="2024-02-29")
        done = record("service", name="Contrôle technique favorable", day="2025-06-10")
        self.assertEqual(self.dues(car, done), [("Contrôle technique", "2027-06-10", "")])

    def test_an_inspection_the_person_wrote_wins(self) -> None:
        done = record("service", name="Contrôle technique", day="2024-06-10")
        written = record("due", name="Contrôle technique", day="2027-01-15")
        self.assertEqual(self.dues(done, written), [("Contrôle technique", "2027-01-15", "")])

    def test_what_was_done_since_is_no_longer_due(self) -> None:
        due = record("due", name="Révision", day="2026-12-01")
        self.assertEqual(self.dues(due, record("service", name="Révision et vidange", day="2026-11-20")), [])
        before = record("service", name="Révision et vidange", day="2025-11-20")
        self.assertEqual(len(self.dues(due, before)), 1)

    def test_the_end_of_a_contract_is_to_plan_until_it_is_over(self) -> None:
        lease = record("cost", name="Location", amount=240, until="2027-03-31")
        over = record("cost", name="Garantie", amount=12, until="2026-01-31")
        self.assertEqual(self.dues(lease, over), [("Location, fin du contrat", "2027-03-31", "")])

    def test_each_cost_is_brought_back_to_a_month(self) -> None:
        costs = self.block(
            record("cost", name="Parking", amount=30), record("cost", name="Assurance", amount=600, every="12")
        )["couts"]
        self.assertEqual([(cost["libelle"], cost["montant"]) for cost in costs], [("Assurance", 50), ("Parking", 30)])


class TheHomePage(unittest.TestCase):
    """What it says of the car."""

    def told(self, *records: dict[str, Any]) -> list[tuple[str, str]]:
        """The reminders."""
        return [(tile.title, tile.reason) for tile in car_tiles(data(*records), NOW)]

    def test_what_is_due_within_a_month_is_reminded(self) -> None:
        near = record("due", name="Révision", day="2027-01-10")
        far = record("due", name="Pneus", day="2027-05-10")
        late = record("due", name="Vignette", day="2026-12-01")
        self.assertEqual(
            self.told(near, far, late),
            [("Vignette", "Depuis le 1er déc. 2026"), ("Révision", "Avant le 10 janv. 2027")],
        )
        self.assertEqual(car_tiles(None, NOW), [])

    def test_a_mileage_that_comes_close_is_reminded(self) -> None:
        belt = record("due", name="Courroie", km=59_500)
        self.assertEqual(self.told(record("car", **CLIO), belt), [("Courroie", "Dans 600 km")])

    def test_the_summary_says_what_comes_next(self) -> None:
        summary = car_blocks(data(record("car", **CLIO), record("due", name="Révision", day="2027-01-10")), NOW)[0]
        self.assertTrue(summary["masque_rubrique"])
        self.assertEqual(summary["titre"], "Révision, avant le 10 janv. 2027")
        self.assertEqual([point["valeur"] for point in summary["points"]], ["58\u202f900 km"])


if __name__ == "__main__":
    unittest.main()
