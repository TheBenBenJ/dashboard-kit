#!/usr/bin/env python3
"""In mobile landscape, scrolling hides the entire top navbar (brand bar and section tabs).


Offline: reads CSS/JS directly and executes `rkBindCompactHeader` in Node.

python3 -I tests/test_landscape_header.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"


def _js_block(source: str) -> str:
    """Extracts the scroll constants and `rkBindCompactHeader` function from 04-ranketta.js."""
    start = source.index("const RK_HEADER_SCROLL_ENTER_PX =")
    end = source.index("\n/** Period, in ms,", start)
    return source[start:end]


class LandscapeHeaderCssTest(unittest.TestCase):
    """CSS rules scoped strictly to mobile landscape collapse tabs and pills without layout shift."""

    def setUp(self) -> None:
        self.css = GLASS_CSS.read_text(encoding="utf-8")

    def test_landscape_media_query_hides_both_top_bars_while_scrolled(self) -> None:
        match = re.search(
            r"@media \(orientation: landscape\) and \(max-height: 500px\) \{(.*?)\n\}\n"
            r"@media \(orientation: landscape\) and \(max-height: 500px\) and \(max-width: 860px\) \{(.*?)\n\}",
            self.css,
            re.S,
        )
        self.assertIsNotNone(match, "missing mobile landscape header rules")
        landscape_block, narrow_block = match.groups()
        self.assertIn(":root body.rk.rk-defile .page :is(.rk-barre, .rk-onglets)", landscape_block)
        self.assertIn("opacity: 0;", landscape_block)
        self.assertIn("visibility: hidden;", landscape_block)
        self.assertIn("pointer-events: none;", landscape_block)
        self.assertIn("transform: translateY(-121px);", landscape_block)
        self.assertIn("transform: translateY(-103px);", narrow_block)
        self.assertIn("--v-head: 0px;", landscape_block)
        self.assertIn("--v-head: 0px;", narrow_block)
        self.assertIn("clip-path: inset(0 0 calc(100% - var(--v-cut)) 0);", landscape_block)
        self.assertNotIn("pointer-events: auto", landscape_block + narrow_block)
        self.assertNotIn("display: none", landscape_block + narrow_block)
        self.assertNotIn("backdrop-filter", landscape_block + narrow_block)

    def test_reduced_motion_disables_landscape_header_transitions(self) -> None:
        self.assertRegex(
            self.css,
            r"@media \(orientation: landscape\) and \(max-height: 500px\)"
            r" and \(prefers-reduced-motion: reduce\) \{[^}]*transition: none;",
        )


@unittest.skipUnless(shutil.which("node"), "node is needed")
class CompactHeaderScrollJsTest(unittest.TestCase):
    """`rkBindCompactHeader` toggles `rk-defile` with hysteresis and binds once."""

    def test_scroll_hysteresis_and_single_listener(self) -> None:
        source = RANKETTA_JS.read_text(encoding="utf-8")
        self.assertIn("rkBindCompactHeader();", source)
        block = _js_block(source)
        script = f"""
const classes = new Set();
const listeners = [];
const document = {{
  body: {{
    classList: {{
      add: (name) => classes.add(name),
      remove: (name) => classes.delete(name),
    }},
  }},
}};
const window = {{
  scrollY: 0,
  addEventListener: (type, fn, opts) => listeners.push({{ type, fn, opts }}),
}};
{block}
const trace = [];
const step = (y) => {{
  window.scrollY = y;
  listeners[0].fn();
  trace.push([y, classes.has('rk-defile')]);
}};
rkBindCompactHeader();
rkBindCompactHeader();
trace.push(['initial', classes.has('rk-defile')]);
step(10);
step(20);
step(21);
step(15);
step(7);
step(6);
step(0);
console.log(JSON.stringify({{ count: listeners.length, type: listeners[0].type, opts: listeners[0].opts, trace }}));
"""
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["type"], "scroll")
        self.assertEqual(payload["opts"], {"passive": True})
        self.assertEqual(
            payload["trace"],
            [
                ["initial", False],
                [10, False],
                [20, False],
                [21, True],
                [15, True],
                [7, True],
                [6, False],
                [0, False],
            ],
        )


if __name__ == "__main__":
    unittest.main()
