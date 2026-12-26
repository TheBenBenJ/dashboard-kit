#!/usr/bin/env python3
"""One list for the whole dashboard.

`rkListRow` builds every row, `02c-list.js` cuts a long list and opens it whole in a sheet, `07-list.css` alone sets the
base of a row: these tests refuse a row or a fold written by hand and a line between two rows.

python3 -I tests/test_one_list.py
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

LIST_JS = ROOT / "src/js/core/02c-list.js"
LIST_CSS = ROOT / "src/css/core/07-list.css"
COMPONENTS_JS = ROOT / "src/js/core/02-components.js"

HARNESS = """
const fs = require('fs'), vm = require('vm');
const el = (tag, name) => ({ tag, className: name || '', children: [],
  classList: { add(value) { this.added = value; } },
  appendChild(node) { this.children.push(node); return node; } });
const sheets = [];
const ctx = { el, rkListRow: row => row, rkOpenSheetModal: options => sheets.push(options) };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/core/02c-list.js', 'utf8'), ctx);
const short = (count, extra) => ctx.rkShortList({ items: Array.from({ length: count }, (_, index) => index),
  build: value => ({ title: value }), limit: 3, title: 'Titre', ...extra });
"""


def _run(code: str) -> Any:
    done = subprocess.run(["node", "-e", HARNESS + code], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(done.stdout)


def _found(folder: str, pattern: str, owner: Path) -> list[str]:
    """Every line of the sources that matches, the file that owns the component excepted."""
    return [
        f"{path.name}: {line.strip()}"
        for path in page_files(folder)
        if path != owner
        for line in path.read_text(encoding="utf-8").splitlines()
        if re.search(pattern, line)
    ]


class OneListTest(unittest.TestCase):
    """The builders, and what nothing else may do."""

    def test_a_list_is_cut_only_when_the_line_hides_more_than_one_row(self) -> None:
        counts = _run("console.log(JSON.stringify([3, 4, 5].map(count => short(count).children.length)));")
        self.assertEqual(counts, [3, 4, 4])

    def test_the_last_line_opens_the_whole_list(self) -> None:
        line, sheet = _run("""
const more = short(9).children.at(-1);
more.onOpen();
const area = el('div');
sheets[0].fill(area);
console.log(JSON.stringify([[more.title, more.className], [sheets[0].title, sheets[0].nested,
  area.children[0].children.map(row => row.title)]]));""")
        self.assertEqual(line, ["Tout voir", "rk-li-more"])
        self.assertEqual(sheet, ["Titre", True, list(range(9))])

    def test_the_same_content_comes_back_at_each_opening(self) -> None:
        same = _run("""
const content = el('div');
const [row] = ctx.rkMoreList({ label: 'Le détail', title: 'Titre', content }).children;
const inside = [0, 1].map(index => { row.onOpen(); const area = el('div'); sheets[index].fill(area);
  return area.children[0] === content; });
console.log(JSON.stringify(inside));""")
        self.assertEqual(same, [True, True])

    def test_no_row_is_built_by_hand(self) -> None:
        by_hand = r"""el\(\s*'\w+',\s*'(?:[^']* )?rk-li(?:-tx|-dr|-more)?(?: [^']*)?'"""
        self.assertEqual(_found("js", by_hand, COMPONENTS_JS), [], "use rkListRow, with an option for what differs")

    def test_nothing_unfolds_in_place(self) -> None:
        self.assertEqual(_found("js", r"'details'|<details|rk-pli\b|rk-plier", LIST_JS), [], "use rkMoreList")
        self.assertEqual(_found("js", r"""'(?:Voir les )?' \+ [\w.]+ \+ ' autres?'""", LIST_JS), [], "use rkShortList")

    def test_no_line_between_two_rows(self) -> None:
        self.assertEqual(_found("css", r"\.rk-li\b[^,{]*\+ [^,{]*\.rk-li\b", Path()), [])
        self.assertNotIn("border-top", LIST_CSS.read_text(encoding="utf-8"))

    def test_the_base_of_a_row_is_written_once(self) -> None:
        base = r"^\s*(?::root )?body\.rk (?:\.rk-liste (?:> )?)?\.rk-li(?:-tx|-dr|-tx > b|-tx > small|-chev)? \{"
        self.assertEqual(_found("css", base, LIST_CSS), [], "07-list.css is its only place")


if __name__ == "__main__":
    unittest.main()
