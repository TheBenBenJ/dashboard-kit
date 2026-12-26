#!/usr/bin/env python3
"""A finger on a sheet: pulled down from its content, and never the page behind. Offline.

python3 -I tests/test_sheet_touch.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SHEET_JS = ROOT / "src/js/blocks/03b-modals-treatments-recovery.js"
STUBS = """
const window = { matchMedia: () => ({ matches: true }) };
const getComputedStyle = (node) => ({ overflowX: 'visible', overflowY: node.overflowY || 'visible' });
const node = (classes, parentElement, more) => ({
  classes, parentElement, style: { setProperty() {}, removeProperty() {} }, listeners: {}, ...more,
  closest(selector) {
    const wanted = selector.split(', ');
    for (let at = this; at; at = at.parentElement) if (wanted.includes(at.classes)) return at;
    return null;
  },
  addEventListener(name, act) { (this.listeners[name] ||= []).push(act); },
});
const overlay = node('.overlay', null);
const panel = node('.panel', overlay);
const body = node('.body', panel, { overflowY: 'auto', scrollTop: 0, scrollHeight: 900, clientHeight: 400 });
const picture = node('.lr-hero', body), text = node('.text', body), footer = node('.foot', panel);
const header = node('.rk-f-tete', panel);
let closed = 0;
/** What a finger did, from a point through the next ones: is each movement kept from the browser? */
const drag = (target, moves, more = {}) => {
  let kept = [];
  const send = (name, x, y) => {
    let isKept = false;
    const touches = [{ clientX: x, clientY: y }];
    const event = { target, touches, cancelable: true, preventDefault: () => { isKept = true; }, ...more };
    [panel, overlay].forEach((place) => (place.listeners[name] || []).forEach((act) => act(event)));
    return isKept;
  };
  send('touchstart', 100, 100);
  kept = moves.map(([x, y]) => send('touchmove', 100 + x, 100 + y));
  const pulled = panel.style.transform || '';
  send('touchend', 0, 0);
  return { kept, pulled, closed };
};
"""


def _js_function(source: str, name: str) -> str:
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    assert match is not None, name
    return match.group(0)


def _run(expression: str) -> Any:
    source = SHEET_JS.read_text(encoding="utf-8")
    constants = "\n".join(re.findall(r"^const (?:SWIPE_|SHEET_(?:GRIP|TOUCH|PHONE))\w+ = [^;\n]+;", source, re.M))
    names = ("rkSheetIsGrip", "rkSheetScrolls", "rkSheetCanScroll", "rkSheetHoldPage", "rkSheetBindSwipe")
    code = STUBS + constants + "\n" + "".join(_js_function(source, name) for name in names)
    code += "rkSheetBindSwipe({ panel, body, overlay, dismiss: () => { closed++; } }); rkSheetHoldPage(overlay);\n"
    code += f"console.log(JSON.stringify({expression}));"
    done = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, check=True, timeout=20)
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SheetTouchTest(unittest.TestCase):
    """The real touch handlers, on stand-in elements."""

    def test_the_picture_pulls_the_sheet_down_and_closes_it(self) -> None:
        found = _run("drag(picture, [[2, 12], [4, 150]])")
        self.assertEqual(found, {"kept": [True, True], "pulled": "translateY(150px)", "closed": 1})

    def test_upwards_on_the_picture_scrolls_the_content(self) -> None:
        found = _run("drag(picture, [[0, -12], [0, -80], [0, 150]])")
        self.assertEqual(found, {"kept": [False, False, False], "pulled": "", "closed": 0})

    def test_sideways_on_the_picture_leaves_the_sheet_in_place(self) -> None:
        self.assertEqual(_run("drag(picture, [[-14, 5], [-90, 20]])")["pulled"], "")

    def test_once_scrolled_the_picture_only_scrolls(self) -> None:
        self.assertEqual(_run("(body.scrollTop = 50, drag(picture, [[0, 12], [0, 150]]))")["closed"], 0)

    def test_any_content_at_its_top_pulls_any_sheet(self) -> None:
        self.assertEqual(_run("drag(text, [[0, 150]])")["closed"], 1)
        self.assertEqual(_run("(body.scrollTop = 1, drag(text, [[0, 150]]))")["closed"], 0)
        self.assertEqual(_run("(body.scrollTop = 1, drag(header, [[0, 150]]))")["closed"], 1)

    def test_what_already_follows_the_finger_does_not_pull(self) -> None:
        self.assertEqual(_run("drag(node('input', body), [[0, 150]])")["closed"], 0)
        diagram = "node('.diagram', body, { overflowY: 'auto', scrollHeight: 900, clientHeight: 300 })"
        self.assertEqual(_run(f"drag(node('.box', {diagram}), [[0, 150]])")["closed"], 0)
        self.assertEqual(_run("drag(text, [[0, 150]], { defaultPrevented: true })")["closed"], 0, "a dragged row")
        self.assertEqual(_run("drag(text, [[0, 150]], { touches: [{}, {}] })")["closed"], 0, "a pinch")

    def test_what_does_not_scroll_holds_the_page_behind(self) -> None:
        self.assertEqual(_run("[footer, overlay].map((place) => drag(place, [[0, -40]]).kept)"), [[True], [True]])
        self.assertEqual(_run("(body.scrollHeight = 300, drag(text, [[0, -40]]).kept)"), [True])

    def test_the_page_is_locked_and_the_unseen_bar_lets_the_finger_through(self) -> None:
        home = (ROOT / "src/css/blocks/01-home.css").read_text(encoding="utf-8")
        self.assertRegex(
            home, r":root:has\(> body\.rk-lect-ouvert\),\nbody\.rk\.rk-lect-ouvert \{\n  overflow: hidden;"
        )
        learn = (ROOT / "src/css/blocks/02e-learn.css").read_text(encoding="utf-8")
        self.assertRegex(learn, r"\.rk-lect-pan:not\(\.lr-bar\) \.rk-f-tete \{\n  pointer-events: none;")


if __name__ == "__main__":
    unittest.main()
