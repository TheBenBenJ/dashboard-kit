#!/usr/bin/env python3
"""No list or table row wraps onto extra lines and grows taller than its siblings.

« Santé et bien-être (sans limite) » once wrapped onto two lines and stretched its row. Checks both the real JS builders
(`tableBuildCell`, `tableBindRecentExpense`, `vendorsBuildRow`) in Node and the CSS single-line rules across tables and
lists. Offline: reads sources only.

python3 -I tests/test_list_row_nowrap.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLES_JS = ROOT / "src" / "js" / "blocks" / "01d-bank-tables-bets.js"
GLASS_JS = ROOT / "src" / "js" / "blocks" / "00b-charts-glass.js"
POLISH_CSS = ROOT / "src" / "css" / "blocks" / "89-polish.css"
RANKETTA_CSS = ROOT / "src" / "css" / "core" / "06-ranketta.css"
LIST_CSS = ROOT / "src" / "css" / "core" / "07-list.css"
COMPONENTS_CSS = ROOT / "src" / "css" / "core" / "02-components.css"
HOME_CSS = ROOT / "src" / "css" / "blocks" / "01-home.css"
SPORTS_CSS = ROOT / "src" / "css" / "blocks" / "02-sports.css"
BUDGET_CSS = ROOT / "src" / "css" / "blocks" / "06-files-notes-budget.css"
VERRE_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"


def _extract_js_function(path: Path, name: str) -> str:
    """Return the full top-level JS function definition for `name`."""
    source = path.read_text(encoding="utf-8")
    match = re.search(rf"^function {name}\([\s\S]*?^\}}\n", source, re.M)
    if not match:
        raise AssertionError(f"{name} not found in {path.name}")
    return match.group(0)


def _run_node(script: str) -> object:
    """Execute `script` in Node and decode its JSON stdout."""
    res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


class TableAndVendorJsTest(unittest.TestCase):
    """Recent-expense table cells and Alimentation vendor notes wrap text in an ellipsizable span."""

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_recent_expense_cells_wrap_text_and_update_cleanly(self) -> None:
        build_cell = _extract_js_function(TABLES_JS, "tableBuildCell")
        render_counted = _extract_js_function(TABLES_JS, "tableRenderCountedIn")
        bind_recent = _extract_js_function(TABLES_JS, "tableBindRecentExpense")
        script = (
            """
function el(tag, cls, text) {
  const classes = new Set((cls || '').split(/\\s+/).filter(Boolean));
  const node = {
    tag,
    className: cls || '',
    _text: text == null ? '' : String(text),
    children: [],
    style: { setProperty() {} },
    classList: {
      add: (c) => classes.add(c),
      toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)),
      contains: (c) => classes.has(c),
    },
    get textContent() {
      return this.children.length ? this.children.map((c) => c.textContent).join('') : this._text;
    },
    set textContent(v) {
      this._text = String(v);
      this.children = [];
    },
    get firstChild() { return this.children[0] || null; },
    get lastElementChild() { return this.children[this.children.length - 1] || null; },
    appendChild(c) { this.children.push(c); return c; },
    insertBefore(c, ref) {
      const idx = this.children.indexOf(ref);
      if (idx < 0) this.children.push(c);
      else this.children.splice(idx, 0, c);
      return c;
    },
    querySelector(sel) {
      const wanted = sel.split(',').map((s) => s.trim().replace(/^\\./, ''));
      return this.children.find((c) => wanted.some((w) => c.classList.contains(w))) || null;
    },
  };
  return node;
}
const rkResolveBrand = () => null;
const rkResolveMerchant = () => null;
const rkLogo = (d) => el('span', 'rk-marque mini', d);
const rkStatusBadge = (t) => el('span', 'rk-etat', t);
const createIcon = (name) => el('svg', name);
const budgetPageContext = { direct: true };
const budgetOperationMonths = (op) => ({ current: op.mois || '2026-12' });
let sheetCallback = null;
const rkMakeFocusableAction = (_row, cb) => { cb(); };
const openRecentExpenseSheet = (_op, onSave) => { sheetCallback = onSave; };
"""
            + build_cell
            + render_counted
            + bind_recent
            + """
const block = { reports: [{}], couleurs: {} };
const row = ['Nccm', 'Santé et bien-être (sans limite)', '14 déc.', '21,00 €'];
const cols = [
  { libelle: 'Dépense', num: false },
  { libelle: 'Enveloppe', num: false },
  { libelle: 'Jour', num: false },
  { libelle: 'Montant', num: true },
];
const tr = el('tr');
cols.forEach((col, colIndex) => {
  const cell = tableBuildCell(
    { block, pill: [false, false, false, false] },
    { row, rowIndex: 0, col, colIndex, total: false }
  );
  tr.appendChild(cell);
});
tr.appendChild(el('td', 'compte-en'));
const report = { mois: '2026-12', options: [['2026-12', 'déc.']] };
tableBindRecentExpense(tr, report, { mois: '2026-12' });
const beforeSpan = tr.children[1].children[0] && tr.children[1].children[0].className;
sheetCallback({ cat: 'Alimentation', mois: '2026-12', cache: false });
process.stdout.write(JSON.stringify({
  depSpan: tr.children[0].children[0] && tr.children[0].children[0].className,
  envSpan: beforeSpan,
  numChildren: tr.children[3].children.length,
  envAfter: tr.children[1].textContent,
  envSpanPreserved: tr.children[1].children[0] && tr.children[1].children[0].className,
}));
"""
        )
        result = _run_node(script)
        self.assertEqual(
            result,
            {
                "depSpan": "t-tx",
                "envSpan": "t-tx",
                "numChildren": 0,
                "envAfter": "Alimentation",
                "envSpanPreserved": "t-tx",
            },
        )

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_alimentation_vendor_note_uses_ellipsizable_span(self) -> None:
        build_row = _extract_js_function(GLASS_JS, "vendorsBuildRow")
        script = (
            """
