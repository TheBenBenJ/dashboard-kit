"""The records of the program around this one, on the screens that already exist: wealth, car, groceries, doctor."""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from api.home import car as home_car  # noqa: E402
from build import groceries  # noqa: E402
from build.groceries.records import with_receipts, with_usual_products  # noqa: E402
from build.health.medical_records import medical_sections  # noqa: E402
from build.health.treatments import treatment_blocks  # noqa: E402
from build.wealth.mortgage import build_amortization_schedule  # noqa: E402
from build.wealth.records import loans_with_records, other_debts, wealth_with_records  # noqa: E402
from core import given_records  # noqa: E402
from core.car_records import car_name, recorded_costs, with_car_records  # noqa: E402
from core.given_records import GivenRecord, part_setting, records_of  # noqa: E402

TODAY = datetime.date(2026, 12, 24)


def record(kind: str, ident: str = "l.1", **values: Any) -> GivenRecord:
    """One record of a kind."""
    return GivenRecord(ident, kind, values)


class Door(unittest.TestCase):
    """`records.json`, read once for every domain."""

    def test_a_part_gives_its_records_and_a_kind_alone_when_asked(self) -> None:
        told = {"car": [{"id": "a", "kind": "due", "values": {}}, {"id": "b", "kind": "cost", "values": {"amount": 3}}]}
        with mock.patch.object(given_records, "given", return_value=told):
            self.assertEqual([item.id for item in records_of("car")], ["a", "b"])
            self.assertEqual(records_of("car", "cost")[0].number("amount"), 3)
            self.assertEqual(records_of("wealth"), [])

    def test_what_was_answered_beside_the_records(self) -> None:
        with mock.patch.object(given_records, "given", return_value={"settings": {"wealth": {"born": 1980}}}):
            self.assertEqual((part_setting("wealth", "born"), part_setting("car", "born")), (1980, None))

    def test_nothing_given_or_a_damaged_file_is_no_record(self) -> None:
        with mock.patch.object(given_records, "given", return_value=None):
            self.assertEqual(records_of("car"), [])
        with (
            mock.patch.object(given_records, "given", return_value={"car": [{"id": "a"}]}),
            self.assertLogs("core.given_records", "WARNING"),
        ):
            self.assertEqual(records_of("car"), [])


class WealthTests(unittest.TestCase):
    """What a paper says takes the place of the figure it speaks of."""

    TYPED = {
        "immobilier": {"libelle": "Appartement", "valeur": 200000, "surface_m2": 50, "prix_m2": 4000, "source": "Site"},
        "epargne": {"valeur": 1000, "libelle": "Livret"},
        "biens_usage": [{"nom": "Voiture", "valeur": 9000, "marque": "Marque"}, {"nom": "Vélo", "valeur": 500}],
    }

    def test_without_a_record_the_settings_are_untouched(self) -> None:
        self.assertIs(wealth_with_records(self.TYPED, []), self.TYPED)
        self.assertIs(loans_with_records(self.TYPED, []).settings, self.TYPED)

    def test_each_part_is_corrected_alone(self) -> None:
        told = wealth_with_records(
            self.TYPED,
            [
                record("account", name="Livret A", value=3000, bank="Banque A"),
                record("account", name="LDD", value=2000.4, bank="Banque A"),
                record("good", name="voiture", value=7000),
                record("good", name="Montre", value=800),
            ],
        )
        assert told is not None
        self.assertEqual(told["epargne"], {"valeur": 5000, "libelle": "Livret A et LDD", "banque": "Banque A"})
        self.assertEqual([item["valeur"] for item in told["biens_usage"]], [7000, 500, 800])
        self.assertEqual(told["biens_usage"][0]["marque"], "Marque")
        self.assertEqual(told["immobilier"], self.TYPED["immobilier"])

    def test_a_home_is_counted_for_the_part_owned_without_its_former_estimate(self) -> None:
        told = wealth_with_records(
            self.TYPED, [record("home", name="Maison", value=300000, share=50, day="2026-10-01")]
        )
        assert told is not None
        home = {"surface_m2": 50, "libelle": "Maison", "valeur": 150000, "date": "2026-10-01"}
        self.assertEqual(told["immobilier"], home)

    def test_what_the_portfolio_follows_is_not_added_to_it(self) -> None:
        holdings = [record("holding", name="PEA", value=100, type="share"), record("holding", name="AV", value=40)]
        told = wealth_with_records({}, holdings)
        assert told is not None
        self.assertEqual((told["placements"]["valeur"], told["placements"]["hors_cours"]), (140, 40))


