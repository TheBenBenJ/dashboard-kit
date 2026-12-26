#!/usr/bin/env python3
"""Budget › Suivi: the month card, the categories, the row of three cards, and the neutral spending gauge.

Verifies:
- `buildBudgetGauge` renders a pace mark under 100 % and rescales with a 100 % cap + hatched overrun above 100 %.
- `rkLayoutBudgetTop` puts the movements, the refunds and the food spending in one row, in that order, whatever is
  missing.
- « Par catégorie » puts the categories without spending in a sheet, and nothing unfolds inside a card.
- « Remboursements santé » is a list whose rows open the care's sheet.

python3 -I tests/test_budget_three_cards.py
"""

from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUDGET_JS = ROOT / "src" / "js" / "blocks" / "01c-budget.js"
REFUNDS_JS = ROOT / "src" / "js" / "blocks" / "01i-budget-refunds.js"
LIST_JS = ROOT / "src" / "js" / "core" / "02c-list.js"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"


def _js_function(source: str, name: str) -> str:
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _run_node(code: str) -> dict:
    script = (
        """
function el(tag, className, text) {
  const attrs = {};
  const classes = new Set((className || '').split(/\\s+/).filter(Boolean));
  return {
    tag,
    className: className || '',
    text: text || '',
    title: '',
    style: {},
    children: [],
    classList: {
      add(c) { classes.add(c); },
      contains(c) { return classes.has(c); },
    },
    setAttribute(k, v) { attrs[k] = v; },
    getAttribute(k) { return attrs[k]; },
    appendChild(child) { this.children.push(child); return child; },
  };
}
const BUDGET_PERCENT = 100;
const document = { createDocumentFragment: () => el('fragment') };
const rkMoreList = ({ label, value, content }) => {
  const row = el('ul', 'rk-more', label);
  if (value) row.appendChild(el('span', '', value));
  row.content = content;
  return row;
};
"""
        + code
    )
    res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


