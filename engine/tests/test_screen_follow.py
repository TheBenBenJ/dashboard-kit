#!/usr/bin/env python3
"""What is pinned stays on the real screen after the iOS keyboard (src/js/core/04j-screen-follow.js).

« La navbar qui se balade toujours », with an iPhone screenshot: the bar 327 px too high, the header out of sight, no
keyboard. The module runs in node against a small model of WebKit: where the page's viewport goes when the screen
scrolls (`LocalFrameView::computeLayoutViewportOrigin`), with a keyboard area that iOS has kept although the keyboard is
gone. Offline; the model is no iPhone.

python3 -I tests/test_screen_follow.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLLOW_JS = (ROOT / "src/js/core/04j-screen-follow.js").read_text(encoding="utf-8")
GLASS_CSS = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
SCREEN_PX = 812
KEYBOARD_PX = 327
"""Where the bottom of the pinned layer is on a real phone: 547 px, under a status bar of 62 px."""
SEEN_BOTTOM_PX = 485

IPHONE = """
const PAGE = 3000;
const listeners = {};
const on = (name, listener) => { (listeners[name] ||= []).push(listener); };
const emit = (name, target) => (listeners[name] || []).forEach((listener) => listener({target}));
let timers = [];
const setTimeout = (callback) => { timers.push(callback); return callback; };
const clearTimeout = (id) => { timers = timers.filter((callback) => callback !== id); };
const elapse = () => { const due = timers; timers = []; due.forEach((callback) => callback()); };

const field = {closest: () => field, matches: () => true};
const text = {closest: () => null, matches: () => false};
const pinned = {shift: 0, style: {setProperty(name, value) { pinned.shift = parseFloat(value); }}};
const classes = new Set();
const meta = {
  value: 'width=device-width, initial-scale=1, viewport-fit=cover',
  get content() { return this.value; },
  set content(value) { this.value = value; place(); },
};
const document = {
  activeElement: text, addEventListener: on, querySelector: () => meta, querySelectorAll: () => [pinned],
  body: {classList: {contains: (name) => classes.has(name),
    toggle: (name, add) => (add ? classes.add(name) : classes.delete(name))}},
};
const visualViewport = {offsetTop: 0, scale: 1, addEventListener: on};
const window = {visualViewport};

let kept = 0;       // the keyboard area iOS has in mind
let screenTop = 0;  // the top of the real screen, in the page
let viewportTop = 0;
function place() {
  const ignored = SUPPORTED && meta.value.includes('interactive-widget=overlays-content');
  const visible = SCREEN - (ignored ? 0 : kept);
  if (screenTop < viewportTop) viewportTop = screenTop;
  if (screenTop + visible > viewportTop + SCREEN) viewportTop = screenTop + visible - SCREEN;
  viewportTop = Math.min(Math.max(viewportTop, 0), PAGE - SCREEN);
  const offsetTop = screenTop - viewportTop;
  if (offsetTop === visualViewport.offsetTop) return;
  visualViewport.offsetTop = offsetTop;
  emit('scroll', text);
}
const scrollTo = (top) => { screenTop = top; place(); };
/** The bottom of the pinned layer on the real screen: SCREEN when it is in its place. */
const bottom = () => viewportTop + SCREEN + pinned.shift - screenTop;
"""


def _iphone(steps: str, *, supported: bool, follow: bool = True) -> list[object]:
    """What `steps` pushes into `seen`, on an iPhone that knows `interactive-widget` or not."""
    code = f"const SCREEN = {SCREEN_PX}, KEYBOARD = {KEYBOARD_PX}, SUPPORTED = {json.dumps(supported)};\n"
    code += IPHONE + FOLLOW_JS + ("rkKeepOnScreen(); elapse();\n" if follow else "")
    code += f"const seen = [];\n{steps}\nconsole.log(JSON.stringify(seen));\n"
    result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(result.stdout)


# the keyboard has closed, iOS has kept its area; down the page, up a little, down again
WANDER = "kept = KEYBOARD; for (const top of [100, 1000, 1800, 1700, 1300, 1500, 2188, 0]) { scrollTo(top); %s }"


@unittest.skipUnless(shutil.which("node"), "node is needed")
class PinnedLayerTest(unittest.TestCase):
    def test_the_model_shows_the_screenshot_without_the_module(self) -> None:
        seen = _iphone(WANDER % "seen.push(bottom());", supported=False, follow=False)
        self.assertEqual(seen[2], SEEN_BOTTOM_PX)
        self.assertEqual(seen[4], SCREEN_PX, "scrolling up brings the bar back: it wanders")

    def test_an_older_iphone_keeps_the_bar_at_the_bottom(self) -> None:
        seen = _iphone(WANDER % "seen.push(bottom()); elapse(); seen.push(bottom());", supported=False)
        self.assertEqual(set(seen), {SCREEN_PX})

    def test_a_recent_iphone_no_longer_shifts_the_page_at_all(self) -> None:
        seen = _iphone(WANDER % "seen.push(visualViewport.offsetTop, pinned.shift);", supported=True)
        self.assertEqual(set(seen), {0})

    def test_the_bar_stays_behind_an_open_keyboard(self) -> None:
        steps = """
