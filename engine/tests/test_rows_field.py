"""The list of a settings sheet (`src/js/core/05b-rows-field.js`): things added, changed, removed. Offline, in node."""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIELD_JS = ROOT / "src" / "js" / "core" / "05b-rows-field.js"

PAGE_JS = """
class Node {
  constructor() { this.children = []; }
  appendChild(child) { child.parent = this; this.children.push(child); return child; }
  insertBefore(child, before) {
    child.parent = this;
    this.children.splice(this.children.indexOf(before), 0, child);
  }
  remove() { this.parent.children.splice(this.parent.children.indexOf(this), 1); }
  querySelector() { return { focus() {} }; }
}
const el = () => new Node();
const rkButton = (label, { onClick }) => Object.assign(new Node(), { label, onClick });
const rkBuildContextField = (column, value) => {
  const row = Object.assign(new Node(), { typed: value ?? null });
  return { row, key: column.cle, read: () => row.typed };
};
"""


class RowsFieldTest(unittest.TestCase):
    """What the sheet sends back."""

    def test_positions_follow_what_was_stored(self) -> None:
        code = """
const field = { ajout: 'Ajouter', colonnes: [{ cle: 'nom' }, { cle: 'valeur' }] };
const { node, read } = rkBuildRowsField(field, [
  { _ligne: 0, nom: 'A', valeur: 1 }, { _ligne: 1, nom: 'B', valeur: null },
]);
const add = node.children.at(-1);
const [first] = node.children;
first.children.at(-1).onClick();
add.onClick();
node.children.at(-2).children[0].typed = 'C';
console.log(JSON.stringify({ rows: read(), last: node.children.at(-1).label }));
"""
        script = PAGE_JS + FIELD_JS.read_text(encoding="utf-8") + code
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True, timeout=30)
        out = json.loads(done.stdout)
        self.assertEqual(out["last"], "Ajouter")
        self.assertEqual(
            out["rows"], [{"_ligne": 1, "nom": "B", "valeur": None}, {"_ligne": None, "nom": "C", "valeur": None}]
        )


if __name__ == "__main__":
    unittest.main()
