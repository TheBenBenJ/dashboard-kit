#!/usr/bin/env python3
"""Tabs that open when the finger lifts (src/js/core/04i-lift-tap.js), in the phone bar and in the strip of tabs.

« Des fois je suis obligé de cliquer deux fois sur un onglet pour qu'il s'affiche »: iOS drops the click of a tap when a
button or a link appears on the screen while the finger is down.

python3 -I tests/test_lift_tap.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIFT_JS = (ROOT / "src/js/core/04i-lift-tap.js").read_text(encoding="utf-8")
BUBBLE_JS = (ROOT / "src/js/core/04e-tab-bubble.js").read_text(encoding="utf-8")
LENS_JS = (ROOT / "src/js/core/04d-glass-lens.js").read_text(encoding="utf-8")
SHELL_JS = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")

# a row of two buttons, 100 px wide each, that calls its listeners in the order of a browser: capture first
PAGE = """
const opened = [];
class Row {
  constructor() {
    this.listeners = []; this.bubble = { style: { setProperty() {} } };
    const names = new Set();
    const all = (action) => (...given) => given.forEach((name) => names[action](name));
    this.classList = { add: all('add'), remove: all('delete') };
  }
  addEventListener(name, action, capture = false) { this.listeners.push({ name, action, capture: capture === true }); }
  appendChild(child) { return child; }
  setPointerCapture() {}
  querySelector(selector) {
    if (selector === '.rk-tb-bubble') return this.bubble;
    if (selector.includes('aria-current')) return buttons.find((button) => button.current) || null;
    return null;
  }
  querySelectorAll() { return buttons; }
}
const row = new Row();
const send = (name, target, more) => {
  let stopped = false;
  const event = { target, isPrimary: true, pointerType: 'touch', pointerId: 1, clientX: 0, clientY: 20, isTrusted: true,
    detail: name === 'click' ? 1 : 0, timeStamp: performance.now(), preventDefault() {},
    stopImmediatePropagation() { stopped = true; }, ...more };
  const waiting = row.listeners.filter((one) => one.name === name);
  for (const one of [...waiting.filter((w) => w.capture), ...waiting.filter((w) => !w.capture)])
    if (!stopped) one.action(event);
  if (name === 'click' && !stopped) target.onclick();
};
const makeButton = (name, left) => {
  const button = { closest: () => button, current: false, classList: { toggle() {} },
    getAttribute: () => (button.current ? 'page' : null), onclick: () => opened.push(name),
    getBoundingClientRect: () => ({ left, right: left + 100, top: 0, bottom: 40 }) };
  button.click = () => send('click', button, { isTrusted: false, detail: 0 });
  return button;
};
const buttons = [makeButton('A', 0), makeButton('B', 100)];
const [a, b] = buttons;
const el = () => ({ hidden: false });
const down = (target, x, more) => send('pointerdown', target, { clientX: x, ...more });
const move = (target, x, more) => send('pointermove', target, { clientX: x, ...more });
const up = (target, x, more) => send('pointerup', target, { clientX: x, ...more });
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LiftTapTest(unittest.TestCase):
    """What a touch opens, with or without the click of the browser."""

    def _opened(self, bind: str, gestures: str) -> list[str]:
        """The buttons opened by `gestures` on a row bound by `bind`."""
        code = f"{PAGE}{LIFT_JS}{BUBBLE_JS}{bind}(row);{gestures}console.log(JSON.stringify(opened));"
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        return json.loads(result.stdout)

    def _both(self, gestures: str, expected: list[str]) -> None:
        for bind in ("rkOpenOnLift", "rkBuildTabBubble"):
            with self.subTest(row=bind):
                self.assertEqual(self._opened(bind, gestures), expected)

    def test_a_tap_opens_even_when_the_browser_sends_no_click(self) -> None:
        self._both("down(b, 150); up(b, 150);", ["B"])

    def test_the_click_that_follows_does_not_open_twice(self) -> None:
        self._both("down(b, 150); up(b, 150); send('click', b);", ["B"])

    def test_two_taps_open_twice(self) -> None:
        self._both("down(b, 150); up(b, 150); send('click', b); down(a, 50); up(a, 50); send('click', a);", ["B", "A"])

    def test_a_finger_that_slides_a_little_opens(self) -> None:
        self._both("down(b, 150); move(b, 152, { clientY: 38 }); up(b, 152, { clientY: 48 });", ["B"])

    def test_a_finger_that_leaves_the_row_opens_nothing(self) -> None:
        self._both("down(b, 150); up(b, 150, { clientY: -60 });", [])

    def test_a_scroll_opens_nothing(self) -> None:
        self._both("down(b, 150); send('pointercancel', b); up(b, 150);", [])

    def test_a_mouse_and_a_keyboard_keep_the_click(self) -> None:
        mouse = "{ pointerType: 'mouse' }"
        self._both(f"down(b, 150, {mouse}); up(b, 150, {mouse}); send('click', b);", ["B"])
        self._both("down(b, 150); up(b, 150); send('click', a, { detail: 0 });", ["B", "A"])

    def test_a_carried_bubble_opens_once_the_button_it_lies_on(self) -> None:
        drag = "down(a, 50); move(a, 80); move(a, 160); up(a, 160); send('click', a);"
        self.assertEqual(self._opened("rkBuildTabBubble", drag), ["B"])
        self.assertEqual(self._opened("rkBuildTabBubble", "b.current = true;" + drag), [])


class LiftWiringTest(unittest.TestCase):
    """The strip of tabs is kept by the page; the glass stays still during a tap."""

    def test_the_strip_is_bound_once_when_it_is_created(self) -> None:
        created = re.search(r"tabs = el\('div', 'rk-onglets'\);.*?\n  \}", SHELL_JS, re.S)
        self.assertIsNotNone(created)
        self.assertIn("rkOpenOnLift(tabs);", created.group(0))
        self.assertEqual(SHELL_JS.count("rkOpenOnLift("), 1)

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_no_copy_is_put_in_place_during_a_tap(self) -> None:
        """A tap 300 ms after a scroll met 68 links and buttons of the copies: iOS dropped its click."""
        code = "".join(re.findall(r"^const LENS_(?:TAP|CLICK|TURN)_MS = .*;\n", LENS_JS, re.M))
        for name in ("lensWatchTaps", "lensWork"):
            code += re.search(rf"^function {name}\(.*?^}}\n", LENS_JS, re.S | re.M).group(0)
        code += """
let lensTapUntil = 0, now = 1000, done = 0, frames = [];
const performance = { now: () => now }, heard = {};
const window = { addEventListener: (name, action) => (heard[name] = action) };
const requestAnimationFrame = (action) => frames.push(action), lensPlace = () => {};
const run = (ms) => {
  for (const end = now + ms; now < end; now += 16) frames.splice(0).forEach((action) => action());
};
const glassLens = { steps: Array.from({ length: 200 }, () => () => { done += 1; now += 7; }) };
lensWatchTaps(); lensWork(glassLens); run(100);
const seen = [done > 0];
heard.pointerdown(); let before = done; run(120); heard.pointerup(); run(380); seen.push(done === before);
run(200); seen.push(done > before);
heard.pointerdown(); run(100); before = done; heard.pointercancel(); run(100); seen.push(done > before);
heard.pointerdown(); before = done; run(1700); seen.push(done > before);
console.log(JSON.stringify(seen));"""
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(json.loads(result.stdout), [True] * 5)


if __name__ == "__main__":
    unittest.main()
