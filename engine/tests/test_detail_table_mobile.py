#!/usr/bin/env python3
"""A 3-column detail table ([label, numeric value, source]) stacks its source on phone.

Seen on Patrimoine -> « Détail des actifs et de la dette » on a phone. With `white-space: nowrap` on every cell under
860 px, the long first column pushed the « Valeur » column completely off screen. `tableBuildHead` now tags `[text, num,
text]` tables with `t-detail`, and `89-polish.css` lays each row out as a 2-column grid (label + right-aligned value,
source below) under 860 px with no horizontal scrolling. Offline: reads JS/CSS sources and tests `tableBuildHead` in
Node when available.

python3 -I tests/test_detail_table_mobile.py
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
POLISH_CSS = ROOT / "src" / "css" / "blocks" / "89-polish.css"


def _run_table_build_head(block: dict) -> list[str]:
    """Run the real `tableBuildHead` in Node with a tiny DOM stub and return the table's classes."""
    script = f"""
const fs = require('fs');
const src = fs.readFileSync({json.dumps(str(TABLES_JS))}, 'utf8');
const m = src.match(/function tableBuildHead\\([\\s\\S]*?\\n\\}}/);
if (!m) throw new Error('tableBuildHead not found');
function el(tag, cls, text) {{
  const classes = new Set((cls || '').split(/\\s+/).filter(Boolean));
  return {{
    tag,
    text,
    children: [],
    classList: {{
      add: (c) => classes.add(c),
      list: () => [...classes],
    }},
    appendChild(child) {{ this.children.push(child); return child; }},
  }};
}}
const fn = new Function('el', m[0] + '; return tableBuildHead;')(el);
const table = el('table', 't');
fn({json.dumps(block)}, table);
process.stdout.write(JSON.stringify(table.classList.list()));
"""
    res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


class DetailTableMobileTest(unittest.TestCase):
    """3-column [label, numeric value, detail] tables get `t-detail` and stack cleanly on phone."""

    def test_detail_table_gets_class_and_others_do_not(self) -> None:
        if not shutil.which("node"):
            self.skipTest("node not installed")
        wealth = {
            "colonnes": [
                {"libelle": "Poste", "num": False},
                {"libelle": "Valeur", "num": True},
                {"libelle": "Source", "num": False},
            ]
        }
        self.assertIn("t-detail", _run_table_build_head(wealth))

        # 3 non-numeric columns (e.g. car insurance): not a label+value+source table
        insurance = {
            "colonnes": [
                {"libelle": "Garantie", "num": False},
                {"libelle": "Coût", "num": False},
                {"libelle": "Ce qu'elle fait", "num": False},
            ]
        }
        self.assertNotIn("t-detail", _run_table_build_head(insurance))

        # 4-column table or table with toggles/reports: untouched
        four_cols = {
            "colonnes": [
                {"libelle": "Banque", "num": False},
                {"libelle": "Compte", "num": False},
                {"libelle": "Type", "num": False},
                {"libelle": "Solde", "num": True},
            ]
        }
        self.assertNotIn("t-detail", _run_table_build_head(four_cols))
        self.assertNotIn("t-detail", _run_table_build_head({**wealth, "bascules": [{}]}))
        self.assertNotIn("t-detail", _run_table_build_head({**wealth, "reports": [{}]}))
        self.assertNotIn("t-detail", _run_table_build_head({**wealth, "titres": [0]}))

    def test_mobile_css_stacks_source_under_label_and_value(self) -> None:
        css = POLISH_CSS.read_text(encoding="utf-8")
        block = re.search(r"@media \(max-width: 860px\)\s*\{([\s\S]*?body\.rk table\.t\.t-detail[\s\S]*?)\n\}", css)
        self.assertIsNotNone(block, "missing @media (max-width: 860px) block for table.t.t-detail")
        rules = block.group(1)
        self.assertIn("grid-template-columns: minmax(0, 1fr) auto;", rules)
        self.assertIn("white-space: normal !important;", rules)
        self.assertIn("white-space: nowrap !important;", rules)
        self.assertIn("grid-column: 1 / -1;", rules)

    def test_mobile_table_highlight_is_one_rounded_surface_for_mouse_and_keyboard(self) -> None:
        polish = POLISH_CSS.read_text(encoding="utf-8")
        hover = (ROOT / "src/css/blocks/91-row-hover.css").read_text(encoding="utf-8")
        selector = r"table\.t\.t-detail tbody tr:is\(:hover, \.ouvrable:focus-visible\)"
        self.assertRegex(polish, selector + r"\s*\{\s*background: var\(--rk-cadre\)")
        self.assertRegex(polish, selector + r" td\s*\{\s*background: transparent !important")
        self.assertRegex(hover, selector + r"\s*\{\s*border-radius: var\(--r-sm\)")

    def test_focused_table_cells_keep_the_same_rounding_as_hover(self) -> None:
        hover = (ROOT / "src/css/blocks/91-row-hover.css").read_text(encoding="utf-8")
        for edge in ("first-child", "last-child"):
            with self.subTest(edge=edge):
                self.assertRegex(hover, rf"tr:where\(:hover, \.ouvrable:focus-visible\) td:{edge}")


if __name__ == "__main__":
    unittest.main()
