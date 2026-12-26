#!/usr/bin/env python3
"""Characterization tests for build/budget/bank.py, build/budget/tracking/__init__.py, and build/budget/finances.py.

Runs completely offline with a synthetic build.context and temporary data files so no real Bankin' history or
brief data is touched.

python3 -I tests/test_budget_tracking.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr as _date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {
    "finances": {
        "seuil_alerte_jour_pct": 4.0,
        "lignes": [
            {"nom": "CW8", "mensualite": 300},
            {"nom": "BTC", "mensualite": 100},
        ],
        "budget": {
            "postes": [
                {"libelle": "Loyer", "groupe": "Logement", "montant": 900, "jour": 5, "bankin": ["loyer"]},
                {"libelle": "EDF", "groupe": "Logement", "montant": 80, "jour": 15, "bankin": ["edf"]},
                {
                    "libelle": "Eau",
                    "groupe": "Logement",
                    "montant": 30,
                    "jour": None,
                    "rythme": "par trimestre",
                    "bankin": ["veolia"],
                },
                {
                    "libelle": "Assurance",
                    "groupe": "Voiture",
                    "montant": 50,
                    "jour": 25,
                    "hors_total": True,
                    "motif": "test",
                },
            ],
            "box_repas": {"prepmymeal": {"semaine": 50}},
            "suivi": {
                "depuis": "2026-11-02",
                "enveloppes": [
                    {"nom": "Alimentation", "mois": 400, "libelles": ["carrefour"], "categories": ["alimentation"]},
                    {"nom": "Shopping", "mois": 150, "categories": ["shopping"]},
                    {"nom": "Pro", "sans_limite": True, "libelles": ["aws"]},
                ],
                "exclure": [
                    {"motif": "virement entre tes comptes", "libelles": ["virement interne"]},
                    {"motif": "remboursement", "categories": ["remboursement"], "credits_seulement": True},
                ],
            },
        },
    }
}
_context.DAY_DATA = {
    "date": "2026-11-18",
    "freelance": {
        "previsionnel_depuis": 11,
        "mois": [{"mois": "novembre", "net": 4000}],
    },
}
_context.WEB_DATA = {
    "genere_a": "2026-11-18T08:00",
    "erreurs": [],
    "cours": [
        {
            "nom": "CW8",
            "classe": "ETF",
            "symbole": "CW8.PA",
            "devise": "EUR",
            "mensualite": 300,
            "dernier": 520.0,
            "plus_haut_3m": 530.0,
            "var_jour_pct": 1.2,
            "var_1m_pct": 3.0,
            "var_3m_pct": 6.0,
            "serie": [["2026-08-25", 490.0], ["2026-11-18", 520.0]],
        },
        {
            "nom": "BTC",
            "classe": "Crypto",
            "symbole": "BTC-EUR",
            "devise": "EUR",
            "mensualite": 100,
            "dernier": 80000.0,
            "plus_haut_3m": 92000.0,
            "var_jour_pct": -5.0,
            "var_1m_pct": -4.0,
            "var_3m_pct": 10.0,
            "serie": [["2026-08-25", 72000.0], ["2026-11-18", 80000.0]],
        },
        {"nom": "EUR/USD", "classe": "Devise", "symbole": "EURUSD=X", "devise": "USD", "dernier": 1.08},
    ],
}
_context.TITLES = {"budget": "Budget", "finances": "Finances"}
_context.INCIDENTS = []
_context.date_fr = _date_fr
sys.modules.setdefault("build.context", _context)

from build.budget import bank as budget_bank  # noqa: E402
from build.budget import finances  # noqa: E402
from build.budget import tracking as budget_tracking  # noqa: E402
from core.paths import store_path  # noqa: E402

CONTEXT = sys.modules["build.context"]


class BudgetBankTests(unittest.TestCase):
    """Bank movement classification and monthly recurrence detection."""

    def test_classify_expense_paths(self) -> None:
        """Bank movements are classified as excluded, fixed item, envelope or outside the budget."""
        budget_cfg = CONTEXT.CONFIG["finances"]["budget"]
        tracking, fixed_items = budget_cfg["suivi"], budget_cfg["postes"]
        with mock.patch.object(budget_bank, "category_overrides", return_value={"ops": {}, "marchands": {}}):
            self.assertEqual(
                budget_bank.assign_budget_category(
                    {"libelle": "Virement interne", "montant": -100}, tracking, fixed_items
                ),
                ("exclu", "virement entre tes comptes"),
            )
            kind, target = budget_bank.assign_budget_category(
                {"libelle": "PRLV EDF", "montant": -82}, tracking, fixed_items
            )
            self.assertEqual((kind, target["libelle"]), ("poste", "EDF"))
            self.assertEqual(
                budget_bank.assign_budget_category({"libelle": "CB Carrefour", "montant": -45}, tracking, fixed_items),
                ("enveloppe", "Alimentation"),
            )
            self.assertEqual(
                budget_bank.assign_budget_category({"libelle": "CB Mystere", "montant": -30}, tracking, fixed_items),
                ("hors", None),
            )
            self.assertEqual(
                budget_bank.assign_budget_category({"libelle": "Remboursement", "montant": 25}, tracking, fixed_items),
                ("exclu", "rentrée d'argent"),
            )

    def test_monthly_recurrence_detection(self) -> None:
        """A debit repeated every month is counted, with the month it started."""
        past = [
            {"date": "2026-10-15", "libelle": "CB Spotify", "montant": -10.99},
            {"date": "2026-09-15", "libelle": "CB Spotify", "montant": -10.99},
        ]
        res = budget_bank.monthly_recurrence_since(
            {"date": "2026-11-15", "libelle": "CB Spotify", "montant": -10.99},
            past,
            __import__("datetime").date(2026, 1, 1),
        )
        self.assertEqual(res, {"fois": 3, "depuis": "2026-09-15"})


def _november_bank_history() -> dict:
    """Build six bank movements of November 2026 (rent, energy, groceries, unknown, pro, income)."""
    history = {
        "mouvements": {
            "1": {
                "id": "1",
                "date": "2026-11-05",
                "libelle": "PRLV Loyer",
                "montant": -900.0,
                "categorie": "Logement",
            },
            "2": {"id": "2", "date": "2026-11-15", "libelle": "PRLV EDF", "montant": -95.0, "categorie": "Énergie"},
            "3": {
                "id": "3",
                "date": "2026-11-16",
                "libelle": "CB Carrefour",
                "montant": -120.0,
                "categorie": "Alimentation",
            },
            "4": {
                "id": "4",
                "date": "2026-11-17",
                "libelle": "CB Inconnu",
                "montant": -42.5,
                "categorie": "Autres",
            },
            "5": {"id": "5", "date": "2026-11-17", "libelle": "CB AWS", "montant": -20.0, "categorie": "Pro"},
            "6": {
                "id": "6",
                "date": "2026-11-18",
                "libelle": "Virement client",
                "montant": 1500.0,
                "categorie": "Revenus",
            },
        }
    }
    return history


class BudgetTrackingAndFinancesTests(unittest.TestCase):
    """Expense tracking and the Finances theme built from it."""

    def test_track_expenses_and_finances_theme(self) -> None:
        """The November bank history gives the budget blocks and the Finances theme."""
        history = _november_bank_history()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            store_path("banque-historique.json", root=root, ensure=True).write_text(
                json.dumps(history), encoding="utf-8"
            )
            store_path("depenses-masquees.json", root=root, ensure=True).write_text("[]", encoding="utf-8")
            store_path("depenses-reports.json", root=root, ensure=True).write_text("{}", encoding="utf-8")
            store_path("enseignes-logos.json", root=root, ensure=True).write_text("{}", encoding="utf-8")
            with (
                mock.patch.object(budget_tracking, "ROOT", root),
                mock.patch.object(budget_bank, "ROOT", root),
                mock.patch.object(budget_bank, "recognized_merchants", return_value=[]),
                mock.patch.object(budget_tracking, "recognized_merchants", return_value=[]),
                mock.patch.object(budget_bank, "_CATEGORY_OVERRIDES", []),
            ):
                blocks, points = budget_tracking.track_expenses()
        block_types = [b["type"] for b in blocks]
        self.assertIn("kpis", block_types)
        self.assertIn("enveloppes", block_types)
        self.assertIn("budget_mois", block_types)
        self.assertIn("semaines_budget", block_types)
        # « Tes dernières dépenses » was removed from Budget
        self.assertNotIn("table", block_types)
        point_titles = [p["titre"] for p in points]
        self.assertIn("Semaine.", point_titles)
        self.assertIn("Hors budget.", point_titles)
        self.assertIn("Prélèvements.", point_titles)

        fin_theme = finances.theme_finances()
        self.assertEqual(fin_theme["id"], "finances")
        self.assertIn("BTC", fin_theme["resume"])
        self.assertEqual(fin_theme["blocs"][0]["type"], "analyse")

        title, detail = finances.debit_home_card(
            {"libelle": "EDF", "montant": 80, "groupe": "Logement", "organisme": "EDF"}
        )
        self.assertEqual(title, "Prélèvement EDF")
        self.assertEqual(detail, "80 €, logement · EDF")


class RecentExpensesTableTests(unittest.TestCase):
    """Each row of « Tes dernières dépenses » carries its budget operation, so it opens the budget's expense sheet."""

    @staticmethod
    def _blocks(movements: dict[str, dict[str, object]], deferrals: dict[str, str]) -> list[dict]:
        """Build the recent-expenses blocks from these movements and deferrals in a temporary data folder."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stores = {
                "banque-historique.json": {"mouvements": movements},
                "depenses-masquees.json": [],
                "depenses-reports.json": deferrals,
                "enseignes-logos.json": {},
            }
            for name, content in stores.items():
                store_path(name, root=root, ensure=True).write_text(json.dumps(content), encoding="utf-8")
            with (
                mock.patch.object(budget_tracking, "ROOT", root),
                mock.patch.object(budget_bank, "ROOT", root),
                mock.patch.object(budget_bank, "recognized_merchants", return_value=[]),
                mock.patch.object(budget_tracking, "recognized_merchants", return_value=[]),
                mock.patch.object(budget_bank, "_CATEGORY_OVERRIDES", []),
            ):
                blocks, _ = budget_tracking.track_expenses()
        return blocks

    def test_recent_expenses_table_is_omitted(self) -> None:
        movements = {
            "3": {"id": "3", "date": "2026-11-16", "libelle": "CB Carrefour", "montant": -120.0},
            "4": {"id": "4", "date": "2026-11-17", "libelle": "CB Inconnu", "montant": -42.5},
            "5": {"id": "5", "date": "2026-11-17", "libelle": "CB AWS", "montant": -20.0},
        }
        blocks = self._blocks(movements, {"3": "2026-12"})
        self.assertFalse(any(b["type"] == "table" and b.get("titre") == "Tes dernières dépenses" for b in blocks))

    def test_month_operations_keep_their_kind(self) -> None:
        movements = {
            "1": {"id": "1", "date": "2026-11-05", "libelle": "PRLV Loyer", "montant": -900.0, "categorie": "Logement"},
            "3": {"id": "3", "date": "2026-11-16", "libelle": "CB Carrefour", "montant": -120.0},
            "6": {
                "id": "6",
                "date": "2026-11-18",
                "libelle": "Virement client",
                "montant": 1500.0,
                "categorie": "Revenus",
            },
        }
        month = next(b for b in self._blocks(movements, {}) if b["type"] == "budget_mois")["mois"][-1]
        by_id = {op["id"]: op for op in month["ops"]}
        # a fixed charge counts on its month, an envelope expense can move, money coming in is not spending
        self.assertEqual((by_id["1"]["sens"], by_id["1"].get("fixe"), by_id["1"].get("rep")), ("s", True, None))
        self.assertEqual((by_id["3"]["sens"], by_id["3"].get("fixe"), by_id["3"].get("rep")), ("s", None, True))
        self.assertEqual((by_id["6"]["sens"], by_id["6"].get("fixe"), by_id["6"].get("rep")), ("e", None, None))


if __name__ == "__main__":
    unittest.main()
