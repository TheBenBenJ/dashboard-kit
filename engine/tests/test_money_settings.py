"""What somebody types to have the money screens: placements, loan, what is owned (`api/settings_rows.py`,
`build/wealth/settings.py`). Offline."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
import api.write as write  # noqa: E402
import build.wealth as wealth  # noqa: E402
from api.settings_schemas import INVESTMENT_FIELDS, LOAN_SCHEMA, WEALTH_FIELDS  # noqa: E402
from api.state import context_schemas  # noqa: E402
from build.wealth.benchmark import BY_AGE, age_benchmark  # noqa: E402
from build.wealth.settings import duration_label, loan_settings, wealth_settings  # noqa: E402
from core.owner import Owner  # noqa: E402

DAY = "2026-12-25"
LOAN = {"debut": "2024-01", "jour_echeance": 5, "prets": [{"nom": "Maison", "capital": 180000, "duree": 240}]}
SAVINGS = {"jours": {DAY: [{"banque": "Ma banque", "genre": "epargne", "solde": 5000.4}, {"genre": "courant"}]}}


class RowsTests(unittest.TestCase):
    """Lists edited from the page: `POST /context` with a `lignes` field."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "routine-config.json"
        patch = mock.patch.object(write, "config_path", lambda name: self.path)
        patch.start()
        self.addCleanup(patch.stop)

    def store(self, lines: list[dict[str, Any]]) -> None:
        self.path.write_text(json.dumps({"emprunt": {"prets": lines}}), encoding="utf-8")

    def stored(self) -> Any:
        return json.loads(self.path.read_text(encoding="utf-8"))["emprunt"]["prets"]

    def test_what_the_page_does_not_show_survives(self) -> None:
        self.store([{"nom": "A", "capital": 1, "duree": 12, "differe": 6}, {"nom": "B", "capital": 2, "duree": 24}])
        lines = write.read_context()["emprunt"]["valeurs"]["emprunt.prets"]
        self.assertEqual(lines[0], {"_ligne": 0, "nom": "A", "capital": 1, "duree": 12, "taux": None})
        renamed = {**lines[0], "nom": "Maison", "capital": "180 000", "taux": "1,5"}
        write.write_context("emprunt", {"emprunt.prets": [renamed, {"_ligne": None, "nom": "", "taux": " "}]})
        self.assertEqual(self.stored(), [{"nom": "Maison", "capital": 180000, "duree": 12, "differe": 6, "taux": 1.5}])

    def test_every_field_can_be_checked(self) -> None:
        fields = [*INVESTMENT_FIELDS, *LOAN_SCHEMA["champs"], *WEALTH_FIELDS]
        lists = [field for field in fields if field["type"] == "lignes"]
        self.assertEqual(len(lists), 3)
        for field in lists:
            self.assertTrue(field["ajout"].startswith("Ajouter"))
            self.assertTrue(any(column.get("requis") for column in field["colonnes"]), "an empty line would be kept")
            fields += field["colonnes"]
        self.assertLessEqual({field["type"] for field in fields}, set(write._CONTEXT_VALIDATORS))

    def test_a_missing_figure_is_named(self) -> None:
        self.store([])
        with self.assertRaisesRegex(ValueError, "Tes prêts, ligne 1 : « Emprunté"):
            write.write_context("emprunt", {"emprunt.prets": [{"nom": "Maison", "duree": 240}]})
        with self.assertRaisesRegex(ValueError, "écris-le comme 2026-03"):
            write.write_context("emprunt", {"emprunt.debut": "mars 2024"})
        for wrong in ("texte", [1]):
            self.assertRaises(ValueError, write.write_context, "emprunt", {"emprunt.prets": wrong})
        self.assertEqual(self.stored(), [])


