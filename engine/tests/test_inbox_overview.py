#!/usr/bin/env python3
"""Layout of « À traiter » (`src/js/blocks/01a1-inbox-overview.js`): one card per urgency, no row lost.

python3 -I tests/test_inbox_overview.py
"""

from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const priorities = JSON.parse(process.argv[1]);
const classes = names => { const set = new Set(names); return { add: (...more) => more.forEach(name => set.add(name)),
  contains: name => set.has(name), all: () => [...set] }; };
const node = (tag, name, text) => ({ children: [], textContent: text, hidden: false, classList: classes([]),
  appendChild(item) { this.children.push(item); } });
let badges = priorities.length;
const rows = priorities.map((priority, index) => ({ id: index, dataset: { priority }, hidden: false,
  classList: classes([]), querySelector: () => ({ remove: () => { badges -= 1; } }) }));
let shown = null;
const listeners = [];
const wrapper = { querySelectorAll: () => rows, replaceChildren: row => { shown = row; } };
const ctx = { el: node, document: { addEventListener: (name, listener) => listeners.push(listener) },
  rkCard: ({ title, count, content }) => ({ title, count, rows: content.children[0].children }),
  rkSetCardCount: (card, count) => { card.count = count; },
  pacingRow: (cards, variant) => ({ cards, variant }) };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/blocks/01a1-inbox-overview.js', 'utf8'), ctx);
ctx.inboxOverview({ querySelector: () => wrapper });
const counts = () => shown.cards.map(card => card.count);
const result = { shown: !!shown, badges };
if (shown) {
  result.variant = shown.variant || null;
  result.cards = shown.cards.map(card => [card.title, card.rows.map(row => row.id)]);
  result.before = counts();
  rows[0].classList.add('fait');
  listeners.forEach(listener => listener());
  result.after = counts();
}
console.log(JSON.stringify(result));
"""


def _layout(priorities: list[str]) -> dict[str, Any]:
    done = subprocess.run(
        ["node", "-e", HARNESS, json.dumps(priorities)], cwd=ROOT, check=True, capture_output=True, text=True
    )
    return json.loads(done.stdout)


class InboxOverviewTest(unittest.TestCase):
    """One column per urgency."""

    def test_each_row_goes_to_the_card_of_its_urgency(self) -> None:
        page = _layout(["haute", "moyenne", "basse", "moyenne"])
        self.assertEqual(page["cards"], [["Aujourd’hui", [0]], ["Cette semaine", [1, 3]], ["Pour info", [2]]])
        self.assertEqual(page["variant"], "trio")
        self.assertEqual(page["badges"], 0)

    def test_an_unknown_priority_is_kept_and_an_empty_urgency_has_no_card(self) -> None:
        page = _layout(["haute", ""])
        self.assertEqual(page["cards"], [["Aujourd’hui", [0]], ["Pour info", [1]]])
        self.assertIsNone(page["variant"])

    def test_the_count_follows_what_is_done(self) -> None:
        page = _layout(["haute", "moyenne", "moyenne"])
        self.assertEqual(page["before"], [1, 2])
        self.assertEqual(page["after"], [0, 2])

    def test_nothing_to_do_keeps_the_single_card(self) -> None:
        self.assertFalse(_layout([])["shown"])

    def test_the_urgencies_are_those_of_the_items(self) -> None:
        source = (ROOT / "src/js/blocks/01a-items-agenda.js").read_text(encoding="utf-8")
        overview = (ROOT / "src/js/blocks/01a1-inbox-overview.js").read_text(encoding="utf-8")
        labels = re.search(r"ITEMS_PRIORITY_LABELS = \{(.*?)\}", source)
        assert labels is not None
        self.assertEqual(re.findall(r"(\w+):", labels.group(1)), re.findall(r"priority: '(\w+)'", overview))


if __name__ == "__main__":
    unittest.main()