class LoanTests(unittest.TestCase):
    """The home loan takes what belongs to it, the rest is a debt of its own."""

    TYPED = {
        "debut": "2024-02",
        "jour_echeance": 5,
        "operation": {"total": 100000, "bien": 90000},
        "prets": [{"nom": "Principal", "court": "PAS", "capital": 100000, "duree": 240, "taux": 3.0, "couleur": "x"}],
    }

    def test_a_record_corrects_the_line_of_its_name_or_its_amount(self) -> None:
        told = loans_with_records(self.TYPED, [record("loan", name="Offre de prêt", amount=100000, rate=2.5)])
        assert told.settings is not None
        line = told.settings["prets"][0]
        self.assertEqual((line["nom"], line["taux"], line["duree"], line["couleur"]), ("Principal", 2.5, 240, "x"))
        self.assertEqual((told.settings["operation"], told.others), ({"bien": 90000}, ()))

    def test_only_a_home_loan_that_began_with_it_joins_it(self) -> None:
        zero = record("loan", name="PTZ", amount=20000, months=180, start="2024-02-05")
        later = record("loan", name="Travaux", amount=8000, months=60, start="2026-01-05")
        car = record("loan", name="Voiture", amount=9000, months=48, start="2024-02-05")
        told = loans_with_records(self.TYPED, [zero, later, car])
        assert told.settings is not None
        self.assertEqual([line["nom"] for line in told.settings["prets"]], ["Principal", "PTZ"])
        self.assertEqual(told.others, (later, car))

    def test_a_first_home_loan_needs_no_setting(self) -> None:
        told = loans_with_records(None, [record("loan", name="Maison", amount=9e4, months=240, start="2025-03-31")])
        assert told.settings is not None
        self.assertEqual((told.settings["debut"], told.settings["jour_echeance"]), ("2025-03", 28))

    def test_what_is_left_follows_the_schedule_and_a_followed_loan_is_not_counted_twice(self) -> None:
        loans = [
            record("loan", name="Études", amount=1200, months=12, start="2026-07-10", bank="Banque B"),
            record("loan", name="Voiture", amount=15000, months=48, start="2025-01-10"),
            record("loan", name="Famille", amount=5000, left=3000),
            record("loan", name="Fini", amount=100, months=2, start="2020-01-10"),
        ]
        debts = other_debts(loans, (15000,), TODAY)
        self.assertEqual([(debt.name, debt.left) for debt in debts], [("Famille", 3000), ("Études", 600)])
        self.assertEqual((debts[1].last_day, debts[1].lender), (datetime.date(2027, 6, 10), "Banque B"))

    def test_the_payments_of_a_loan_with_a_last_sum_bring_it_there(self) -> None:
        rows = build_amortization_schedule({"capital": 10000, "taux": 6, "duree": 24, "derniere": 4000})["echeances"]
        self.assertAlmostEqual(rows[-2]["fin"] - (rows[0]["mensualite"] - rows[-1]["interets"]), 4000, delta=1)
        self.assertEqual(rows[-1]["fin"], 0)


class CarTests(unittest.TestCase):
    """The papers complete the logbook, which is never rewritten with them."""

    LOGBOOK = {
        "vehicule": {"immatriculation": "AA-111-AA", "achat": "2024-01-01"},
        "entretiens": [{"uid": "x", "objet": "Pneus", "date": "2026-05-01"}],
        "echeances": [
            {"id": "ct", "titre": "Contrôle technique", "date": "2027-01-01"},
            {"id": "a", "titre": "Vidange"},
        ],
    }

    def test_without_a_record_the_logbook_is_untouched(self) -> None:
        self.assertIs(with_car_records(self.LOGBOOK, []), self.LOGBOOK)

    def test_services_due_dates_and_vehicle_are_added(self) -> None:
        told = with_car_records(
            self.LOGBOOK,
            [
                record("car", name="Marque 1", plate="BB-222-BB", km=30000, km_day="2026-12-01"),
                record("service", "l.2", name="Révision", day="2026-03-01", price=210, garage="Garage"),
                record("due", "l.3", name="contrôle technique", day="2028-01-01"),
                record("due", "l.4", name="Courroie", km=90000),
            ],
        )
        self.assertEqual(told["vehicule"], {"immatriculation": "BB-222-BB", "achat": "2024-01-01", "km": 30000})
        self.assertEqual([item["objet"] for item in told["entretiens"]], ["Révision", "Pneus"])
        self.assertEqual([item["id"] for item in told["echeances"]], ["a", "l.3", "l.4"])
        self.assertEqual((told["echeances"][2]["a_km"], told["echeances"][2]["fiche"]), (90000, True))
        self.assertEqual(len(self.LOGBOOK["entretiens"]), 1)

    def test_a_due_date_is_behind_once_it_was_done(self) -> None:
        due = record("due", name="Révision", day="2026-06-01")
        done = record("service", "l.2", name="Révision des 30 000 km", day="2026-04-10")
        self.assertEqual(with_car_records({}, [due, done])["echeances"], [])
        self.assertEqual(len(with_car_records({}, [due])["echeances"]), 1)

    def test_a_cost_is_brought_back_to_a_month_until_its_end(self) -> None:
        costs = [
            record("cost", name="Assurance", amount=600, every="12", company="Assureur"),
            record("cost", name="Parking", amount=50, until="2026-01-01"),
        ]
        self.assertEqual([(cost.label, cost.monthly) for cost in recorded_costs(costs, TODAY)], [("Assurance", 50)])
        charges = [{"libelle": "Auto", "organisme": "assureur"}]
        self.assertEqual(home_car._with_recorded_costs(charges, recorded_costs(costs, TODAY)), charges)
        self.assertEqual(len(home_car._with_recorded_costs([], recorded_costs(costs, TODAY))), 1)

    def test_the_last_paper_names_the_car(self) -> None:
        cars = [record("car", name="Ancienne", km_day="2020-01-01"), record("car", name="Neuve", km_day="2026-01-01")]
        self.assertEqual(car_name(cars), "Neuve")


