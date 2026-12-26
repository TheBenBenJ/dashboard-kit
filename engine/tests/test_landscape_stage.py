#!/usr/bin/env python3
"""A phone held sideways shows the first card of a section on the whole screen.

Offline: reads the stylesheet and runs `04g-stage.js` in Node with a made-up page.

python3 -I tests/test_landscape_stage.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STAGE_JS = ROOT / "src" / "js" / "core" / "04g-stage.js"
STAGE_CSS = ROOT / "src" / "css" / "blocks" / "94a-stage.css"

# A page of one section: a bar 140 px from the top, a hidden card, then the first card at 197 px.
PAGE = """
const frames = [];
const requestAnimationFrame = (run) => frames.push(run);
const flush = () => { while (frames.length) frames.shift()(); };
const setTimeout = () => 1;
const clearTimeout = () => {};
const watchers = [];
class MutationObserver {
  constructor(run) { this.run = run; this.live = false; watchers.push(this); }
  observe() { this.live = true; }
  disconnect() { this.live = false; }
}
const listeners = {};
let turned = null;
const query = { matches: false, addEventListener: (_name, run) => { turned = run; } };
const window = {
  scrollY: 0, innerWidth: 430, innerHeight: 932,
  matchMedia: () => query,
  scrollTo: (_x, y) => { window.scrollY = y; },
  addEventListener: (name, run) => { (listeners[name] ||= new Set()).add(run); },
  removeEventListener: (name, run) => { listeners[name]?.delete(run); },
};
const fire = (name) => [...(listeners[name] || [])].forEach((run) => run());
const box = (top, isShown) => ({
  getClientRects: () => (isShown ? [1] : []),
  getBoundingClientRect: () => ({ top: page.top + top - window.scrollY }),
});
const page = { top: 0 };
const card = box(197, true);
const hidden = Object.assign(box(0, false), { nextElementSibling: card });
const bar = Object.assign(box(140, true), { nextElementSibling: hidden });
const screen = { firstElementChild: bar, querySelectorAll: () => (page.hasBar === false ? [] : [bar]) };
const document = {
  activeElement: null,
  querySelector: (selector) => (selector.includes('journal') ? null : screen),
  getElementById: () => null,
};
const RK_NAV_GROUPS = [{ ids: ['budget', 'finances'] }];
const briefs = [{ themes: [{ id: 'budget' }, { id: 'finances' }, { id: 'tickets' }] }];
const dayIndex = 0;
let themeIndex = 0;
const lay = (isFlat) => {
  query.matches = isFlat;
  [window.innerWidth, window.innerHeight] = isFlat ? [932, 430] : [430, 932];
  turned();
  flush();
};
const read = (y) => { window.scrollY = y; fire('scroll'); };
const out = {};
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class StageScrollTest(unittest.TestCase):
    """Where a screen starts, upright and sideways."""

    def _run(self, scenario: str) -> dict[str, object]:
        script = PAGE + STAGE_JS.read_text(encoding="utf-8") + scenario + "\nconsole.log(JSON.stringify(out));"
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_an_upright_phone_and_a_desktop_start_at_the_top(self) -> None:
        out = self._run("window.scrollY = 500; rkShowScreenTop(); out.y = window.scrollY; out.held = watchers.length;")
        self.assertEqual(out, {"y": 0, "held": 0})

    def test_sideways_a_section_opens_on_its_first_visible_card(self) -> None:
        out = self._run("query.matches = true; rkShowScreenTop(); out.y = window.scrollY;")
        self.assertEqual(out["y"], 197 - 14)

    def test_an_admin_screen_has_no_stage(self) -> None:
        out = self._run("query.matches = true; themeIndex = 2; rkShowScreenTop(); out.y = window.scrollY;")
        self.assertEqual(out["y"], 0)

    def test_the_card_stays_in_place_until_the_page_is_touched(self) -> None:
        out = self._run(
            """
query.matches = true; rkShowScreenTop();
page.top = 60; watchers[0].run(); flush(); out.grown = window.scrollY;
fire('pointerdown'); out.live = watchers[0].live;
"""
        )
        self.assertEqual(out, {"grown": 197 + 60 - 14, "live": False})

    def test_turning_the_phone_lands_on_the_card_then_goes_back_to_the_line_read(self) -> None:
        out = self._run(
            """
rkBindStage(); rkBindStage(); out.scrollListeners = listeners.scroll.size;
read(640); lay(true); out.flat = window.scrollY; fire('scroll');
lay(false); out.upright = window.scrollY;
read(640); lay(true); themeIndex = 1; lay(false); out.otherSection = window.scrollY;
"""
        )
        self.assertEqual(out, {"scrollListeners": 1, "flat": 183, "upright": 640, "otherSection": 0})

    def test_turning_the_phone_while_typing_moves_nothing(self) -> None:
        out = self._run(
            """
rkBindStage(); read(640); document.activeElement = { matches: () => true };
lay(true); out.y = window.scrollY;
"""
        )
        self.assertEqual(out["y"], 640)


class StageStylesTest(unittest.TestCase):
    """The stage never reaches a desktop nor an upright phone."""

    def setUp(self) -> None:
        self.css = re.sub(r"/\*.*?\*/", "", STAGE_CSS.read_text(encoding="utf-8"), flags=re.S)

    def test_every_rule_waits_for_a_phone_held_sideways(self) -> None:
        openings = re.findall(r"^\S[^\n]*\{", self.css, re.M)
        self.assertGreater(len(openings), 1)
        for opening in openings:
            self.assertTrue(opening.startswith("@media (orientation: landscape) and (max-height: 500px)"), opening)

    def test_the_script_watches_the_same_screen(self) -> None:
        self.assertIn("'(orientation: landscape) and (max-height: 500px)'", STAGE_JS.read_text(encoding="utf-8"))

    def test_the_camera_of_the_phone_never_covers_the_menu(self) -> None:
        self.assertIn("env(safe-area-inset-left, 0px)", self.css)
        self.assertIn("env(safe-area-inset-right, 0px)", self.css)

    def test_it_adds_no_important(self) -> None:
        self.assertNotIn("!important", self.css)


class StageWiringTest(unittest.TestCase):
    """Changing screen goes through the stage: a raw jump to 0 would show the header again."""

    def test_sections_open_through_the_stage(self) -> None:
        source = (ROOT / "src/js/blocks/05-home-control.js").read_text(encoding="utf-8")
        body = source[source.index("function goToTheme(") :]
        body = body[: body.index("\n}\n")]
        self.assertIn("rkShowScreenTop();", body)
        self.assertNotIn("scrollTo(0, 0)", body)

    def test_the_page_binds_the_stage(self) -> None:
        self.assertIn("rkBindStage();", (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
