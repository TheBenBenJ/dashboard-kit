"""The list of medicines written in the page: what each gesture leaves, and what is left on a day."""

import json
import unittest
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

from kit.contract import ProviderError
from kit.shapes import Medicine
from kit.treatment import last_dose, left_on
from tests.support import NOW, KitTest, context, provider

TODAY = NOW.date()
VITAMIN = {"name": "Vitamine C", "amount": "1", "period": 1, "left": "10", "box": "20"}


class Counting(unittest.TestCase):
    """The rules, without a list."""

    def medicine(self, **facts: Any) -> Medicine:
        """One a day, ten left on the 24th of December."""
        known: dict[str, Any] = {"id": "a", "name": "A", "amount": 1, "left": 10, "left_day": "2026-12-24"}
        return Medicine(**{**known, **facts})

    def test_what_is_left_and_the_last_dose(self) -> None:
        for facts, left, last in (
            ({}, 7, 10),
            ({"amount": 0.5}, 8.5, 20),
            ({"amount": 3}, 1, 3),  # a tablet stays alone in the box
            ({"amount": 7}, 0, 1),
            ({"amount": 1 / 3, "left": 1}, 0, 3),
            ({"amount": 1, "period": 7, "left": 2}, 2, 14),
        ):
            with self.subTest(facts=facts):
                medicine = self.medicine(**facts)
                self.assertAlmostEqual(left_on(medicine, TODAY + timedelta(3)) or 0, left)
                self.assertEqual(last_dose(medicine), TODAY + timedelta(last))

    def test_without_a_rhythm_or_a_count_nothing_is_guessed(self) -> None:
        as_needed, uncounted = self.medicine(amount=None), self.medicine(left=None, left_day="")
        self.assertEqual((left_on(as_needed, date(2027, 6, 1)), last_dose(as_needed)), (10, None))
        self.assertEqual((left_on(uncounted, TODAY), last_dose(uncounted)), (None, None))


