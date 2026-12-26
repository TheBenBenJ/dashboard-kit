"""The reminders of Accueil about a date or a mileage to come, and the words of the groceries around one product."""

from __future__ import annotations

import datetime
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS_DIR), str(TESTS_DIR.parent)]

import test_brief_data_baseline  # noqa: E402, F401  (isolates DASHBOARD_DATA before the build is imported)

from build import groceries  # noqa: E402
from build.due_reminders import booster_tiles, car_due_tiles  # noqa: E402
from build_pipeline import tiles  # noqa: E402
from core.given_records import GivenRecord  # noqa: E402

TODAY = datetime.date(2026, 12, 26)
MILEAGE = 41_200


def car_tiles(mileage: float | None = MILEAGE, **due: Any) -> list[tuple[str, str]]:
    """(priority, reason) of the tiles of one due date."""
    found = car_due_tiles({"echeances": [{"titre": "Pneus", **due}]}, mileage, TODAY)
    return [(tile["priorite"], tile["motif"]) for tile in found]


def vaccine(day: str, booster: str = "", name: str = "Tétanos") -> GivenRecord:
    """An injection, and the day of the next one."""
    return GivenRecord(day, "vaccine", {"name": name, "day": day, "next": booster})


class CarDueTests(unittest.TestCase):
    """A due date shows when its day or its mileage is near."""

    def test_by_its_day(self) -> None:
        self.assertEqual([p for p, _ in car_tiles(date="2027-02-24")], ["moyenne"])
        self.assertEqual([p for p, _ in car_tiles(date="2027-01-09")], ["haute"])
        self.assertEqual([p for p, _ in car_tiles(date="2026-12-01")], ["haute"])
        self.assertEqual(car_tiles(date="2027-02-25"), [])

    def test_by_its_mileage(self) -> None:
        self.assertEqual(car_tiles(a_km=42_700), [("moyenne", "dans 1\u00a0500\u00a0km")])
        self.assertEqual(car_tiles(a_km=41_400), [("haute", "dans 200\u00a0km")])
        self.assertEqual(car_tiles(a_km=41_000), [("haute", "dépassé de 200\u00a0km")])
        self.assertEqual(car_tiles(a_km=42_701), [])

    def test_a_mileage_nobody_knows_or_no_date_says_nothing(self) -> None:
        self.assertEqual(car_tiles(mileage=None, a_km=41_400), [])
        self.assertEqual(car_tiles(date=None), [])

    def test_only_what_is_near_is_said(self) -> None:
        self.assertEqual(car_tiles(date="2028-01-01", a_km=41_400), [("haute", "dans 200\u00a0km")])
        self.assertIn(", ou dans 200\u00a0km", car_tiles(date="2027-01-01", a_km=41_400)[0][1])


class BoosterTests(unittest.TestCase):
    """The booster of a vaccine, by its last injection."""

    def test_near_late_and_far(self) -> None:
        found = booster_tiles([vaccine("2007-01-20", "2027-01-20")], TODAY)
        self.assertEqual([(t["titre"], t["theme"]) for t in found], [("Rappel de vaccin : Tétanos", "pacing")])
        self.assertEqual(booster_tiles([vaccine("2006-11-01", "2026-11-01")], TODAY)[0]["priorite"], "haute")
        self.assertEqual(booster_tiles([vaccine("2020-02-01", "2040-02-01")], TODAY), [])

    def test_a_later_injection_ends_the_reminder(self) -> None:
        done = [vaccine("2006-11-01", "2026-11-01"), vaccine("2026-12-10", name="tétanos")]
        self.assertEqual(booster_tiles(done, TODAY), [])


class StageTests(unittest.TestCase):
    """The stage of the build that reads the records and the car."""

    def test_the_papers_reach_the_home_page(self) -> None:
        records = {
            "car": [
                GivenRecord("c", "car", {"name": "Voiture", "km": MILEAGE}),
                GivenRecord("d", "due", {"name": "Pneus", "km": 42_000}),
            ],
            "medical": [vaccine("2007-01-20", "2027-01-20")],
        }
        rows: list[dict[str, Any]] = []
        with (
            mock.patch.object(tiles, "records_of", side_effect=records.get),
            mock.patch.object(tiles, "_read_store", return_value={}),
        ):
            tiles._append_booster_tiles(rows, f"{TODAY}")
            tiles._append_car_deadline_tiles(rows, f"{TODAY}")
        self.assertEqual([row["titre"] for row in rows], ["Rappel de vaccin : Tétanos", "Pneus"])


class GroceriesHeadlineTests(unittest.TestCase):
    """The title of the reading says what is there, for one product as for several."""

    def headline(self, due: int, delivered: int = 0) -> str:
        """The title for someone who never ordered at the Drive."""
        context: Any = SimpleNamespace(last_order=None, car_cfg={}, due_items=[None] * due, next_pickup=TODAY)
        return groceries._groceries_headline(context, False, [], delivered)

    def test_without_an_order_of_the_drive(self) -> None:
        self.assertTrue(self.headline(1).startswith("1 produit à racheter pour le Drive"))
        self.assertTrue(self.headline(2).startswith("2 produits à racheter"))
        self.assertEqual(self.headline(0, delivered=3), "3 repas livrés en 30 jours")
        self.assertEqual(self.headline(0), "Tes courses")


if __name__ == "__main__":
    unittest.main()