class BudgetThreeCardsTest(unittest.TestCase):
    budget_src = BUDGET_JS.read_text(encoding="utf-8")
    ranketta_src = RANKETTA_JS.read_text(encoding="utf-8")

    def test_spending_gauge_pace_mark_under_100_percent(self) -> None:
        code = (
            _js_function(self.budget_src, "budgetPeriodPacePercent")
            + _js_function(self.budget_src, "buildBudgetGauge")
            + """
const pace = budgetPeriodPacePercent({ aujourdhui: 19, jours: 31 });
const gauge = buildBudgetGauge(8, { pacePercent: pace });
console.log(JSON.stringify({
  className: gauge.className,
  pace,
  children: gauge.children.map(c => ({ className: c.className, left: c.style.left, width: c.style.width })),
}));
"""
        )
        out = _run_node(code)
        self.assertIn("bk-jauge ok", out["className"])
        self.assertAlmostEqual(out["pace"], (19 / 31) * 100, places=3)
        self.assertEqual([c["className"] for c in out["children"]], ["bk-g-fill", "bk-g-repere"])
        self.assertEqual(out["children"][0]["width"], "8.0%")
        self.assertEqual(out["children"][1]["left"], "61.3%")

    def test_spending_gauge_rescales_and_hatches_over_100_percent(self) -> None:
        code = (
            _js_function(self.budget_src, "buildBudgetGauge")
            + """
const gauge = buildBudgetGauge(213, { pacePercent: 61 });
console.log(JSON.stringify({
  className: gauge.className,
  valuenow: gauge.getAttribute('aria-valuenow'),
  children: gauge.children.map(c => ({
    className: c.className,
    left: c.style.left,
    width: c.style.width,
    title: c.title,
  })),
}));
"""
        )
        out = _run_node(code)
        self.assertIn("bk-jauge trop", out["className"])
        self.assertEqual(out["valuenow"], "213")
        self.assertEqual([c["className"] for c in out["children"]], ["bk-g-fill", "bk-g-trop", "bk-g-cap"])
        self.assertEqual(out["children"][0]["width"], "46.9%")
        self.assertEqual(out["children"][1]["left"], "46.9%")
        self.assertEqual(out["children"][2]["left"], "46.9%")
        self.assertEqual(out["children"][2]["title"], "Budget (100 %)")

    def test_row_takes_the_cards_present_in_reading_order(self) -> None:
        cards = re.search(r"^const RK_BUDGET_ROW_CARDS = .*?;$", self.ranketta_src, re.S | re.M)
        assert cards is not None
        code = (
            cards.group(0)
            + _js_function(self.ranketta_src, "rkLayoutBudgetTop")
            + """
function layout(present) {
  const root = el('div', 'bk');
  const section = {
    querySelector(selector) {
      if (selector.includes('budget_mois')) return root;
      const name = present.find(card => selector.endsWith(card));
      return name ? { closest: () => ({ name }) } : null;
    },
  };
  rkLayoutBudgetTop(section);
  return root.children.map(row => [row.className, row.children.map(card => card.name)]);
}
console.log(JSON.stringify({
  all: layout(['.rk-alim-carte', '.bk-remb', '.mvb']),
  some: layout(['.rk-alim-carte', '.mvb']),
  none: layout([]),
}));
"""
        )
        out = _run_node(code)
        self.assertEqual(out["all"], [["bk-trio", [".mvb", ".bk-remb", ".rk-alim-carte"]]])
        self.assertEqual(out["some"], [["bk-trio", [".mvb", ".rk-alim-carte"]]])
        self.assertEqual(out["none"], [])

    def test_categories_without_spending_open_in_a_sheet(self) -> None:
        code = (
            _js_function(self.budget_src, "buildBudgetAnalysisList")
            + """
const buildBudgetAnalysisItem = (ctx, row) => el('li', '', row.nom);
const names = list => list.children.map(item => item.text);
const period = { libelle: 'Décembre' };
const draw = rows => buildBudgetAnalysisList({}, { period, rows, total: 10 }).children;
const [shown, more] = draw([
  { nom: 'Courses', ops: [1] }, { nom: 'Shopping', ops: [], caches: [1] }, { nom: 'Banque', ops: [] },
]);
console.log(JSON.stringify({
  shown: names(shown),
  title: more.text,
  sheet: names(more.content),
  debits: draw([{ nom: 'EDF', ops: [], rec: [{}] }]).length,
}));
"""
        )
        out = _run_node(code)
        self.assertEqual(out["shown"], ["Courses"])
        self.assertEqual(out["title"], "2 catégories sans dépense")
        self.assertEqual(out["sheet"], ["Shopping", "Banque"])
        self.assertEqual(out["debits"], 1)

    def test_refunds_are_a_list_whose_rows_open_the_care(self) -> None:
        source = REFUNDS_JS.read_text(encoding="utf-8")
        constants = re.findall(r"^const BUDGET_REFUND(?:S_SHOWN|_NONE) = .*;$", source, re.M)
        labels = re.search(r"^const BUDGET_REFUND_STATE_LABELS = .*?^};$", source, re.S | re.M)
        assert labels is not None
        code = (
            "\n".join([*constants, labels.group(0)])
            + _js_function(source, "renderBudgetRefundsList")
            + _js_function(source, "buildBudgetRefundRow")
            + _js_function(LIST_JS.read_text(encoding="utf-8"), "rkMoreRow")
            + _js_function(LIST_JS.read_text(encoding="utf-8"), "rkShortList")
            + """
const budgetPageContext = { direct: true };
const budgetOperationPicture = op => op.id;
const createIcon = name => name;
const bankIcon = name => name;
const rkListRow = options => ({ options });
let sheet = null;
const rkOpenSheetModal = options => { sheet = { ...options, area: el('div') }; options.fill(sheet.area); };
const opened = [];
const openRecentExpenseSheet = (op, onDone, title) => opened.push({ op, onDone, title });
const lignes = [
  ['Pharmacie', 'En partie', '2 déc.', '24,70 €', '5,00 €'],
  ['Dentiste', 'Remboursé', '1 déc.', '9 €', '9 €']]
  .concat(Array.from({ length: 6 }, (_, index) => ['Soin ' + index, 'En attente', '1 nov.', '9 €', '–']));
const ops = lignes.map((_, index) => ({ id: 'op' + index }));
const card = renderBudgetRefundsList({ titre: 'Remboursements santé', lignes, ops });
const [list] = card.children;
const more = list.children.at(-1).options;
more.onOpen();
const first = list.children[0].options;
const amounts = item => item.options.trailing.children.map(node => node.text);
const before = first.subtitle.text;
first.onOpen();
opened[0].onDone({ remb: { etat: 'rembourse' } });
console.log(JSON.stringify({
  shown: list.children.length,
  more: [more.title, more.trailing.text],
  sheet: [sheet.title, sheet.area.children[0].children.length],
  before,
  after: first.subtitle.textContent,
  opened: [opened[0].op.id, opened[0].title],
  amounts: list.children.slice(0, 3).map(amounts),
  withoutOps: renderBudgetRefundsList({ lignes }).children[0].children[0].options.onOpen,
}));
"""
        )
        out = _run_node(code)
        self.assertEqual((out["shown"], out["more"]), (6, ["Tous les soins", "8"]))
        self.assertEqual(out["sheet"], ["Remboursements santé", 8])
        self.assertEqual((out["before"], out["after"]), ("En partie · 2 déc.", "Remboursé · 2 déc."))
        self.assertEqual(out["opened"], ["op0", "Remboursements santé"])
        self.assertEqual(out["amounts"], [["24,70 €", "5,00 € reçus"], ["9 €"], ["9 €"]])
        self.assertIsNone(out["withoutOps"])

    def test_more_row_opens_the_same_content_in_a_sheet(self) -> None:
        code = (
            _js_function(LIST_JS.read_text(encoding="utf-8"), "rkMoreRow")
            + _js_function(LIST_JS.read_text(encoding="utf-8"), "rkMoreList").replace("rkMoreList", "moreRow")
            + """
const rkListRow = options => ({ options });
const sheets = [];
const rkOpenSheetModal = options => sheets.push(options);
const content = el('div');
const list = moreRow({ label: '3 prêts', value: '900 €', title: 'Tes prêts', content });
const { onOpen, title, trailing } = list.children[0].options;
const inside = [1, 2].map(() => {
  onOpen();
  const area = el('div');
  sheets.pop().fill(area);
  return area.children[0] === content;
});
console.log(JSON.stringify({ title, value: trailing.text, inside, lines: list.children.length }));
"""
        )
        out = _run_node(code)
        self.assertEqual(out, {"title": "3 prêts", "value": "900 €", "inside": [True, True], "lines": 1})

    def test_nothing_unfolds_inside_a_card(self) -> None:
        accounts = REFUNDS_JS.with_name("01j-budget-accounts.js").read_text(encoding="utf-8")
        for source in (
            _js_function(self.budget_src, "buildBudgetAnalysisList"),
            REFUNDS_JS.read_text(encoding="utf-8"),
            accounts,
        ):
            self.assertNotIn("details", source)

    def test_nothing_is_said_twice(self) -> None:
        for gone in ("bk-budrow", "bk-vues", "bk-mode", "Simplifié", "buildBudgetCategoryGrid", "bk-hero-slot"):
            self.assertNotIn(gone, self.budget_src)

    def test_period_controls_sit_in_the_month_card_title(self) -> None:
        render = _js_function(self.budget_src, "renderBudgetPeriod")
        self.assertIn("side: controls.root", render)

    def test_month_card_keeps_no_wash_under_its_halo(self) -> None:
        glass_css = (ROOT / "src" / "css" / "blocks" / "95-verre.css").read_text(encoding="utf-8")
        self.assertNotIn(".rk-cadre.bk-ana::before", glass_css)


if __name__ == "__main__":
    unittest.main()