emit('pointerdown', field); document.activeElement = field; emit('focusin', field);
kept = KEYBOARD; scrollTo(1000); seen.push(visualViewport.offsetTop, bottom());
elapse(); seen.push(meta.content.includes('resizes-visual'));
document.activeElement = text; emit('focusout', field); elapse(); seen.push(visualViewport.offsetTop, bottom());
"""
        for supported in (True, False):
            offset_after = 0 if supported else KEYBOARD_PX
            seen = _iphone(steps, supported=supported)
            self.assertEqual(seen, [KEYBOARD_PX, SCREEN_PX, True, offset_after, SCREEN_PX])

    def test_the_keyboard_counts_from_the_touch_and_a_touch_elsewhere_changes_nothing(self) -> None:
        steps = """
const counts = () => seen.push(meta.content.endsWith(', viewport-fit=cover, interactive-widget=resizes-visual'));
counts();
emit('pointerdown', text); counts();
emit('pointerdown', field); counts();
emit('pointercancel', field); elapse(); counts();
"""
        self.assertEqual(_iphone(steps, supported=True), [False, False, True, False])

    def test_a_field_taken_off_the_page_does_not_hold_the_keyboard(self) -> None:
        steps = """
document.activeElement = field; emit('focusin', field); kept = KEYBOARD; scrollTo(900);
document.activeElement = text; scrollTo(950); scrollTo(700); elapse(); scrollTo(1500);
seen.push(visualViewport.offsetTop);
"""
        self.assertEqual(_iphone(steps, supported=True), [0])

    def test_a_pinch_zoom_moves_nothing(self) -> None:
        steps = "visualViewport.scale = 2; kept = KEYBOARD; scrollTo(900); seen.push(pinned.shift);"
        self.assertEqual(_iphone(steps, supported=False), [0])


class SourcesTest(unittest.TestCase):
    def test_no_height_is_read(self) -> None:
        """A shift computed from the heights iOS reports sent the bar mid-screen, then off the bottom."""
        code = re.sub(r"/\*.*?\*/|//[^\n]*", "", FOLLOW_JS, flags=re.S)
        self.assertNotRegex(code, r"[hH]eight")

    def test_everything_pinned_moves_and_nothing_at_rest(self) -> None:
        rule = GLASS_CSS.split("translate: 0 var(--rk-screen-shift);")[0].rsplit("}", 1)[1]
        for pinned in ("::before", "header.tete::after", ".rk-barre", ".rk-onglets", ".rk-tabbar"):
            self.assertIn(pinned, rule)
        selectors = re.sub(r"\([^)]*\)", "", rule).split("{")[0].split(",")
        self.assertTrue(all(".rk-shifted" in selector for selector in selectors), selectors)


if __name__ == "__main__":
    unittest.main()
