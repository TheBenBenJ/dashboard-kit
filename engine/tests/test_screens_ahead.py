#!/usr/bin/env python3
"""The screens are built ahead while nobody touches the page (src/js/core/03a-screens.js).

The work ahead must never compete with a finger, never build a block twice, and stop when newer data replaces the page.

Offline: runs the module in Node with a small fake page and a clock moved by hand.

python3 -I tests/test_screens_ahead.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const built = [], decorated = [], listeners = {}, errors = [];
let clock = 100000, timer = null;
const slide = () => ({ dataset: {}, children: [], appendChild(child) { this.children.push(child); return child; },
  querySelector: () => null });
const theme = (id, ...blocs) => ({ id, blocs: blocs.map((name) => ({ type: name })) });
const brief = { themes: [{ id: 'accueil', accueil: true }, theme('budget', 'b1', 'b2'), theme('maison', 'm1'),
  theme('sante', 's1', 'note')] };
const slides = brief.themes.map(slide);
const ctx = { briefs: [brief], dayIndex: 0, Date: { now: () => clock }, WeakMap,
  console: { error: (error) => errors.push(error.message) },
  document: { hidden: false, querySelectorAll: () => slides },
  setTimeout: (run, delay) => { timer = { run, delay }; return 1; }, clearTimeout: () => { timer = null; },
  el: (tag, name, text) => ({ tag, name, text, style: {} }), renderHomeView: () => 'home', rkSmoothCharts: () => {},
  navBuildSlideBlock: (from, block) => { if (block.type === 'broken') throw new Error('broken');
    built.push(block.type); return block.type; },
  rkDecorateSlide: (target, entry) => decorated.push(entry.id) };
ctx.window = { addEventListener: (name, run) => { listeners[name] = run; } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/core/03a-screens.js', 'utf8'), ctx);
const tick = () => { const due = timer; timer = null; clock += due.delay; due.run(); };
const drain = () => { let count = 0; while (timer && count < 50) { tick(); count += 1; } return count; };
const done = (value) => console.log(JSON.stringify(value));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class ScreensAheadTests(unittest.TestCase):
    def _run(self, body: str) -> Any:
        done = subprocess.run(["node", "-e", HARNESS + body], cwd=ROOT, check=True, capture_output=True, text=True)
        return json.loads(done.stdout)

    def test_screens_with_their_data_in_the_page_are_built_block_by_block(self) -> None:
        built, decorated, first = self._run(
            "ctx.rkPrepareScreens(brief); tick(); const first = [...built]; drain(); done([built, decorated, first]);"
        )
        self.assertEqual(first, ["b1"], "one block per step, so that a tap is answered in between")
        self.assertEqual(built, ["b1", "b2", "s1"], "« maison » reads the server: it waits to be opened")
        self.assertEqual(decorated, ["budget", "sante"])

    def test_a_tap_finishes_the_screen_without_building_a_block_twice(self) -> None:
        built, decorated, hydrated = self._run(
            "ctx.rkPrepareScreens(brief); tick(); ctx.navHydrateSlide(brief, 1); ctx.navHydrateSlide(brief, 1);"
            "done([built, decorated, slides[1].dataset.hydrated]);"
        )
        self.assertEqual((built, decorated, hydrated), (["b1", "b2"], ["budget"], "1"))

    def test_nothing_is_built_under_a_finger_or_on_a_hidden_page(self) -> None:
        touched, hidden, later = self._run(
            "ctx.rkPrepareScreens(brief); clock += 1400; listeners.pointerdown(); clock -= 1400; tick();"
            "const touched = built.length; ctx.document.hidden = true; tick(); const hidden = built.length;"
            "ctx.document.hidden = false; tick(); done([touched, hidden, built.length]);"
        )
        self.assertEqual((touched, hidden, later), (0, 0, 1))

    def test_newer_data_stops_the_work_on_the_former_ones(self) -> None:
        self.assertEqual(
            self._run("ctx.rkPrepareScreens(brief); tick(); ctx.briefs = [{ themes: [] }]; drain(); done(built);"),
            ["b1"],
        )

    def test_a_block_that_fails_leaves_the_other_screens_built(self) -> None:
        built, errors = self._run(
            "brief.themes[1].blocs[0].type = 'broken'; ctx.rkPrepareScreens(brief); drain(); done([built, errors]);"
        )
        self.assertEqual((built, errors), (["s1"], ["broken"]))


if __name__ == "__main__":
    unittest.main()
