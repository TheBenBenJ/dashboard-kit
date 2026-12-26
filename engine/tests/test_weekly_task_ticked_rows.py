#!/usr/bin/env python3
"""A ticked weekly task stays in the « Tâches » card, under « Traitées ».

A recurring task (« ménage », every week) once vanished when ticked. Runs `navBuildWeeklyTasks` and `navTaskToggle` from
`src/js/core/03-nav.js` in node with a tiny DOM stand-in: every task keeps its row, ticked or not, one-off or recurring.
Offline: reads the sources only.

python3 -I tests/test_weekly_task_ticked_rows.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAV_JS = ROOT / "src" / "js" / "core" / "03-nav.js"
FUNCTIONS = ("navBuildWeeklyTasks", "navTaskToggle")

STUB = """
function node(tag, cls, text) {
  return { tag, className: cls || '', textContent: text || '', children: [], classList: { toggle() {} },
    removed: false, appendChild(c) { this.children.push(c); return c; }, remove() { this.removed = true; } };
}
const el = (tag, cls, text) => node(tag, cls, text);
const storage = { 'perso:tache:2026-W51:menage': '1' };
const readStorage = (key) => storage[key] || null;
const writeStorage = (key, value) => { storage[key] = value; };
const SYNC_ENABLED = false, NAV_TASKS_SHOWN = 4;
const navTaskRow = (tasks, task) => { const li = node('li'); li.cle = task.cle; return li; };
const rkSetupTaskList = () => () => {};
const navTasksUpdateCount = () => {};
const reminderTaskDrop = () => null;
const navTaskNote = () => {};
const navTaskSubtitle = () => '';
const navTaskSend = () => Promise.resolve({});
const week = { semaine: '2026-W51', libelle: 'Semaine', items: [
  { cle: 'menage', libelle: 'Ménage' },
  { cle: 'courses', libelle: 'Courses', fait: true },
  { cle: 'banque', libelle: 'Banque', ponctuelle: true, fait: true },
  { cle: 'linge', libelle: 'Linge' },
] };
"""


def _function_source(source: str, name: str) -> str:
    """The text of one top-level function, from its `function` line to its closing brace."""
    match = re.search(rf"^function {name}\(.*?^}}$", source, re.MULTILINE | re.DOTALL)
    if not match:
        raise AssertionError(f"{name} not found in {NAV_JS.name}")
    return match.group(0)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class WeeklyTaskTickedRowsTest(unittest.TestCase):
    """Ticked tasks keep their row in the card."""

    source = NAV_JS.read_text(encoding="utf-8")

    def _run(self, code: str) -> object:
        script = STUB + "\n".join(_function_source(self.source, name) for name in FUNCTIONS) + code
        output = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        return json.loads(output)

    def test_ticked_recurring_tasks_are_listed(self) -> None:
        rows = self._run(
            "const card = navBuildWeeklyTasks({ date: '2026-12-16' }, week);"
            "const list = card.children.find((c) => c.tag === 'ul');"
            "console.log(JSON.stringify(list.children.map((li) => li.cle)));"
        )
        self.assertEqual(rows, ["menage", "courses", "banque", "linge"])

    def test_ticking_a_recurring_task_keeps_its_row(self) -> None:
        removed = self._run(
            "const li = node('li'); const checkbox = { checked: true };"
            "navTaskToggle({ brief: { date: '2026-12-16' }, week, sortTasks: null },"
            " { task: week.items[3], li, checkbox, subtitleEl: node('em'), storageKey: 'k' });"
            "console.log(JSON.stringify(li.removed));"
        )
        self.assertFalse(removed)


if __name__ == "__main__":
    unittest.main()
