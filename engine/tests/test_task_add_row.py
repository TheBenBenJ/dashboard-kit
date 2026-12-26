#!/usr/bin/env python3
"""The « + Nouvelle tâche » row of the « Tâches » card.

The form is hidden at first, and stands as a row of the list rather than a button in the header. Runs the row's
functions (`03-nav.js`) and the list's order (`05-home-control.js`) in node with a tiny DOM stand-in: the options start
hidden, entering the field shows them, Escape or leaving the field empty hides them, and sorting never moves the row (a
moved field loses the focus). Offline: reads the sources.

python3 -I tests/test_task_add_row.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {
    ROOT / "src" / "js" / "core" / "03-nav.js": ("navTaskAddRow", "navTaskAddBindOpening"),
    ROOT / "src" / "js" / "blocks" / "05-home-control.js": ("tasksRows", "tasksIsDone", "tasksOrder"),
}

STUB = """
const TASKS_ADD_ROW_CLASS = 'tache-nouvelle';
const NAV_TASK_MAX_CHARS = 120;
let moves = [];
function el(tag, cls, text) {
  const listeners = {};
  return { tag, className: cls || '', textContent: text || '', children: [], dataset: {}, value: '', hidden: false,
    classList: { contains(c) { return (cls || '').split(' ').includes(c); } },
    setAttribute() {}, addEventListener(type, fn) { listeners[type] = fn; },
    fire(type, event) { listeners[type](event); },
    appendChild(c) { this.children.push(c); return c; },
    insertBefore(c, before) {
      moves.push(c);
      this.children = this.children.filter((child) => child !== c);
      this.children.splice(before ? this.children.indexOf(before) : this.children.length, 0, c);
    },
    contains(n) { return n === this || this.children.some((c) => c.contains(n)); },
    focus() { if (this.onfocus) this.onfocus(); }, blur() { this.blurred = true; } };
}
const documentListeners = {};
const document = {
  addEventListener(type, fn) { documentListeners[type] = fn; },
  removeEventListener(type, fn) { if (documentListeners[type] === fn) delete documentListeners[type]; },
};
let chooseFrequency = null;
const rkMiniSegments = (items, value, onChange) => { chooseFrequency = onChange; return el('div', 'rk-seg'); };
const rkButton = (label, options) => Object.assign(el('button', 'rk-btn', label), { options });
let submitted = null;
const navTaskSubmit = (tasks, form) => { submitted = form.recurring.checked; };
const readStorage = () => null;
const row = navTaskAddRow({});
const form = row.children[0];
const [sign, input, options] = form.children;
const outside = el('p');
const print = (value) => console.log(JSON.stringify(value));
"""


def _function_source(path: Path, name: str) -> str:
    """The text of one top-level function, from its `function` line to its closing brace."""
    match = re.search(rf"^function {name}\(.*?^}}$", path.read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL)
    if not match:
        raise AssertionError(f"{name} not found in {path.name}")
    return match.group(0)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class TaskAddRowTest(unittest.TestCase):
    """The add row opens, closes and keeps its place."""

    def _run(self, code: str) -> object:
        functions = "\n".join(_function_source(path, name) for path, names in SOURCES.items() for name in names)
        script = functions + STUB + code
        output = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        return json.loads(output)

    def test_options_start_hidden(self) -> None:
        self.assertTrue(self._run("print(options.hidden);"))

    def test_a_click_on_the_row_opens_it(self) -> None:
        self.assertFalse(self._run("row.onclick({ target: sign }); print(options.hidden);"))

    def test_escape_clears_and_closes(self) -> None:
        state = self._run(
            "input.focus(); input.value = 'Courses'; row.fire('keydown', { key: 'Escape' });"
            "print([options.hidden, input.value, input.blurred, Object.keys(documentListeners).length]);"
        )
        self.assertEqual(state, [True, "", True, 0])

    def test_a_click_elsewhere_closes_only_an_empty_row(self) -> None:
        state = self._run(
            "input.focus(); input.value = 'Courses'; documentListeners.pointerdown({ target: outside });"
            "const typed = options.hidden; input.value = ' '; documentListeners.pointerdown({ target: options });"
            "const inside = options.hidden; documentListeners.pointerdown({ target: outside });"
            "print([typed, inside, options.hidden]);"
        )
        self.assertEqual(state, [False, False, True])

    def test_the_chosen_frequency_is_submitted(self) -> None:
        self.assertEqual(
            self._run(
                "form.onsubmit({}); const first = submitted; chooseFrequency('oui'); form.onsubmit({});"
                "print([first, submitted]);"
            ),
            [False, True],
        )

    def test_sorting_keeps_the_row_between_open_and_handled_tasks(self) -> None:
        state = self._run(
            "const ul = el('ul');"
            "const task = (key, cls) => { const li = el('li', cls); li.dataset.tri = key; return li; };"
            "[task('done', 'fait'), task('open'), row, task('added')].forEach((li) => ul.appendChild(li));"
            "tasksOrder({ ul, storageKey: 'k', foldRow: null, doneGroup: null });"
            "print([ul.children.map((li) => li.dataset.tri || li.className), moves.includes(row)]);"
        )
        self.assertEqual(state, [["open", "added", "tache-nouvelle", "rk-faites", "done"], False])


if __name__ == "__main__":
    unittest.main()
