#!/usr/bin/env python3
"""Characterization test of the budget categories (core/budget_categories.py).

The server's own routine-config.json is never overwritten by a deployment, so these functions normalise what it
holds, on read. Their output feeds the budget screens and the envelopes: the expected values below were produced by
the module before its readability refactoring and must not change (only the Python names may).

python3 -I tests/test_budget_categories.py
"""

from __future__ import annotations

import copy
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from core import budget_categories as categories  # noqa: E402

FIXED_CHARGES = [
    {"libelle": "Prêt auto", "groupe": "Voiture"},
    {"libelle": "Forfait", "groupe": "Abonnements"},
    {"libelle": "Carte bancaire", "groupe": "Abonnements"},
    {"libelle": "Copropriété", "groupe": "Logement"},
    {"libelle": "Mutuelle", "groupe": "Santé"},
    {"libelle": "Matos", "groupe": "Équipement"},
    {"libelle": "Taf", "groupe": "Pro"},
    {"libelle": "Loyer", "groupe": "Logement"},
    {"libelle": "Autre", "groupe": None},
    {"libelle": "Copropriété", "groupe": "Logement", "bankin": ["Résidence des Tilleuls"]},
]
TRACKING_WITH_REMOVED = {
    "enveloppes": [
        {"nom": "Courses", "limite": 300},
        {"nom": "Paris sportifs", "limite": 10},
        {"nom": "Divers"},
        {"nom": "Shopping"},
    ]
}
TRACKING_WITH_HEALTH = {
    "enveloppes": [
        {"nom": "Courses"},
        {"nom": "Santé", "limite": 80, "categories": ["Hôpital"]},
        {"nom": "Soins"},
        {"nom": "Esthétique", "limite": 5},
    ]
}
GOLDEN = json.loads(
    r"""
{
 "normaliser": [
  {
   "libelle": "Prêt auto",
   "groupe": "Transports et voyages",
   "voiture": true
  },
  {
   "libelle": "Forfait",
   "groupe": "Abonnements et services"
  },
  {
   "libelle": "Carte bancaire",
   "groupe": "Banque"
  },
  {
   "libelle": "Copropriété",
   "groupe": "Logement",
   "bankin": [
    "Résidence des Tilleuls"
   ]
  },
  {
   "libelle": "Mutuelle",
   "groupe": "Santé et bien-être"
  },
  {
   "libelle": "Matos",
   "groupe": "Shopping"
  },
  {
   "libelle": "Taf",
   "groupe": "Abonnements et services"
  },
  {
   "libelle": "Loyer",
   "groupe": "Logement"
  },
  {
   "libelle": "Autre",
   "groupe": null
  },
  {
   "libelle": "Copropriété",
   "groupe": "Logement",
   "bankin": [
    "Résidence des Tilleuls"
   ]
  }
 ],
 "idempotent": true,
 "fixes_seuls": [
  "Banque",
  "Logement",
  "Santé et bien-être",
  null
 ],
 "retirer": {
  "enveloppes": [
   {
    "nom": "Courses",
    "limite": 300
   },
   {
    "nom": "Shopping"
   }
  ]
 },
 "ajouter": {
  "enveloppes": [
   {
    "nom": "Courses"
   },
   {
    "nom": "Santé et bien-être",
    "limite": 80,
    "categories": [
     "Hôpital",
     "Santé",
     "Pharmacie",
     "Médecin",
     "Dentiste",
     "Opticien",
     "Esthétique",
     "Beauté",
     "Coiffeur",
     "Coiffure",
     "Barbier",
     "Parfumerie",
     "Cosmétique",
     "Onglerie",
     "Institut",
     "Soins",
     "Bien-être",
     "Massage",
     "Kiné",
     "Kinésithérapeute",
     "Ostéopathe",
     "Psychologue",
     "Spa"
    ],
    "sans_limite": true
   }
  ]
 },
 "ajouter_sans_sante": {
  "enveloppes": [
   {
    "nom": "Courses"
   },
   {
    "nom": "Santé et bien-être",
    "sans_limite": true,
    "categories": [
     "Santé",
     "Pharmacie",
     "Médecin",
     "Dentiste",
     "Opticien",
     "Esthétique",
     "Beauté",
     "Coiffeur",
     "Coiffure",
     "Barbier",
     "Parfumerie",
     "Cosmétique",
     "Onglerie",
     "Institut",
     "Soins",
     "Bien-être",
     "Massage",
     "Kiné",
     "Kinésithérapeute",
     "Ostéopathe",
     "Psychologue",
     "Spa"
    ]
   }
  ]
 },
 "none": [
  null,
  null,
  null,
  {}
 ]
}
"""
)


class BudgetCategoriesTests(unittest.TestCase):
    """Normalisation of the budget categories of the config: fixed charges, envelopes, groups and old names."""

    def test_fixed_charges_are_normalised(self) -> None:
        normalised = categories.normalize_fixed_charges(copy.deepcopy(FIXED_CHARGES))
        self.assertEqual(normalised, GOLDEN["normaliser"])
        self.assertEqual(categories.normalize_fixed_charges(copy.deepcopy(normalised)), normalised, "idempotent")
        self.assertTrue(GOLDEN["idempotent"])

    def test_groups_that_are_not_an_envelope(self) -> None:
        normalised = categories.normalize_fixed_charges(copy.deepcopy(FIXED_CHARGES))
        groups = categories.fixed_only_groups(
            normalised, ["Shopping", "Transports et voyages", "Abonnements et services"]
        )
        self.assertEqual(groups, GOLDEN["fixes_seuls"])

    def test_removed_envelopes_are_dropped(self) -> None:
        self.assertEqual(categories.drop_removed_envelopes(copy.deepcopy(TRACKING_WITH_REMOVED)), GOLDEN["retirer"])

    def test_the_health_envelope_becomes_the_shared_category(self) -> None:
        self.assertEqual(categories.add_shared_health_envelope(copy.deepcopy(TRACKING_WITH_HEALTH)), GOLDEN["ajouter"])
        self.assertEqual(
            categories.add_shared_health_envelope({"enveloppes": [{"nom": "Courses"}]}), GOLDEN["ajouter_sans_sante"]
        )

    def test_nothing_to_normalise_is_left_alone(self) -> None:
        results = [
            categories.normalize_fixed_charges(None),
            categories.drop_removed_envelopes(None),
            categories.add_shared_health_envelope(None),
            categories.add_shared_health_envelope({}),
        ]
        self.assertEqual(results, GOLDEN["none"])

    def test_old_names_map_to_the_shared_category(self) -> None:
        for old in ("Santé", "Esthétique", "Soins"):
            self.assertEqual(categories.OLD_HEALTH_NAMES[old], "Santé et bien-être")


if __name__ == "__main__":
    unittest.main()
