#!/usr/bin/env python3
"""The sheet of an expense reads like the Bankin' movement sheet.

Amount and day on top, then label/value rows; « Compter en » and « Catégorie » open their picker, a row that cannot
change says why, and hiding is a button. The real builders and `rkSheetRows` run in node over a small DOM stand-in.
Offline: reads the sources only.

python3 -I tests/test_budget_expense_sheet.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BUDGET_JS = ROOT / "src" / "js" / "blocks" / "01c-budget.js"
SHEET_JS = ROOT / "src" / "js" / "blocks" / "03b-modals-treatments-recovery.js"
OVERRIDES_CSS = ROOT / "src" / "css" / "blocks" / "90-overrides.css"
BUDGET_FUNCTIONS = (
    "budgetOperationDay",
    "budgetOperationMonths",
    "budgetCountInRow",
    "budgetCategoryRow",
    "buildBudgetHideButton",
    "fillBudgetExpenseSheet",
)
SHEET_FUNCTIONS = (
    "rkSheetTextParts",
    "rkSheetFillValue",
    "rkSheetIsShort",
    "rkSheetIsLong",
    "rkSheetBindRow",
    "rkSheetRows",
)
STUB = """
const SHEET_GRID_MAX_CELLS = 4, SHEET_GRID_PAIR_CELLS = 2, SHEET_GRID_SHORT_CHARS = 28, SHEET_VALUE_LONG_CHARS = 40;
const SHEET_COMMAND = /(?!)/g;  // no command in an expense
const BUDGET_PENDING_TEXT = 'pending', BUDGET_SAVE_FAILED_TEXT = 'failed';
const calls = [];
const el = (tag, className, text) => ({
  nodeType: 1, className: className || '', textContent: text || '', children: [],
  classList: { contains: () => false },
  appendChild(child) { this.children.push(child); return child; },
  get lastElementChild() { return this.children[this.children.length - 1]; },
});
const document = { createTextNode: (text) => el('#text', '', text) };
const createIcon = (name, className) => el('svg', className);
const bankCircle = () => el('span', 'circle');
const rkSheetCategoryNode = () => null;
const budgetCategoryColor = () => 'cat-4';
const bankFormatEuros = (value) => value + ' EUR';
const rkShortDate = (date, form) =>
  form === 'rel' ? (date === '2026-12-16' ? 'hier' : 'il y a 2 jours') : 'mar. ' + date.slice(8) + ' déc.';
const budgetDayOfPeriod = (op) => 'day ' + op.j;
const budgetMonthId = (date) => date.slice(0, 7);
const budgetYearOf = (month) => Number(month.slice(0, 4));
const budgetMonthLabel = (month) => month;
const budgetOperationCopies = () => [];
const budgetReturnToCategory = () => calls.push('return');
const openBudgetMonthPicker = () => calls.push('month');
const openBudgetCategoryPicker = () => calls.push('category');
const rkMakeFocusableAction = (node, onOpen) => { node.onclick = onOpen; };
const rkButton = (label, options) => Object.assign(el('button', 'rk-btn', label), { options });
const text = (node) => node.textContent + node.children.map(text).join('');
"""


def _js_function(path: Path, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", path.read_text(encoding="utf-8"), re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _sheet(operation: dict[str, Any], post_ok: bool = True) -> dict[str, Any]:
    """Fill the sheet of `operation`, click every row that opens, then its hide button."""
    script = (
        STUB
        + "".join(_js_function(BUDGET_JS, name) for name in BUDGET_FUNCTIONS)
        + "".join(_js_function(SHEET_JS, name) for name in SHEET_FUNCTIONS)
        + f"const op = {json.dumps(operation)}; const ok = {json.dumps(post_ok)};"
        + """
