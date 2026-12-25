"""« Patrimoine »: what is owned, net of the loans, and the schedule of each loan."""

import unittest
from typing import Any

from kit.page.french import SPACE
from kit.page.wealth import wealth_blocks, wealth_figures
from tests.support import NOW

NARROW = "\u202f"


def record(kind: str, name: str, **values: Any) -> dict[str, Any]:
    """A record as the collection leaves it."""
    return {"id": f"list.{name}", "kind": kind, "values": {"name": name, **values}, "said": {}}


def data(*records: dict[str, Any], **settings: Any) -> dict[str, Any]:
    """What the collection leaves."""
    return {"records": list(records), "about": "", "settings": settings}


FLAT = record("home", "Appartement", value=200_000, share=50)
LOAN = record("loan", "Prêt", **{"for": "appartement"}, amount=12_000, rate=0, months=120, start="2026-01-05")
SAVINGS = record("account", "Livret A", value=5_000, bank="Banque", day="2025-12-01")


def blocks(*records: dict[str, Any], **settings: Any) -> list[dict[str, Any]]:
    """The cards of the screen, without the summary the home page reads."""
    return wealth_blocks(data(*records, **settings), NOW)[1:]


class Balance(unittest.TestCase):
    """The first card."""

    def test_a_loan_is_taken_from_what_it_paid_for(self) -> None:
        card = blocks(FLAT, LOAN, SAVINGS)[0]
        self.assertEqual(card["net"], f"94{NARROW}200{SPACE}€")  # half of the flat, 12 payments made of 120
        self.assertEqual([item["nom"] for item in card["biens"]], ["Appartement", "Livret A"])
        self.assertEqual(card["biens"][0]["montant"], 89_200)
        self.assertEqual(card["biens"][1]["note"], "Banque, au 1er déc. 2025")
        self.assertEqual((card["dettes"], card["ages"]), ([], None))

    def test_a_loan_of_nothing_owned_is_a_line_of_its_own(self) -> None:
        card = blocks(SAVINGS, record("loan", "Études", amount=9_000, left=4_000))[0]
        self.assertEqual([item["nom"] for item in card["dettes"]], ["Études"])
        self.assertEqual(card["net"], f"1{NARROW}000{SPACE}€")

    def test_the_households_of_the_same_age(self) -> None:
        self.assertEqual(blocks(SAVINGS, born="1990")[0]["ages"]["mediane"], 65_700)
        for born in ("", "19", "2026", "x"):
            with self.subTest(born=born):
                self.assertIsNone(blocks(SAVINGS, born=born)[0]["ages"])

    def test_nothing_until_a_first_record(self) -> None:
        self.assertEqual(wealth_blocks(data(), NOW), [])
        self.assertEqual(wealth_figures(data(LOAN), NOW), [])

    def test_the_tile_of_the_home_page(self) -> None:
        values = [wealth_figures(data(record("account", "A", value=value)), NOW)[0].value for value in (999, 117_338)]
        self.assertEqual(values, [f"999{SPACE}€", f"117{SPACE}k€"])


class Loans(unittest.TestCase):
    """One card for each loan."""

    def test_a_schedule_that_can_be_worked_out(self) -> None:
        card = blocks(FLAT, LOAN)[1]
        self.assertEqual([item["valeur"] for item in card["chiffres"][1:3]], [f"100,00{SPACE}€", "12 / 120"])
        self.assertEqual((len(card["soldes"]), sum(card["capital"]), sum(card["interets"])), (120, 12_000, 0))
        self.assertEqual((card["echeancier"]["debut"], card["echeancier"]["payees"]), ("2026-01", 12))
        self.assertEqual(card["faits"], ["pour appartement"])

    def test_a_loan_known_by_what_is_left(self) -> None:
        for facts in ({"left": 4_000}, {"left": 4_000, "months": 48}, {"left": 4_000, "months": 6, "deferred": 6}):
            with self.subTest(facts=facts):
                card = blocks(record("loan", "Études", amount=9_000, bank="Banque", **facts))[1]
                self.assertEqual((card["reste"], card["faits"]), (f"4{NARROW}000{SPACE}€", ["Banque"]))
                self.assertNotIn("soldes", card)

    def test_the_documents_come_last(self) -> None:
        self.assertEqual(blocks(LOAN)[-1], {"type": "ecran", "nom": "documents", "besoin": "wealth"})


if __name__ == "__main__":
    unittest.main()