class GroceriesTests(unittest.TestCase):
    """A receipt tells what is bought; only those of the Drive move its rhythm."""

    DRIVE = [{"numero": "1", "retrait": "2026-12-10", "commande_le": "2026-12-09", "total": 40, "produits": []}]

    def test_a_receipt_of_the_drive_is_an_order_once(self) -> None:
        receipts = [
            record("order", "l.1", store="Carrefour Centre", day="2026-12-10", total=40),
            record("order", "l.2", store="Carrefour Centre", day="2026-12-17", products="2 x Lait = 2,30\n\nPain"),
            record("order", "l.3", store="Biocoop", day="2026-12-20", products="Riz : 3"),
        ]
        orders = with_receipts(self.DRIVE, receipts)
        self.assertEqual([order["numero"] for order in orders.drive], ["1", "l.2"])
        self.assertEqual(
            orders.drive[1]["produits"], [{"nom": "Lait", "qte": 2, "pu": 1.15}, {"nom": "Pain", "qte": 1}]
        )
        self.assertEqual([order["magasin"] for order in orders.elsewhere], ["Biocoop"])
        self.assertIs(with_receipts(self.DRIVE, []).drive, self.DRIVE)

    def test_a_product_written_keeps_its_rhythm(self) -> None:
        orders = [{"retrait": "2026-12-20", "produits": [{"nom": "Lait demi-écrémé"}]}]
        written = [
            record("product", "l.1", name="Lait", every=30, qty=6, aisle="Frais"),
            record("product", "l.2", name="Riz", every=7),
        ]
        listed = with_usual_products([], written, orders, datetime.date(2026, 12, 27))
        self.assertEqual(
            [(item.name, item.due, item.quantity) for item in listed], [("Riz", True, 1), ("Lait", False, 6)]
        )
        self.assertEqual((listed[1].count, listed[0].count, listed[0].last_bought), (1, 0, ""))

    def test_the_screen_opens_with_a_list_alone(self) -> None:
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(groceries, "store_path", side_effect=lambda name: Path(folder) / name),
            mock.patch.dict(groceries.DAY_DATA, {"date": f"{TODAY}"}),
            mock.patch.object(groceries, "records_of", return_value=[record("product", name="Riz", every=7)]),
        ):
            theme = groceries.build_groceries_theme()
        assert theme is not None
        listed = next(block for block in theme["blocs"] if block["type"] == "liste")
        self.assertIn("Riz", json.dumps(listed, ensure_ascii=False))


class MedicalTests(unittest.TestCase):
    """The file for the doctor says what the papers say, nothing more."""

    RECORDS = [
        record("condition", name="Pollen", type="allergy", since="2010"),
        record("result", name="Ferritine", value="30 µg/L", day="2026-01-10", range="20 à 200"),
        record("result", name="ferritine", value="45 µg/L", day="2026-06-10"),
        record("carer", name="Dr A", role="Généraliste", phone="0100000000"),
    ]

    def test_one_section_per_kind_with_the_last_result_and_the_one_before(self) -> None:
        sections = medical_sections(self.RECORDS)
        self.assertEqual([item.title for item in sections], ["Antécédents et allergies", "Résultats", "Soignants"])
        self.assertEqual(sections[0].points, ["Pollen : Allergie, 2010"])
        self.assertEqual(len(sections[1].points), 1)
        self.assertRegex(sections[1].points[0], r"^ferritine : 45 µg/L, .+, avant 30 µg/L$")

    def test_who_takes_no_medicine_has_a_file_too(self) -> None:
        with mock.patch("build.health.treatments.records_of", return_value=self.RECORDS):
            treatments, file = treatment_blocks(None)
        self.assertIsNone(treatments)
        assert file is not None
        self.assertEqual((file["type"], len(file["sections"])), ("pacing_dossier", 3))
        self.assertEqual(treatment_blocks(None), (None, None))


if __name__ == "__main__":
    unittest.main()
