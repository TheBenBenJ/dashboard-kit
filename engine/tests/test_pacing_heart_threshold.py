#!/usr/bin/env python3
"""The dashed threshold of « Ton cœur aujourd'hui » stays inside its chart.

The chart's viewBox covers only the measured hours, and `.rk-pc-viz` lets shapes overflow (for the end dot and the
labels), so a threshold line drawn from midnight to midnight ran across the neighbouring cards. `pacingHeartSvg` runs in
node over a small SVG stand-in. Offline: reads the sources only.

python3 -I tests/test_pacing_heart_threshold.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACING_JS = ROOT / "src" / "js" / "blocks" / "03a-pacing-day.js"
CONSTANTS = ("PACING_MINUTES_PER_DAY", "PACING_MINUTES_PER_HOUR", "PACING_HEART_PLOT_HEIGHT_PX")
SVG_STUB = """
const drawn = [];
const svg = (tag, attrs) => {
  const node = { tag, attrs, appendChild: (child) => drawn.push(child) };
  return node;
};
const rkDrawBehind = (chart, line) => drawn.push(line);
const pacingHeartCurves = () => {};
"""


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _js_const(source: str, name: str) -> str:
    """The declaration line of a top-level JavaScript constant."""
    match = re.search(rf"^const {name} = .*?;\n", source, re.M)
    if not match:
        raise AssertionError(f"no constant {name}")
    return match.group(0)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class HeartThresholdLineTest(unittest.TestCase):
    """The threshold spans the plotted hours only."""

    def test_the_threshold_stays_within_the_plotted_hours(self) -> None:
        source = PACING_JS.read_text(encoding="utf-8")
        code = (
            SVG_STUB
            + "".join(_js_const(source, name) for name in CONSTANTS)
            + _js_function(source, "pacingHeartY")
            + _js_function(source, "pacingHeartSvg")
            + "const plot = { near: true, peak: { bpm: 109 }, yMin: 40, yMax: 150, startMin: 30, endMin: 750 };"
            + "pacingHeartSvg({ plafond: 140, titre: 'Cœur' }, [], { plot, id: 'c', hours: [] });"
            + "const line = drawn.find((node) => node.attrs.class === 'seuil').attrs;"
            + "console.log(JSON.stringify([line.x1, line.x2]));"
        )
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), [30, 750])


if __name__ == "__main__":
    unittest.main()
