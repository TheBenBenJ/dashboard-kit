#!/usr/bin/env python3
"""A Bankin' movement can be filed in a category from its own sheet.

The page receives a movement's id only when the tracked history holds it, since `/expense-category` refuses any other;
the « Budget » row then opens the picker of the Budget's expense sheet. The real functions run in node over stand-ins.
Offline: reads the sources and a temporary store.

python3 -I tests/test_bank_movement_category.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
for _path in (str(TESTS_DIR), str(TESTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_brief_data_baseline  # noqa: E402, F401  (isolates DASHBOARD_DATA before build is imported)

from build.budget import bank  # noqa: E402

BLOCKS = TESTS_DIR.parent / "src" / "js" / "blocks"
BANK_FUNCTIONS = ("bankTxBudgetOperation", "bankTxApplyCategory", "bankTxCategoryRow")
BUDGET_FUNCTIONS = (
    "budgetOperationCopies",
    "budgetCategoryChoices",
    "budgetApplyCategory",
    "budgetReturnToCategory",
    "budgetPickCategory",
)
STUB = """
const BUDGET_PENDING_TEXT = 'pending', BUDGET_SAVE_FAILED_TEXT = 'failed';
const calls = [];
let picker = null;
const openBankTxModal = () => calls.push('movement sheet');
const openBudgetExpenseSheet = () => calls.push('expense sheet');
const openBudgetCategorySheet = () => calls.push('category sheet');
const budgetCategoryRow = (ctx, op, origin) => ({
  label: 'Catégorie', value: op.cat,
  onOpen: () => { picker = { ctx, op, origin, choice: { forMerchant: false } }; },
});
"""
BUDGET_BLOCK = {
    "cats": [
        {"nom": "Alimentation", "couleur": "cat-4", "budget_mois": 1000},
        {"nom": "Santé et bien-être", "couleur": "marche", "budget_mois": None},
        {"nom": "Hors budget", "couleur": "rk-hors-budget", "hors": True},
    ],
    "fixes": [{"nom": "Logement", "couleur": "serie-3", "seule": True}],
}
OFF_BUDGET = {"nom": "Hors budget", "couleur": "rk-hors-budget"}
MOVEMENT = {
    "id": "a1",
    "nom": "Boulanger",
    "libelle": "BOULANGER SA",
    "categorie": "High Tech",
    "montant": -30.0,
    "enveloppe": OFF_BUDGET,
    "a_ranger": "enveloppe",
}


def _js_function(path: Path, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", path.read_text(encoding="utf-8"), re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _pick(movement: dict[str, Any], choice: str = "", *, saved: bool = True, direct: bool = True) -> dict[str, Any]:
    """Open the « Budget » row of `movement`, pick `choice`; what was called and what both blocks now hold."""
    script = (
        STUB
        + "".join(_js_function(BLOCKS / "01d-bank-tables-bets.js", name) for name in BANK_FUNCTIONS)
        + "".join(_js_function(BLOCKS / "01c-budget.js", name) for name in BUDGET_FUNCTIONS)
        + f"const block = {json.dumps(BUDGET_BLOCK)}, movement = {json.dumps(movement)};"
        + f"const choice = {json.dumps(choice)}, saved = {json.dumps(saved)}, direct = {json.dumps(direct)};"
        + """
const months = [{ id: '2026-12', ops: [{ id: 'a1', cat: 'Hors budget', sens: 's', m: -30 }] }];
const budgetPageContext = { block, months, weeks: [], direct, rerender: () => calls.push('budget'),
  post: (route, body) => { calls.push([route, body]); return Promise.resolve(saved); } };
const row = bankTxCategoryRow(movement, () => calls.push('card'));
const status = {};
if (row && choice) {
  row.onOpen();
  const category = budgetCategoryChoices(block).find(({ nom }) => nom === choice);
  budgetPickCategory(picker, { category, isCurrent: category.nom === picker.op.cat, status });
}
setTimeout(() => process.stdout.write(JSON.stringify(
  { row: row && [row.label, row.value], calls, movement, op: months[0].ops[0], status: status.textContent })), 0);
