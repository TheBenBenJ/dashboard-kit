#!/usr/bin/env python3
"""The remote of Musique lays the cover of the track, blurred, over its whole frame.

`musicBackdropValue` turns the cover address into the CSS value of `--mq-pochette` (a quoted url(), or none), run in
node; the stylesheet draws it in the frame's ::before, blurred, behind the content and cut to the frame's corners.
Offline: reads the sources only.

python3 -I tests/test_music_cover_backdrop.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MUSIC_JS = ROOT / "src" / "js" / "blocks" / "07-music.js"
MUSIC_CSS = ROOT / "src" / "css" / "blocks" / "06-files-notes-budget.css"


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class BackdropValueTest(unittest.TestCase):
    """The cover address becomes a quoted url(); no cover, no image."""

    function = _js_function(MUSIC_JS.read_text(encoding="utf-8"), "musicBackdropValue")

    def _value(self, url: object) -> str:
        code = self.function + f"console.log(musicBackdropValue({json.dumps(url)}));"
        return subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout.strip()

    def test_a_cover_is_a_quoted_url(self) -> None:
        self.assertEqual(self._value("https://i.scdn.co/image/ab"), 'url("https://i.scdn.co/image/ab")')

    def test_a_quote_in_the_address_stays_inside_the_string(self) -> None:
        self.assertEqual(self._value('https://x/a"b'), 'url("https://x/a\\"b")')

    def test_no_cover_no_image(self) -> None:
        self.assertEqual(self._value(None), "none")

    def test_the_frame_gets_the_cover_once_the_card_is_in_it(self) -> None:
        # the first paint comes before the card is put in its frame: the deployed page never showed the cover
        paint = _js_function(MUSIC_JS.read_text(encoding="utf-8"), "musicPaintBackdrop")
        code = (
            self.function
            + paint
            + "const props = {}; const classes = new Set();"
            + "const frame = { classList: { toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)) },"
            + " style: { getPropertyValue: (k) => props[k] || '', setProperty: (k, v) => { props[k] = v; } } };"
            + "let attached = false; const card = { closest: () => (attached ? frame : null) };"
            + "musicPaintBackdrop(card, 'https://c/1'); const before = props['--mq-pochette'] || '';"
            + "attached = true; musicPaintBackdrop(card, 'https://c/1');"
            + "console.log(JSON.stringify([before, props['--mq-pochette'], classes.has('mq-fond')]));"
        )
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(json.loads(result), ["", 'url("https://c/1")', True])


class BackdropStyleTest(unittest.TestCase):
    """Blurred, behind the content, cut to the frame's rounded corners."""

    css = MUSIC_CSS.read_text(encoding="utf-8")

    def test_the_cover_is_drawn_blurred_behind_the_content(self) -> None:
        rule = re.search(r"body\.rk \.rk-cadre\.mq-fond::before \{([^}]*)\}", self.css)
        self.assertIsNotNone(rule)
        for declaration in (
            "var(--mq-pochette)",
            "filter: blur(",
            "z-index: -1;",
            "clip-path: inset(60px round 28px);",
        ):
            with self.subTest(declaration=declaration):
                self.assertIn(declaration, rule.group(1))

    def test_the_frame_isolates_the_backdrop(self) -> None:
        self.assertRegex(self.css, r"body\.rk \.rk-cadre\.mq-fond \{[^}]*isolation: isolate;")

    def test_the_cover_does_not_widen_the_page(self) -> None:
        # drawn 60 px larger than the frame, it let the page slide 28 px sideways at 1440 px
        self.assertRegex(self.css, r"body\.rk \.rk-cadre\.mq-fond \{[^}]*overflow: clip;")


if __name__ == "__main__":
    unittest.main()