class Writing(KitTest):
    """`treatment-list`: what a gesture in the page leaves in the list."""

    module = provider("treatment-list")

    def setUp(self) -> None:
        super().setUp()
        self.kept: dict[str, Any] = {}
        self.now = NOW

    def edit(self, action: str, **change: Any) -> bool:
        """What the server does with a gesture, through a file. False when it concerns another list."""
        kept = self.module.edit(replace(context(), now=self.now), self.kept, {"action": action, **change})
        self.kept = self.kept if kept is None else json.loads(json.dumps(kept))
        return kept is not None

    def add(self, **facts: Any) -> str:
        """Write a medicine; returns its id."""
        self.edit("save", medicine={**VITAMIN, **facts})
        return str(self.kept["medicines"][-1]["id"])

    def medicine(self) -> Medicine:
        return Medicine(**self.kept["medicines"][0])

    def test_a_medicine_is_written_as_it_is_typed(self) -> None:
        self.add(name="  Vitamine   C ", amount="0,5", unit="gélule", prescriber="Dr Martin", until="2027-03-01")
        found = self.medicine()
        self.assertEqual((found.name, found.amount, found.unit, found.box), ("Vitamine C", 0.5, "gélule", 20))
        self.assertEqual((found.prescriber, found.until, found.stops), ("Dr Martin", "2027-03-01", ""))
        self.assertEqual((found.left, found.left_day), (10, "2026-12-24"))

    def test_as_needed_has_no_quantity(self) -> None:
        self.add(period=None, left="")
        self.assertEqual((self.medicine().amount, self.medicine().left, self.medicine().left_day), (None, None, ""))

    def test_what_makes_no_sense_is_refused_and_named(self) -> None:
        for facts, text in (
            ({"name": " "}, "nom"),
            ({"left": "dix"}, "il t'en reste"),
            ({"left": "-1"}, "entre 0 et 2000"),
            ({"left": "nan"}, "il t'en reste"),
            ({"amount": "0"}, "entre 0,25 et 50"),
            ({"until": "demain"}, "ordonnance"),
        ):
            with self.subTest(facts=facts), self.assertRaisesRegex(ProviderError, text):
                self.add(**facts)
        with self.assertRaises(ProviderError):
            self.edit("burn")
        self.assertEqual(self.kept, {})

    def test_the_estimate_sent_back_is_not_a_count(self) -> None:
        """Changing the name three days later keeps the day it was counted; another number is a new count."""
        ident = self.add()
        self.now = NOW + timedelta(days=3)
        self.edit("save", id=ident, medicine={**VITAMIN, "name": "C", "left": 7.0})
        self.assertEqual((self.medicine().name, self.medicine().left_day), ("C", "2026-12-24"))
        self.edit("save", id=ident, medicine={**VITAMIN, "left": "9"})
        self.assertEqual((self.medicine().left, self.medicine().left_day), (9, "2026-12-27"))

    def test_another_rhythm_starts_from_what_is_left_today(self) -> None:
        ident = self.add()
        self.now = NOW + timedelta(days=4)
        self.edit("save", id=ident, medicine={**VITAMIN, "amount": "2", "left": 6.0})
        self.assertEqual(last_dose(self.medicine()), TODAY + timedelta(4 + 3))

    def test_counting_and_adding_a_box(self) -> None:
        ident = self.add()
        self.now = NOW + timedelta(days=4)
        self.edit("box", id=ident)
        self.assertEqual((self.medicine().left, self.medicine().left_day), (26, "2026-12-28"))
        self.edit("count", id=ident, left="3")
        self.assertEqual(self.medicine().left, 3)
        with self.assertRaises(ProviderError):
            self.edit("count", id=ident, left="")
        self.edit("save", id=ident, medicine={**VITAMIN, "box": ""})
        with self.assertRaisesRegex(ProviderError, "boîte"):
            self.edit("box", id=ident)

    def test_a_medicine_is_taken_off_and_one_of_another_list_is_left_to_it(self) -> None:
        first, second = self.add(), self.add(name="Autre")
        self.assertFalse(self.edit("remove", id="elsewhere"))
        self.assertFalse(self.edit("count", left="3"))
        self.assertTrue(self.edit("remove", id=first))
        self.assertEqual([item["id"] for item in self.kept["medicines"]], [second])

    def test_what_is_collected_says_for_whom(self) -> None:
        self.add()
        told = replace(context(who="Louise", pharmacy="Du Marché", refill_days=400), received=self.kept)
        found = self.module.collect(told)
        self.assertEqual((found.medicines[0].who, found.pharmacy), ("Louise", "Du Marché"))
        self.assertEqual((found.refill_days, found.renewal_days), (90, 21))
        self.assertRegex(self.module.test(told), r"^1\smédicament")
        self.assertIn("prête", self.module.test(context()))

    def test_a_prescription_updates_a_medicine_without_losing_its_count(self) -> None:
        ident = self.add(usage="Le matin")
        self.now = NOW + timedelta(days=4)
        self.edit("save", id=ident, values={"until": "2027-06-24", "prescriber": "Dr Martin"}, paper="p1.pdf")
        found = self.medicine()
        self.assertEqual((found.usage, found.until, found.paper), ("Le matin", "2027-06-24", "p1.pdf"))
        self.assertEqual((found.left, found.left_day), (10, "2026-12-24"))
        self.edit("save", id=ident, values={"amount": 2, "period": "7"})
        self.assertEqual((self.medicine().amount, self.medicine().period, self.medicine().paper), (2, 7, "p1.pdf"))

    def test_the_list_as_records(self) -> None:
        self.edit("save", values={"name": "Paracétamol 1 g", "period": "0", "unit": "comprimé"}, paper="p1.pdf")
        [record] = self.module.records(self.kept)
        self.assertEqual((record["kind"], record["paper"]), ("medicine", "p1.pdf"))
        self.assertEqual(record["values"], {"name": "Paracétamol 1 g", "unit": "comprimé", "period": "0"})

    def test_how_long_a_prescription_goes_is_worked_out_here(self) -> None:
        for lasts, renewals, until, stops in (
            ("3 mois", 1, "2027-04-30", None),
            ("1 mois", 0, "2026-11-30", None),
            ("6 jours", 0, "2026-11-06", "2026-11-06"),
            ("2 semaines", 1, "2026-11-28", None),
            ("1 an", 0, "2027-10-31", None),
            ("longtemps", 0, None, None),
        ):
            with self.subTest(lasts=lasts):
                found = self.module.settle({"written": "2026-10-31", "lasts": lasts, "renewals": renewals})
                self.assertEqual((found.get("until"), found.get("stops")), (until, stops))
        self.assertEqual(self.module.settle({"name": "A", "lasts": "3 mois"}), {"name": "A", "lasts": "3 mois"})


if __name__ == "__main__":
    unittest.main()
