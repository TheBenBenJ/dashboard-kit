#!/usr/bin/env python3
"""Offline tests, run by node, of the rules behind moving a session or a reminder to another day.

python3 -I tests/test_day_drag_js.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

JS = Path(__file__).resolve().parent.parent / "src/js"
CSS = JS.parent / "css/core/09-day-drag.css"
SOURCES = ("core/04f-day-drag.js", "blocks/02g-reminder-days.js", "blocks/03d3-program-planning.js")
STUBS = """
const SYNC_ENABLED = true;
const stored = {};
const readStorage = (key) => stored[key] ?? null;
const rkShortDate = (date) => date;
const rkShortDateFromInstant = (day) => day.toISOString();
const window = {}; const document = { addEventListener() {} };
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class DayDragRulesTests(unittest.TestCase):
    """What can move, and where to."""

    def run_js(self, expression: str) -> Any:
        """The value of an expression evaluated after the sources."""
        code = STUBS + "\n".join((JS / name).read_text(encoding="utf-8") for name in SOURCES)
        viz = (JS / "core/05-viz.js").read_text(encoding="utf-8")
        code += "\nfunction rkSportIcon" + viz.split("\nfunction rkSportIcon", 1)[1].split("\n}\n", 1)[0] + "\n}"
        code += f"\nconsole.log(JSON.stringify({expression}));"
        done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_a_session_goes_to_a_free_day_from_today_on(self) -> None:
        week = "[{passe:true},{auj:true},{seance:'Push'},{seance:'EF',fait:true},{seance:'Foot',agenda:true},{}]"
        disabled = self.run_js(f"programDayTargets({{week:{week}}}).map((day) => day.disabled)")
        self.assertEqual(disabled, [True, False, True, True, True, False])
        self.assertEqual(self.run_js(f"{week}.map(programDayMovable)"), [False, False, True, False, False, False])

    def test_a_moved_task_leaves_this_weeks_card_when_it_goes_to_next_week(self) -> None:
        brief = """(() => {
          const task = { cle: 't-1', libelle: 'Courses', echeance: '2026-12-25', liste: ['Lait'] };
          const brief = { date: '2026-12-24', taches_semaine: { items: [task] },
            semaine: { jours: [
              { date: '2026-12-25', marques: [{ tache: task }] }, { date: '2026-12-28', marques: [] }] } };
          reminderSetDay(brief, task, '2026-12-28');
          const details = brief.semaine.jours.map((day) => day.marques.map((mark) => mark.detail));
          return [brief.taches_semaine.items.length, ...details];
        })()"""
        self.assertEqual(self.run_js(brief), [0, [], ["1 produit"]])

    def test_a_postponed_reminder_comes_back_on_its_day(self) -> None:
        call = """['2026-12-24', '2026-12-26'].map((date) => {
          stored['perso:report:Plein'] = '2026-12-26';
          return reminderIsPostponed({ date, themes: [] }, { titre: 'Plein' });
        })"""
        self.assertEqual(self.run_js(call), ["2026-12-26", None])

    def test_a_jog_is_not_drawn_as_football(self) -> None:
        names = "['Footing', 'Football', 'Marche'].map((name) => rkSportIcon('cardio', name))"
        self.assertEqual(self.run_js(names), ["rk-course", "ballon", "rk-pas"])


class DayDragStyleTests(unittest.TestCase):
    """What only a real mouse or a real finger meets: events made by a script reach the page in every case."""

    def rule(self, selector: str) -> str:
        """The declarations of a rule of the drag's style sheet."""
        return CSS.read_text(encoding="utf-8").split(f"{selector} {{", 1)[1].split("}", 1)[0]

    def test_a_drop_on_a_free_day_reaches_the_page(self) -> None:
        self.assertIn("pointer-events: none;", self.rule("body.rk-tri-en-cours :disabled"))

    def test_a_long_press_does_not_select_the_text_in_safari(self) -> None:
        self.assertIn("-webkit-user-select: none;", self.rule("body.rk .rk-day-source"))


if __name__ == "__main__":
    unittest.main()
