#!/usr/bin/env python3
"""One way to wait for data: grey shapes where the contents will stand, on every card and on the page.

Offline: runs src/js/boot/ghost.js and src/js/core/02d-loading.js in Node, then reads the sources.

python3 -I tests/test_loading_shapes.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402
from parts import HAS_ADMIN  # noqa: E402

sys.path.insert(0, str(ROOT))

from build import assemble, shell_assets  # noqa: E402

BLOCKS = ROOT / "src" / "js" / "blocks"
LOADING_JS = ROOT / "src" / "js" / "core" / "02d-loading.js"

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const store = {}, timers = [];
const element = (rect = { width: 0, height: 0 }) => ({ style: {}, className: '', children: [], attrs: {}, names: [],
  isConnected: true, childNodes: [], getBoundingClientRect: () => ({ left: 0, top: 0, right: rect.width, ...rect }),
  setAttribute(key, value) { this.attrs[key] = value; }, removeAttribute(key) { delete this.attrs[key]; },
  appendChild(child) { child.parent = this; this.children.push(child); return child; },
  remove() { this.parent.children = this.parent.children.filter((child) => child !== this); },
  closest: () => null });
const make = (rect) => { const node = element(rect);
  node.classList = { add: (name) => node.names.push(name), contains: (name) => node.names.includes(name),
    remove: (name) => { node.names = node.names.filter((other) => other !== name); } };
  return node; };
const boot = make();
const asides = [];
const ctx = { console, Node: { TEXT_NODE: 3, ELEMENT_NODE: 1 }, location: { hash: '' },
  document: { hidden: false, createElement: () => make(), getElementById: () => boot, querySelector: () => null },
  localStorage: { getItem: (key) => store[key] ?? null, setItem: (key, value) => { store[key] = value; } },
  sessionStorage: { getItem: () => null }, innerWidth: 1440, innerHeight: 900,
  setTimeout: (run, delay) => timers.push({ run, delay }), clearTimeout: (id) => { if (id) timers[id - 1] = null; },
  hideEnclosingBlock: (host, isHidden) => asides.push(isHidden),
  el: (tag, name, text) => Object.assign(make(), { className: name, textContent: text }) };
ctx.window = ctx;
vm.createContext(ctx);
const load = (file) => vm.runInContext(fs.readFileSync(file, 'utf8'), ctx);
const fire = (delay) => timers.forEach((timer, index) => {
  if (timer && timer.delay === delay) { timers[index] = null; timer.run(); } });
load('src/js/boot/ghost.js');
load('src/js/core/02d-loading.js');
const RECORD = vm.runInContext('RK_SHAPE_RECORD_DELAY_MS', ctx);
const GIVE_UP = vm.runInContext('RK_LOADING_GIVE_UP_MS', ctx);
const guess = [{ rows: 3 }];
"""