const panel = el('div');
const status = el('p', 'note bk-op-st');
const ctx = { block: {}, post: (route, body) => { calls.push([route, body]); return Promise.resolve(ok); } };
fillBudgetExpenseSheet(panel, { ctx, op, origin: { period: {} }, status });
panel.appendChild(buildBudgetHideButton(ctx, { op, origin: { period: {} }, status }));
const [grid, list, statusEl, button] = panel.children;
const pair = (node) => [text(node.children[0]), text(node.children[1])];
const rows = list.children.map((row) => [...pair(row), !!row.onclick]);
list.children.forEach((row) => row.onclick && row.onclick());
button.options.onClick().then(() => process.stdout.write(JSON.stringify({
  grid: grid.children.map(pair), rows, button: button.textContent, status: statusEl.textContent, calls,
  hidden: !!op.cache,
})));
"""
    )
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


EXPENSE = {
    "id": "a1",
    "d": "2026-12-15",
    "nom": "PrepMyMeal",
    "lib": "Sp Prepmymeal Fr",
    "m": -54.3,
    "cat": "Alimentation",
    "sens": "s",
    "rep": True,
}


@unittest.skipUnless(shutil.which("node"), "node is needed")
class ExpenseSheetTest(unittest.TestCase):
    """What the sheet shows and what its rows and button do."""

    def test_an_expense_shows_its_facts_then_the_rows_that_open(self) -> None:
        sheet = _sheet(EXPENSE)
        self.assertEqual(sheet["grid"], [["Montant", "-54.3 EUR"], ["Jour", "mar. 15 déc."]])
        self.assertEqual(
            sheet["rows"],
            [
                ["Libellé de la banque", "Sp Prepmymeal Fr", False],
                ["Compter en", "2026-12", True],
                ["Catégorie", "Alimentation", True],
            ],
        )
        self.assertEqual(
            sheet["calls"], ["month", "category", ["/expense-visibility", {"id": "a1", "masque": True}], "return"]
        )
        self.assertTrue(sheet["hidden"])

    def test_a_moved_expense_keeps_its_own_day(self) -> None:
        sheet = _sheet({**EXPENSE, "d": "2027-01-04", "od": "2026-12-15"})
        self.assertEqual(sheet["grid"][1], ["Jour", "mar. 15 déc."])
        self.assertEqual(sheet["rows"][1], ["Compter en", "2027-01", True])

    def test_yesterday_is_said_next_to_the_date(self) -> None:
        sheet = _sheet({**EXPENSE, "d": "2026-12-16"})
        self.assertEqual(sheet["grid"][1], ["Jour", "mar. 16 déc. · hier"])

    def test_a_fixed_charge_says_why_its_month_cannot_change(self) -> None:
        sheet = _sheet({**EXPENSE, "rep": False, "fixe": True})
        self.assertEqual(sheet["rows"][1], ["Compter en", "Un prélèvement compte sur son mois", False])
        self.assertEqual(sheet["rows"][2], ["Catégorie", "Alimentation, charge fixe", True])

    def test_an_income_opens_nothing(self) -> None:
        sheet = _sheet({**EXPENSE, "rep": False, "sens": "e", "m": 12})
        self.assertEqual(sheet["grid"][0], ["Montant", "+12 EUR"])
        self.assertEqual([row[2] for row in sheet["rows"]], [False, False, False])

    def test_a_refused_save_keeps_the_sheet_and_says_so(self) -> None:
        sheet = _sheet({**EXPENSE, "cache": True}, post_ok=False)
        self.assertEqual(sheet["button"], "Réafficher cette dépense")
        self.assertEqual(sheet["status"], "failed")
        self.assertNotIn("return", sheet["calls"])
        self.assertTrue(sheet["hidden"])


class SheetListsTest(unittest.TestCase):
    """The category picker's merchant switch is its own block, not glued under the categories."""

    def test_two_lists_in_a_row_are_spaced(self) -> None:
        css = OVERRIDES_CSS.read_text(encoding="utf-8")
        self.assertRegex(css, r"\.rk-fiche-corps ul\.rk-liste \+ ul\.rk-liste \{\s*margin-top: [1-9]\d*px;")


if __name__ == "__main__":
    unittest.main()
