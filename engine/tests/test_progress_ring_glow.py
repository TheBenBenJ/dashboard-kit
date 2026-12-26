#!/usr/bin/env python3
"""The headers' progress ring takes the Budget ring's look, and a held stage no longer reads « 28 / 21 ».

 Runs `sportRenderRing` (02-home-sports.js) and `pacingStageHeld` (03c-cardio-dossier.js) in node with a tiny SVG
stand-in, and checks the pure labels of `build/pacing/labels.py`. Offline: reads the sources only.

python3 -I tests/test_progress_ring_glow.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from build.pacing.labels import stage_days_value, stage_held  # noqa: E402
from build.pacing.view import _stage_days_sentence  # noqa: E402

SPORTS_JS = ROOT / "src" / "js" / "blocks" / "02-home-sports.js"
CARDIO_JS = ROOT / "src" / "js" / "blocks" / "03c-cardio-dossier.js"
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"
FITNESS_CSS = ROOT / "src" / "css" / "blocks" / "03-fitness.css"

SVG_STUB = """
function svg(tag, attrs) {
  const n = { tag, attrs: { ...(attrs || {}) }, children: [], textContent: '',
    appendChild(c) { this.children.push(c); return c; },
    setAttribute(k, v) { this.attrs[k] = v; } };
  return n;
}
function ringGlassLayer(root, size) {
  const layer = svg('g', { filter: 'url(#glow)' });
  root.appendChild(layer);
  return { layer, paint: (color) => 'lit(' + color + ')' };
}
function flat(n) { return [n].concat(...(n.children || []).map(flat)); }
"""


def _js_function(source: str, name: str) -> str:
    """The source of a top-level function, up to its closing brace at the start of a line."""
    match = re.search(r"^function " + name + r"\(.*?^\}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"{name} not found")
    return match.group(0)


def _js_constants(source: str, names: list[str]) -> str:
    """The `const` lines of the given names."""
    return "\n".join(re.search(r"^const " + name + r" = .*?;\n", source, re.S | re.M).group(0) for name in names)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class RingDrawingTest(unittest.TestCase):
    """The ring drawn in node: glowing arc, no grey disc, closed when full."""

    sports = SPORTS_JS.read_text(encoding="utf-8")

    def _ring(self, options: str) -> dict:
        code = (
            SVG_STUB
            + _js_constants(
                self.sports,
                ["SPORT_RING", "SPORT_RING_SUBLABEL_Y", "SPORT_RING_CLOSE_GAP", "SPORT_RING_DEFAULT_COLOR"],
            )
            + "".join(
                _js_function(self.sports, n) for n in ("sportRenderRing", "sportRingCircle", "sportRingAppendArc")
            )
            + "const ring = sportRenderRing("
            + options
            + ");"
            + "const nodes = flat(ring);"
            + "const arc = nodes.find((n) => /\\barc\\b/.test(n.attrs.class || ''));"
            + "console.log(JSON.stringify({ cls: ring.attrs.class, classes: nodes.map((n) => n.attrs.class || n.tag),"
            + " arc: arc ? arc.attrs : null,"
            + " inGlow: ring.children.some((c) => c.tag === 'g' && c.children.includes(arc)),"
            + " texts: nodes.filter((n) => n.tag === 'text').map((n) => n.textContent) }));"
        )
        output = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
        return json.loads(output)

    def test_arc_glows_and_the_grey_disc_is_gone(self) -> None:
        ring = self._ring("{ done: 12, total: 21, label: '12', sublabel: 'sur 21', className: 'anneau' }")
        self.assertIn("sp-ring", ring["cls"])
        self.assertNotIn("med", ring["classes"])
        self.assertTrue(ring["inGlow"])
        self.assertEqual(ring["arc"]["stroke"], "lit(var(--sport-ring-color, var(--rk-bleu)))")
        self.assertEqual(ring["arc"]["stroke-linecap"], "round")
        self.assertEqual(ring["texts"], ["12", "sur 21"])

    def test_a_count_past_its_target_closes_the_ring(self) -> None:
        ring = self._ring("{ done: 28, total: 21, label: 28, sublabel: 'jours', color: 'd-energie' }")
        self.assertIn("arc-closed", ring["arc"]["class"])
        self.assertEqual(ring["arc"]["stroke-linecap"], "butt")
        self.assertEqual(ring["arc"]["stroke"], "lit(var(--d-energie))")

    def test_no_progress_draws_only_the_track(self) -> None:
        ring = self._ring("{ done: 0, total: 21, label: 0 }")
        self.assertIsNone(ring["arc"])
        self.assertIn("fond", ring["classes"])


@unittest.skipUnless(shutil.which("node"), "node is needed")
class StageHeldJsTest(unittest.TestCase):
    """The front's rule matches the builder's."""

    def test_rule(self) -> None:
        code = _js_function(CARDIO_JS.read_text(encoding="utf-8"), "pacingStageHeld") + (
            "console.log(JSON.stringify([pacingStageHeld(28, 21), pacingStageHeld(21, 21),"
            " pacingStageHeld(12, 21), pacingStageHeld(3, 0)]));"
        )
        output = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(output), [True, True, False, False])

    def test_the_head_says_held_instead_of_sur(self) -> None:
        head = _js_function(CARDIO_JS.read_text(encoding="utf-8"), "pacingThresholdHead")
        self.assertIn("if (held) details.push('Palier tenu')", head)
        self.assertIn("held ?", head)

    def test_programme_cell_keeps_duration_without_long_instruction(self) -> None:
        source = CARDIO_JS.read_text(encoding="utf-8")
        code = (
            "const PACING_FREQUENCY_SEPARATOR = ' · ';"
            "const PACING_PROGRAMME_ICONS = {}; const PACING_PROGRAMME_TONES = {};"
            "const pacingUpdate = (text) => text;"
            + _js_function(source, "pacingProgrammeText")
            + _js_function(source, "pacingProgrammeCell")
            + "console.log(JSON.stringify(pacingProgrammeCell({titre:'Course', cat:'course',"
            " combien:'2 fois, 30 min', comment:'Rester sous le seuil'})));"
        )
        output = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
        cell = json.loads(output)
        self.assertEqual(cell["valeur"], "2 fois")
        self.assertEqual(cell["note"], "30 min")


class StageLabelsTest(unittest.TestCase):
    """« 28 / 21 » becomes « 28 jours », the stage held."""

    def test_on_the_way(self) -> None:
        self.assertFalse(stage_held(12, 21))
        self.assertEqual(stage_days_value(12, 21), "12 / 21")

    def test_held(self) -> None:
        self.assertTrue(stage_held(21, 21))
        self.assertEqual(stage_days_value(28, 21), "28 jours")

    def test_no_target(self) -> None:
        self.assertFalse(stage_held(5, 0))

    def test_sentence(self) -> None:
        self.assertEqual(_stage_days_sentence("Palier 2", 28, 21), "Palier 2, palier tenu : 28 jours sans malaise")
        self.assertEqual(_stage_days_sentence("Palier 2", 1, 21), "Palier 2, 1 jour sur 21 sans malaise")


class RingStyleTest(unittest.TestCase):
    """The colours go through the dedicated variable: a CSS stroke would hide the gradient."""

    def test_no_css_stroke_on_the_arc(self) -> None:
        fitness = FITNESS_CSS.read_text(encoding="utf-8")
        self.assertNotRegex(fitness, r"\.anneau \.arc \{")
        self.assertNotRegex(fitness, r"cf-ann \.arc")
        self.assertIn("--sport-ring-color: var(--d-energie)", fitness)
        self.assertIn("--sport-ring-color: var(--rk-ambre-p)", fitness)
        self.assertIn("--sport-ring-color: var(--rk-rouge)", fitness)

    def test_glass_track_and_glow(self) -> None:
        glass = GLASS_CSS.read_text(encoding="utf-8")
        self.assertIn(":root body.rk svg.sp-ring {\n  overflow: visible;", glass)
        self.assertIn(":root body.rk svg.sp-ring .fond {\n  stroke: var(--v-track);", glass)


if __name__ == "__main__":
    unittest.main()
