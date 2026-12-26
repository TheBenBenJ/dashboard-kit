#!/usr/bin/env python3
"""Layout of Courses (`src/js/blocks/01f1-groceries-overview.js`): one place per fact, nothing lost.

python3 -I tests/test_grocery_overview.py
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const { types, figures } = JSON.parse(process.argv[1]);
const node = (tag, name, text) => ({ tag, name, text, children: [],
  append(...items) { this.children.push(...items); }, appendChild(item) { this.children.push(item); } });
const skies = [], left = new Set([...types, 'kpis']);
let page = null;
const wrapper = type => ({ dataset: { type }, remove: () => left.delete(type),
  querySelector: () => (type === 'kpis' ? null
    : { type, classList: { add: name => skies.push(type + ':' + name) } }) });
const wrappers = [...types, 'kpis'].map(wrapper);
const section = { querySelectorAll: () => wrappers, prepend: item => { page = item; },
  querySelector: () => wrappers[wrappers.length - 1] };
const ctx = { el: node, rkKpiBandItems: items => items,
  rkKpiBanner: items => ({ labels: items.map(item => item.libelle) }),
  overviewPart: (title, rows) => { const present = rows.filter(Boolean);
    return present.length ? [{ text: title, children: [] }, ...present] : []; },
  pacingRow: cards => { const present = cards.filter(Boolean);
    return present.length ? { cards: present.map(card => card.type) } : null; } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/blocks/01f1-groceries-overview.js', 'utf8'), ctx);
ctx.groceryOverview(section, { id: 'courses',
  blocs: [{ type: 'kpis', items: figures.map(libelle => ({ libelle })) }] });
const rows = page.children.map(row => row.cards || (row.children[0] || {}).labels || row.text);
console.log(JSON.stringify({ rows, skies, left: [...left] }));
"""

CARDS = ["analyse", "drive_carrefour", "jalons", "repas", "barres", "liste"]
FIGURES = ["Dernier Drive", "Repas le moins cher"]


def _layout(types: list[str], figures: list[str]) -> dict[str, list]:
    done = subprocess.run(
        ["node", "-e", HARNESS, json.dumps({"types": types, "figures": figures})],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(done.stdout)


class GroceryOverviewTest(unittest.TestCase):
    """Reading, orders, meals."""

    def test_full_page_order_without_repeated_figures(self) -> None:
        page = _layout(CARDS, FIGURES)
        self.assertEqual(
            page["rows"],
            [
                ["analyse"],
                "Tes commandes",
                ["drive_carrefour"],
                ["liste", "jalons"],
                "Tes repas",
                ["repas", "barres"],
            ],
        )
        self.assertEqual(page["skies"], ["liste:rk-sky-garden", "repas:rk-sky-table"])
        self.assertEqual(page["left"], [])

    def test_a_figure_shows_when_its_card_is_missing_or_unknown(self) -> None:
        rows = _layout(["analyse", "jalons", "repas"], [*FIGURES, "Uber Eats"])["rows"]
        self.assertEqual(
            rows,
            [["analyse"], "Tes commandes", ["jalons"], "Tes repas", ["repas"], [*FIGURES, "Uber Eats"]],
        )
        self.assertEqual(_layout(CARDS, [*FIGURES, "Uber Eats"])["rows"][-1], ["Uber Eats"])

    def test_an_unknown_block_stays_on_the_page(self) -> None:
        self.assertEqual(_layout([*CARDS, "promotions"], [])["left"], ["promotions"])

    def test_figure_labels_are_the_ones_python_writes(self) -> None:
        source = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "build/groceries").glob("*.py"))
        for label in FIGURES:
            self.assertIn(f'label="{label}"', source)


if __name__ == "__main__":
    unittest.main()