def _run(body: str) -> Any:
    done = subprocess.run(["node", "-e", HARNESS + body], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(done.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class HeldCardTest(unittest.TestCase):
    """What a card shows before its data, and what it remembers for the next visit."""

    def test_a_first_visit_shows_a_guess_then_the_contents_take_its_place(self) -> None:
        result = _run(r"""
const card = make({ width: 500, height: 420 });
const settle = ctx.rkHoldLoading(card, { key: 'k', guess });
const waiting = [card.style.minHeight, card.children[0].children.length, card.names, card.attrs];
const before = JSON.stringify(waiting);
settle();
const after = [card.style.minHeight, card.children.length, card.names, card.attrs];
fire(RECORD);
console.log(JSON.stringify({ before: JSON.parse(before), after, stored: JSON.parse(store['rk:forme:k']) }));
""")
        self.assertEqual(result["before"], ["174px", 9, ["rk-attend"], {"aria-busy": "true"}])
        self.assertEqual(result["after"], ["", 0, [], {}])
        self.assertEqual(result["stored"], {"l": {"height": 420, "shapes": [], "view": 1440}})

    def test_the_next_visit_holds_the_same_height_for_this_layout_only(self) -> None:
        result = _run(r"""
const hold = () => { const card = make({ width: 300, height: 90 });
  ctx.rkHoldLoading(card, { key: 'k', guess }); return card.style.minHeight; };
ctx.rkGhost.write('k', { height: 420, shapes: [[0, 0, 0, 500, 12, 5]] });
const desktop = hold();
ctx.innerWidth = 390;
const phone = hold();
ctx.rkGhost.write('k', { height: 260, shapes: [] });
console.log(JSON.stringify([desktop, phone, hold(), Object.keys(JSON.parse(store['rk:forme:k']))]));
""")
        self.assertEqual(result, ["420px", "174px", "260px", ["l", "s"]])

    def test_a_failed_reading_keeps_the_memory(self) -> None:
        result = _run(r"""
ctx.rkGhost.write('k', { height: 420, shapes: [] });
ctx.rkHoldLoading(make({ width: 500, height: 40 }), { key: 'k', guess })(false);
fire(RECORD);
console.log(JSON.stringify(ctx.rkGhost.read('k').height));
""")
        self.assertEqual(result, 420)

    def test_a_card_that_stepped_aside_stays_aside_until_its_data(self) -> None:
        result = _run(r"""
ctx.rkGhost.write('k', { height: 0, shapes: [] });
ctx.rkHoldLoading(make(), { key: 'k', guess })();
console.log(JSON.stringify(asides));
""")
        self.assertEqual(result, [True, False])

    def test_without_an_answer_the_shapes_say_so_and_a_late_answer_still_counts(self) -> None:
        result = _run(r"""
const card = make({ width: 500, height: 40 });
const settle = ctx.rkHoldLoading(card, { key: 'k', guess });
fire(GIVE_UP);
const layer = card.children[0];
const said = [layer.names, layer.children.at(-1).textContent];
settle();
console.log(JSON.stringify([said, card.children.length]));
""")
        self.assertEqual(result, [[["rk-ghost-muet"], "Pas de réponse pour l’instant."], 0])

    def test_a_damaged_memory_falls_back_on_the_guess(self) -> None:
        result = _run(r"""
store['rk:forme:a'] = '{oops'; store['rk:forme:b'] = '[]'; store['rk:forme:c'] = '{"l":{"shapes":3}}';
console.log(JSON.stringify(['a', 'b', 'c'].map((key) => ctx.rkGhost.read(key))));
""")
        self.assertEqual(result, [None, None, None])

    def test_the_layer_only_ever_holds_numbers(self) -> None:
        result = _run(r"""
const layer = ctx.rkGhost.paint([[0, '1;background:url(x)', 0, 10, 300, 5]]);
console.log(JSON.stringify([layer.children[0].style.cssText, layer.children[0].className]));
""")
        self.assertNotIn("url", result[0])
        self.assertEqual(result[1], "rk-ghost-large")


@unittest.skipUnless(shutil.which("node"), "node is needed")
class StartingPageTest(unittest.TestCase):
    """The page is never blank: it shows the shapes of the screen about to open."""

    def test_the_first_start_shows_a_plausible_page(self) -> None:
        self.assertGreater(_run("console.log(boot.children[0].children.length);"), 20)

    def test_the_screen_seen_last_is_painted_unless_the_window_changed(self) -> None:
        result = _run(r"""
const start = (width, hash) => { ctx.innerWidth = width; ctx.location.hash = hash; boot.children = [];
  load('src/js/boot/ghost.js'); return boot.children[0].children.length; };
ctx.rkGhost.write('page:musique', { shapes: [[0, 0, 0, 10, 10, 5]] });
console.log(JSON.stringify([
  start(1440, '#musique/lecteur'), start(1440, '#notes') > 20, start(1100, '#musique') > 20]));
""")
        self.assertEqual(result, [1, True, True])

    def test_the_boot_script_is_inline_in_the_page_and_in_the_shell(self) -> None:
        shell = shell_assets.build_shell_assets(ROOT).shell_html_bytes.decode("utf-8")
        for name, html in (("page", assemble.assemble_template(ROOT)), ("shell", shell)):
            with self.subTest(name):
                self.assertNotIn(assemble.BOOT_MARKER, html)
                self.assertLess(html.index('<div id="rk-boot">'), html.index("window.rkGhost ="))
                self.assertLess(html.index("window.rkGhost ="), html.index('class="page"'))


class OneWayToWaitTest(unittest.TestCase):
    """Every card waits the same way."""

    def setUp(self) -> None:
        screens = [path for path in page_files("js") if path.parent.name not in {"boot", "core"}]
        self.sources = {path.name: path.read_text(encoding="utf-8") for path in screens}

    def test_no_card_waits_with_a_sentence(self) -> None:
        waiting = re.compile(r"['\"`](?:Lecture|Chargement|Je lis|Un instant)\b[^'\"`\n]*…['\"`]")
        found = {name: waiting.findall(text) for name, text in self.sources.items() if waiting.search(text)}
        self.assertEqual(found, {})

    def test_the_shapes_are_only_painted_by_the_shared_component(self) -> None:
        for name, text in self.sources.items():
            with self.subTest(name):
                self.assertNotRegex(text, r"rkGhost|rk-ghost|rk-attend|aria-busy|rkReserveCardHeight")

    def test_every_screen_read_from_the_server_holds_its_place(self) -> None:
        admin = (
            "10-system.js",
            "10a1-workflows.js",
            "10c1-activity-days.js",
            "11-tickets.js",
            "11a-tickets-screen.js",
            "12-notifications.js",
        )
        program = (
            "04-car.js",
            "05-home-control.js",
            "06-notes.js",
            "07-music.js",
            "08-trips.js",
            "13-section-chat.js",
        )
        for name in program + (admin if HAS_ADMIN else ()):
            with self.subTest(name):
                self.assertIn("rkHoldLoading(", self.sources[name])

    def test_the_wait_is_shown_without_a_sweeping_reflection(self) -> None:
        css = (ROOT / "src" / "css" / "blocks" / "93-loading.css").read_text(encoding="utf-8")
        self.assertNotIn("gradient", css)
        self.assertIn("prefers-reduced-motion", css)


if __name__ == "__main__":
    unittest.main()
