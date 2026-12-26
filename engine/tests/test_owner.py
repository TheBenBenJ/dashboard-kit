#!/usr/bin/env python3
"""The owner's settings (core/owner.py, build/wealth/car_contract.py): typed, with neutral defaults, never in the code.

python3 -I tests/test_owner.py
"""

from __future__ import annotations

import datetime
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from api.section_chat import engine  # noqa: E402
from build.wealth import car_contract  # noqa: E402
from core.owner import Owner, OwnerBanks, OwnerClub, OwnerHistory, owner_from, read_owner  # noqa: E402

RAW = {
    "first_name": "Camille",
    "job": "libraire",
    "city": "Angers",
    "region": "Anjou",
    "city_area": ["angers", "maine-et-loire"],
    "banks": {"statements": ["Banque A", "Banque A Plus"], "dropped_suffix": " de l'Ouest", "investments": "Courtier"},
    "club": {
        "name": "SCO",
        "town": "Angers",
        "words": ["angers", "sco"],
        "stadium": "Allianz Parc",
        "site": "https://www.sco.example",
    },
    "unknown": "ignored",
}


class OwnerTests(unittest.TestCase):
    def test_the_sections_are_typed_and_the_rest_is_neutral(self) -> None:
        camille = owner_from(RAW)
        self.assertEqual(camille.introduction, "Camille, libraire à Angers")
        self.assertEqual(camille.surroundings, "Angers et sa région")
        self.assertTrue(camille.lives_near("49000 ANGERS"))
        self.assertFalse(camille.lives_near("Nantes"))
        self.assertTrue(owner_from({"city": "Lille"}).lives_near("Lille Centre"))
        self.assertFalse(owner_from({}).lives_near("Lille"))
        self.assertEqual((camille.car.model, camille.mac.app_prefix), ("Voiture", "local.dashboard"))

    def test_banks_drop_their_suffix_and_are_recognised_longest_first(self) -> None:
        banks = owner_from(RAW).banks
        self.assertEqual(banks.short_name("Banque de l'Ouest"), "Banque")
        self.assertEqual(banks.short_name(None), "")
        self.assertEqual(banks.held_at, " Courtier")
        self.assertEqual(re.sub(rf"^({banks.pattern})\s*", "", "Banque A Plus Livret"), "Livret")
        self.assertIsNone(re.search(Owner().banks.pattern, "Banque A"))

    def test_the_service_that_reports_the_movements_is_named_when_there_is_one(self) -> None:
        mailed, direct = OwnerBanks(service="Bankin'"), OwnerBanks()
        self.assertEqual((mailed.reporter, mailed.read_in), ("Bankin'", "les mails de Bankin'"))
        self.assertEqual((direct.reporter, direct.reporter_first), ("ta banque", "Ta banque"))

    def test_the_club_is_told_in_french(self) -> None:
        club = owner_from(RAW).club
        self.assertEqual(club.of_town, "d'Angers")
        self.assertEqual(club.at_home, "à domicile, à l'Allianz Parc")
        self.assertEqual(OwnerClub(town="Rennes", stadium="Roazhon Park").at_home, "à domicile, au Roazhon Park")
        self.assertEqual(club.site_name, "sco.example")
        self.assertTrue(club.is_named_in("Le SCO reçoit"))
        self.assertFalse(OwnerClub().is_named_in("Le SCO reçoit"))

    def test_a_history_starts_on_the_day_told_or_a_year_ago(self) -> None:
        today = datetime.date(2026, 12, 24)
        self.assertEqual(OwnerHistory.first_day("2026-07-01", today), "2026-07-01")
        self.assertEqual(OwnerHistory.first_day("", today), "2025-12-24")

    def test_a_first_name_nobody_gave_is_not_told(self) -> None:
        self.assertEqual((Owner().told_first_name, owner_from(RAW).told_first_name), ("", "Camille"))

    def test_the_page_receives_the_brand_of_the_car(self) -> None:
        self.assertEqual(owner_from({"car": {"brand": "peugeot"}}).to_page()["voiture"]["marque"], "peugeot")
        self.assertEqual(Owner().to_page()["voiture"]["marque"], "")

    def test_a_missing_or_broken_file_gives_a_neutral_owner(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "owner.json"
            with self.assertLogs("core.owner", "WARNING"):
                self.assertEqual(read_owner(path), Owner())
            path.write_text("{", encoding="utf-8")
            with self.assertLogs("core.owner", "WARNING"):
                self.assertEqual(read_owner(path).first_name, "toi")

    def test_the_page_gets_what_its_type_says(self) -> None:
        types = (ROOT / "src/js/core/00-types.js").read_text(encoding="utf-8")
        described = types[types.index("@typedef {Object} PageOwner") : types.index("One day of `brief-data.json`")]
        told = set(re.findall(r"@property \{(?:[^{}]|\{[^{}]*\})*\} (\w+)", described))
        self.assertEqual(told, set(owner_from(RAW).to_page()))


class ChatRulesTests(unittest.TestCase):
    def rules(self, who: Owner) -> str:
        with mock.patch.object(engine, "owner", lambda: who):
            return engine.chat_rules()

    def test_the_rules_name_the_owner_and_their_health_note(self) -> None:
        noted = self.rules(Owner(first_name="Camille", health_note="se remet d'une opération."))
        self.assertIn("Tu discutes avec Camille", noted)
        self.assertIn("\nCamille se remet d'une opération.\n", noted)
        self.assertNotRegex(noted, r"\{(first_name|health)")

    def test_the_rules_about_effort_stay_without_a_note(self) -> None:
        plain = self.rules(Owner(first_name="Camille"))
        self.assertIn("Ne le pousse jamais vers l'intensité", plain)
        self.assertNotIn("{health_line}", plain)


class CarContractTests(unittest.TestCase):
    def test_the_texts_are_typed(self) -> None:
        contract = car_contract.contract_from(
            {
                "lender": "Banque A",
                "covers": [{"name": "Vol", "monthly": "vol", "detail": "Rembourse."}],
                "documents": {"folder": "Papiers/", "files": [{"name": "Contrat", "file": "contrat.pdf"}]},
            }
        )
        self.assertEqual(
            (contract.lender, contract.covers[0].monthly, contract.files[0].file), ("Banque A", "vol", "contrat.pdf")
        )
        self.assertEqual((contract.notices, contract.settling), ([], ""))

    def test_an_unreadable_file_shows_no_text(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "car-contract.json"
            with mock.patch.object(car_contract, "config_path", lambda _name: path):
                self.assertEqual(car_contract.read_car_contract(), car_contract.CarContract())
                path.write_text(json.dumps({"covers": [{"wrong": 1}]}), encoding="utf-8")
                with self.assertLogs("build.wealth.car_contract", "WARNING"):
                    self.assertEqual(car_contract.read_car_contract(), car_contract.CarContract())


if __name__ == "__main__":
    unittest.main()
