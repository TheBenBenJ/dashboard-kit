#!/usr/bin/env python3
"""One card for the whole dashboard.

`rkCard` (src/js/core/02b-card.js) builds every card and `94-card.css` alone places its title line: these tests refuse
a card written by hand and a screen that moves its title.

python3 -I tests/test_one_card.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

CARD_JS = ROOT / "src/js/core/02b-card.js"
CARD_CSS = ROOT / "src/css/blocks/94-card.css"
# headers that hold more than a title: the two-line chart, the store of the Drive, the live state of the workshop,
# the phone segments of Actu, the call button of the pharmacy
OWN_HEADERS = (".rk-ch-ent", "drive_carrefour", ".tk-office", ".nw-lists", ".tr-tel-btn")

HARNESS = """
const fs = require('fs'), vm = require('vm');
const el = (tag, name, text) => { const vars = {}; return { tag, className: name || '', textContent: text || '',
  children: [], dataset: {}, vars, hidden: false, style: { setProperty(key, value) { vars[key] = value; } },
  classList: { add() {}, contains: () => false },
  append(...nodes) { this.children.push(...nodes); },
  appendChild(node) { this.children.push(node); return node; },
  querySelector(selector) { const all = [this]; for (const node of all) all.push(...(node.children || []));
    return all.find(node => node.className.split(' ').includes(selector.slice(1))) || null; } }; };
const ctx = { el, createIcon: (name, cls) => ({ ...el('svg', cls), name }) };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/core/02b-card.js', 'utf8'), ctx);
const flat = node => [node.className, node.textContent, node.hidden, (node.children || []).map(flat)];
"""


def _run(code: str) -> Any:
    done = subprocess.run(["node", "-e", HARNESS + code], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(done.stdout)


def _sources(folder: str) -> list[Path]:
    return sorted(path for path in page_files(folder) if path not in (CARD_JS, CARD_CSS))


class OneCardTest(unittest.TestCase):
    """The builder, and what nothing else may do."""

    def test_the_title_line_keeps_one_order(self) -> None:
        card = _run("""
const card = ctx.rkCard({ part: 'prevoir', title: 'Titre', mark: 'livre', count: 3, side: 'par mois',
  content: el('ul', 'rk-liste') });
console.log(JSON.stringify([card.dataset.part, card.vars['--halo'], flat(card)[3]]));""")
        part, halo, (header, panel) = card
        self.assertEqual((part, halo), ("prevoir", "var(--rk-c-orange)"))
        names = [child[0] or child[1] for child in header[3]]
        self.assertEqual(names, ["rk-cadre-pic", "Titre", "rk-cadre-n", "rk-cadre-side"])
        self.assertEqual((panel[0], panel[3][0][0]), ("rk-contenu", "rk-liste"))

    def test_the_count_is_hidden_at_zero_and_can_change(self) -> None:
        shown = _run("""
const card = ctx.rkCard({ title: 'Titre', count: 0 });
const count = card.querySelector('.rk-cadre-n');
const before = [count.hidden, count.textContent];
ctx.rkSetCardCount(card, 2);
console.log(JSON.stringify([before, [count.hidden, count.textContent]]));""")
        self.assertEqual(shown, [[True, ""], [False, "2"]])

    def test_no_card_is_built_by_hand(self) -> None:
        by_hand = re.compile(r"""el\(\s*'\w+',\s*'(?:[^']* )?rk-cadre(?:-t|-n|-side|-sub)?(?: [^']*)?'""")
        found = [path.name for path in _sources("js") if by_hand.search(path.read_text(encoding="utf-8"))]
        self.assertEqual(found, [], "use rkCard, with an option for what differs")

    def test_no_screen_moves_the_title_of_its_cards(self) -> None:
        found = [
            f"{path.name}: {line.strip()}"
            for path in _sources("css")
            for line in path.read_text(encoding="utf-8").splitlines()
            if re.search(r"\.rk-cadre-t\b(?!\))", line) and not any(own in line for own in OWN_HEADERS)
        ]
        self.assertEqual(found, [], "the title line is placed by 94-card.css")


if __name__ == "__main__":
    unittest.main()