function el(tag, cls, text) {
  return {
    tag,
    className: cls || '',
    textContent: text == null ? '' : String(text),
    children: [],
    appendChild(c) { this.children.push(c); return c; },
    addEventListener() {},
  };
}
const rkResolveBrand = () => null;
const rkLogo = () => el('span', 'rk-alim-logo');
const createIcon = (name) => el('svg', name);
const glassFormatValue = (v, u) => v + ' ' + u;
const glassFormatPercentDelta = () => '+5 %';
const glassFullMonthName = (m) => m;
const vendorsBuildMiniBars = () => el('span', 'rk-alim-spark');
"""
            + build_row
            + """
const row = vendorsBuildRow(
  { nom: 'HelloFresh', valeurs: [120, 140], note: 'en pause depuis novembre' },
  {
    block: { unite: '€' },
    summary: { categories: ['oct.', 'nov.'], completeEnd: 2, lastComplete: 1, prevComplete: 0, hasCurrent: false },
    tooltip: { show() {}, hide() {} },
  }
);
const sub = row.children.find((c) => c.className === 'rk-alim-sub');
process.stdout.write(JSON.stringify(sub.children.map((c) => [c.tag, c.className, c.textContent])));
"""
        )
        result = _run_node(script)
        self.assertEqual(
            result,
            [
                ["span", "rk-alim-spark", ""],
                ["span", "rk-alim-note", "oct. à nov. · en pause depuis novembre"],
            ],
        )


class ListRowNowrapCssTest(unittest.TestCase):
    """Tables keep one line; in a list, what is on the right never wraps (its text may, see `07-list.css`)."""

    def test_recent_expenses_table_never_wraps_desktop_or_phone(self) -> None:
        css = POLISH_CSS.read_text(encoding="utf-8")
        self.assertRegex(
            css,
            r"table\.t-reports :is\(th, td\)\s*\{[^}]*white-space:\s*nowrap;",
        )
        self.assertRegex(
            css,
            r"table\.t-reports td > :is\(\.t-tx, \.pastille-t\)\s*\{[^}]*"
            r"text-overflow:\s*ellipsis;[^}]*white-space:\s*nowrap;",
        )
        self.assertNotRegex(css, r"\.t-reports td\.p\s*\{[^}]*white-space:\s*normal")

    def test_shared_tables_and_lists_keep_single_line_rows(self) -> None:
        ranketta = RANKETTA_CSS.read_text(encoding="utf-8")
        self.assertRegex(ranketta, r"body\.rk table\.t td\s*\{[^}]*white-space:\s*nowrap;")
        rows = LIST_CSS.read_text(encoding="utf-8")
        self.assertRegex(rows, r"body\.rk \.rk-li-dr\s*\{[^}]*flex-wrap:\s*nowrap;")

    def test_budget_lists_and_alimentation_do_not_wrap(self) -> None:
        budget = BUDGET_CSS.read_text(encoding="utf-8")
        self.assertNotRegex(budget, r"body\.rk \.mvb-sous > span\s*\{[^}]*white-space:\s*normal;")

        verre = VERRE_CSS.read_text(encoding="utf-8")
        self.assertRegex(verre, r":root body\.rk \.rk-alim \.rk-alim-sub\s*\{[^}]*flex-wrap:\s*nowrap;")
        self.assertRegex(
            verre,
            r":root body\.rk \.rk-alim \.rk-alim-note\s*\{[^}]*text-overflow:\s*ellipsis;[^}]*white-space:\s*nowrap;",
        )

    def test_home_agenda_tasks_and_groceries_lists_do_not_wrap(self) -> None:
        home = HOME_CSS.read_text(encoding="utf-8")
        self.assertRegex(home, r"body\.rk \.jour-agenda \.sem-jour \.pt b\s*\{[^}]*white-space:\s*nowrap;")
        self.assertRegex(home, r"body\.rk \.jour-agenda \.sem-jour \.pt span\s*\{[^}]*white-space:\s*nowrap;")
        self.assertRegex(home, r"body\.rk \.afaire li > \.c b\s*\{[^}]*white-space:\s*nowrap;")

        components = COMPONENTS_CSS.read_text(encoding="utf-8")
        self.assertRegex(components, r"\.liste-item \.n\s*\{[^}]*white-space:\s*nowrap;")


if __name__ == "__main__":
    unittest.main()
