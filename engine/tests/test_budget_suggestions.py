#!/usr/bin/env python3
"""The budget a new installation starts with (build/budget/suggestions.py): amounts and charges from its history.

python3 -I tests/test_budget_suggestions.py
"""

from __future__ import annotations

import copy
import datetime
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

import build.budget.bank as bank  # noqa: E402
from build.budget.suggestions import has_suggestions, suggest  # noqa: E402

TODAY = datetime.date(2026, 12, 24)
BUDGET = {
    "postes": [],
    "suivi": {
        "depuis": "",
        "exclure": [{"motif": "épargne", "categories": ["Epargne"]}],
        "enveloppes": [
            {"nom": "Alimentation", "mois": 0, "propose": True, "categories": ["Alimentation"]},
            {"nom": "Shopping", "mois": 0, "propose": True, "categories": ["Achats"]},
            {"nom": "Abonnements et services", "mois": 0, "propose": True, "categories": ["Abonnements"]},
            {"nom": "Santé et bien-être", "sans_limite": True, "categories": ["Santé"]},
        ],
    },
}


def paid(day: str, label: str, amount: float, category: str = "") -> dict:
    return {"id": day + label, "date": day, "libelle": label, "montant": -amount, "categorie": category}


HISTORY = [
    *(paid(f"2026-{month}-05", "PRLV SEPA LOYER RESIDENCE", 820.0, "Logement") for month in ("10", "11", "12")),
    *(paid(f"2026-{month}-09", "PRLV SEPA BOX INTERNET", 29.99, "Abonnements") for month in ("10", "11", "12")),
    # the same loaf a month apart, among other visits: ordinary spending
    *(paid(day, "CB BOULANGERIE", 7.0, "Alimentation") for day in ("2026-11-10", "2026-11-20", "2026-12-10")),
    paid("2026-11-02", "CB SUPERMARCHE", 540.0, "Alimentation"),
    paid("2026-12-02", "VIR LIVRET", 100.0, "Epargne"),
    # stopped in the autumn
    *(paid(day, "PRLV SEPA SALLE DE SPORT", 35.0) for day in ("2026-10-01", "2026-10-31")),
]


class Suggestions(unittest.TestCase):
    """What the history says of a budget nobody set."""

    def setUp(self) -> None:
        patch = mock.patch.object(bank, "_CATEGORY_OVERRIDES", [{"ops": {}, "marchands": {}}])
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_charges_are_the_debits_that_come_back_every_month(self) -> None:
        found = suggest(HISTORY, copy.deepcopy(BUDGET), TODAY)
        self.assertEqual(
            [(charge["groupe"], charge["montant"], charge["jour"]) for charge in found.charges],
            [("Logement", 820.0, 5), ("Abonnements et services", 29.99, 9)],
        )

    def test_an_envelope_gets_the_usual_spending_of_a_month_without_the_charges(self) -> None:
        found = suggest(HISTORY, copy.deepcopy(BUDGET), TODAY)
        # 561 € of food in 85 days, rounded up; the box is a charge, so nothing is left in the subscriptions
        self.assertEqual(found.amounts, {"Alimentation": 210, "Shopping": 0, "Abonnements et services": 0})
        self.assertEqual(found.since, "2026-10-01")

    def test_the_first_weeks_are_not_multiplied_into_a_month(self) -> None:
        found = suggest([paid("2026-12-23", "CB SUPERMARCHE", 62.4, "Alimentation")], copy.deepcopy(BUDGET), TODAY)
        self.assertEqual(found.amounts["Alimentation"], 70)

    def test_what_the_person_chose_stays(self) -> None:
        budget = copy.deepcopy(BUDGET)
        budget["suivi"]["enveloppes"][0] = {"nom": "Alimentation", "mois": 300, "categories": ["Alimentation"]}
        suggest(HISTORY, budget, TODAY).apply(budget)
        self.assertEqual(budget["suivi"]["enveloppes"][0]["mois"], 300)
        budget["postes"] = [{"groupe": "Logement", "libelle": "Loyer", "montant": 700, "jour": 1}]
        self.assertIsNone(suggest(HISTORY, budget, TODAY).charges)

    def test_a_charge_left_out_of_the_total_stays_out(self) -> None:
        budget = copy.deepcopy(BUDGET)
        self.assertTrue(suggest(HISTORY, budget, TODAY).apply(budget))
        budget["postes"][0]["hors_total"] = True
        self.assertFalse(suggest(HISTORY, budget, TODAY).apply(budget), "nothing new: the settings are not rewritten")
        self.assertTrue(budget["postes"][0]["hors_total"])

    def test_settings_without_the_mark_are_left_alone(self) -> None:
        self.assertTrue(has_suggestions(BUDGET))
        self.assertFalse(has_suggestions({"suivi": {"enveloppes": [{"nom": "Alimentation", "mois": 300}]}}))
        self.assertFalse(has_suggestions({}))
        self.assertIsNone(suggest([], copy.deepcopy(BUDGET), TODAY), "the bank gave nothing yet")


if __name__ == "__main__":
    unittest.main()