"""
    )
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
    result: dict[str, Any] = json.loads(done.stdout)
    return result


@unittest.skipUnless(shutil.which("node"), "node is needed")
class CategoryRowTest(unittest.TestCase):
    """What the « Budget » row of a movement's sheet does."""

    def test_a_picked_category_is_saved_then_shown_everywhere(self) -> None:
        result = _pick(MOVEMENT, "Alimentation")
        self.assertEqual(result["row"], ["Budget", "Hors budget"])
        body = {"id": "a1", "categorie": "Alimentation", "marchand": False}
        self.assertEqual(result["calls"], [["/expense-category", body], "budget", "card", "movement sheet"])
        self.assertEqual(result["op"]["cat"], "Alimentation")
        self.assertEqual(result["movement"]["enveloppe"]["nom"], "Alimentation")
        self.assertFalse(result["movement"]["enveloppe"]["sans_limite"])
        self.assertNotIn("a_ranger", result["movement"])

    def test_the_kind_of_category_follows(self) -> None:
        self.assertEqual(_pick(MOVEMENT, "Logement")["movement"]["enveloppe"]["poste"], "Logement")
        self.assertTrue(_pick(MOVEMENT, "Santé et bien-être")["movement"]["enveloppe"]["sans_limite"])

    def test_a_movement_absent_from_the_month_can_be_filed_too(self) -> None:
        filed = {**MOVEMENT, "id": "z9", "enveloppe": {"nom": "Alimentation", "couleur": "cat-4"}}
        del filed["a_ranger"]
        result = _pick(filed, "Hors budget")
        self.assertEqual(result["calls"][0][1]["id"], "z9")
        self.assertEqual(result["movement"]["enveloppe"]["nom"], "Hors budget")
        self.assertEqual(result["movement"]["a_ranger"], "enveloppe")

    def test_the_current_category_returns_to_the_movement(self) -> None:
        self.assertEqual(_pick(MOVEMENT, "Hors budget")["calls"], ["movement sheet"])

    def test_a_refused_choice_changes_nothing(self) -> None:
        result = _pick(MOVEMENT, "Alimentation", saved=False)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["movement"], MOVEMENT)

    def test_no_picker_when_the_choice_cannot_be_saved(self) -> None:
        without_id = {key: value for key, value in MOVEMENT.items() if key != "id"}
        excluded = {key: value for key, value in MOVEMENT.items() if key != "enveloppe"}
        for movement in (without_id, excluded, {**MOVEMENT, "montant": 30.0}):
            self.assertIsNone(_pick(movement)["row"])
        self.assertIsNone(_pick(MOVEMENT, direct=False)["row"])


class MovementIdTest(unittest.TestCase):
    """Which movements carry their id to the page."""

    def test_only_a_movement_of_the_history_carries_its_id(self) -> None:
        raw = {"libelle": "BOULANGER SA", "categorie": "High Tech", "compte": "Courant", "banque": "Revolut"}
        stored = [
            {**raw, "id": "a1", "date": "2026-11-24", "montant": -30.0, "lien": "x"},
            {**raw, "id": "a2", "date": "2026-11-24", "montant": -31.0, "lien": "x"},
        ]
        sent = [{"libelle": "BOULANGER SA · High Tech", "montant": tx["montant"], "lien": "x"} for tx in stored]
        stores = {"banque-mouvements.json": {"mouvements": stored}}
        with (
            mock.patch.object(bank, "_load_bank_json", lambda name, default: stores.get(name, default)),
            mock.patch.object(bank, "recognized_merchants", list),
            mock.patch.dict(bank.DAY_DATA, {"date": "2026-11-24"}),
        ):
            rows = bank.bankin_movements(sent, history=[stored[0]])
        self.assertEqual([row.get("id") for row in rows], ["a1", None])
        self.assertNotIn("id", rows[1])


if __name__ == "__main__":
    unittest.main()