class ScreensTests(unittest.TestCase):
    """The screens with only what was typed."""

    def build(self, config: dict[str, Any], stores: dict[str, Any] | None = None) -> tuple[Any, Any]:
        with tempfile.TemporaryDirectory() as folder:
            for name, content in (stores or {}).items():
                (Path(folder) / name).write_text(json.dumps(content), encoding="utf-8")
            settings = {"themes": {"titres": {}}, "finances": {}, **config}
            with (
                mock.patch.object(wealth, "CONFIG", settings),
                mock.patch.object(wealth, "DAY_DATA", {"date": DAY}),
                mock.patch.object(wealth, "WEB_DATA", {}),
                mock.patch.object(wealth, "owner", lambda: Owner()),
                mock.patch.object(wealth, "store_path", Path(folder).joinpath),
            ):
                return wealth.build_loan_theme(), wealth.build_wealth_theme()

    def test_one_loan_is_enough(self) -> None:
        loan, owned = self.build({"emprunt": LOAN})
        self.assertIsNone(owned)
        self.assertEqual(loan["resume"][:24], "36 échéances sur 240, 15")
        text = json.dumps(loan, ensure_ascii=False)
        self.assertNotIn("Fin des lignes", text, "a single loan has no step")
        self.assertNotIn("lissée", text)
        self.assertIsNone(self.build({"emprunt": {"prets": LOAN["prets"]}})[0], "no schedule without a start")

    def test_the_step_is_named_after_the_shortest_loan(self) -> None:
        both = [*LOAN["prets"], {"nom": "Travaux", "capital": 20000, "duree": 126, "taux": 2}]
        loan, _ = self.build({"emprunt": {**LOAN, "prets": both}})
        self.assertIn("Fin des lignes 10 ans et 6 mois (M126)", json.dumps(loan, ensure_ascii=False))

    def test_the_savings_of_the_bank_make_the_screen(self) -> None:
        _, owned = self.build({}, {"banque-soldes.json": SAVINGS})
        self.assertEqual(owned["resume"], "5 000 € de patrimoine net.")
        self.assertEqual(
            [item["libelle"] for item in owned["blocs"][1]["items"]], ["Patrimoine net", "Épargne et trésorerie"]
        )
        self.assertEqual(self.build({}), (None, None), "nothing told, no screen")

    def test_a_home_without_a_range_nor_a_source(self) -> None:
        typed = {"immobilier": {"valeur": 250000}, "biens_usage": [{"nom": "Vélo", "valeur": 900}]}
        _, owned = self.build({"emprunt": LOAN, "patrimoine": typed})
        detail = next(block for block in owned["blocs"] if block.get("titre", "").startswith("Détail"))
        labels = [row[0] for row in detail["lignes"]]
        self.assertEqual(labels, ["Logement", "Capital restant dû", "Immobilier net", "Vélo", "Patrimoine net total"])
        text = json.dumps(owned, ensure_ascii=False)
        for absent in ("fourchette", "médiane", "freelance", "None", "voiture"):
            self.assertNotIn(absent, text)

    def test_a_year_of_birth_is_enough_to_compare(self) -> None:
        typed = {"immobilier": {"valeur": 150000}, "epargne": {"valeur": 11400}, "naissance": int(DAY[:4]) - 35}
        _, owned = self.build({"patrimoine": typed})
        text = json.dumps(owned, ensure_ascii=False)
        self.assertIn("INSEE, enquête Histoire de vie et Patrimoine 2023-2024", text)
        self.assertIn("la médiane des 30 à 39 ans", owned["resume"])
        compared = next(
            block for pair in owned["blocs"] for block in pair.get("blocs") or [] if "Face aux" in block["titre"]
        )
        self.assertEqual(compared["categories"], ["Toi", "Médiane", "Moyenne"])
        self.assertEqual(compared["series"][0]["valeurs"], [161400, 65700, 161400])
        for absent in ("Moyenne haute", "Épargne médiane", "None"):
            self.assertNotIn(absent, text)

    def test_the_bracket_follows_the_age(self) -> None:
        labels = {age: (age_benchmark(2026 - age, 2026) or {})["tranche"] for age in (18, 29, 30, 69, 70, 101)}
        self.assertEqual([labels[29], labels[30], labels[69]], ["moins de 30 ans", "30 à 39 ans", "60 à 69 ans"])
        self.assertEqual({labels[18], labels[70], labels[101]}, {"moins de 30 ans", "70 ans ou plus"})
        self.assertIsNone(age_benchmark(None, 2026))
        self.assertEqual([line.median for line in BY_AGE], sorted(line.median for line in BY_AGE))

    def test_the_year_is_asked_only_without_figures(self) -> None:
        def asked(wealth_section: dict[str, Any]) -> bool:
            fields = context_schemas({"patrimoine": wealth_section})["patrimoine"]["champs"]
            return "patrimoine.naissance" in [field["cle"] for field in fields]

        self.assertEqual((asked({}), asked({"benchmark": {"tranche": "30 à 39 ans"}})), (True, False))

    def test_only_complete_figures_are_kept(self) -> None:
        self.assertIsNone(loan_settings({"debut": "2024-01", "prets": [{"nom": "Maison"}]}))
        self.assertEqual(wealth_settings({"epargne": {"valeur": 10}}, 99, 2026)["epargne"]["valeur"], 10)
        self.assertIsNone(wealth_settings({"benchmark": {"tranche": "30 à 39 ans"}}, 0, 2026)["benchmark"])
        self.assertEqual([duration_label(months) for months in (9, 12, 126)], ["9 mois", "1 an", "10 ans et 6 mois"])


if __name__ == "__main__":
    unittest.main()
