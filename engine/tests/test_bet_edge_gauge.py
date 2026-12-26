#!/usr/bin/env python3
"""The bet range shares the two-tone gauge style and keeps its bounds and measured value distinct."""

from __future__ import annotations

import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"
SPORTS_CSS = ROOT / "src" / "css" / "blocks" / "02-sports.css"


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _css_rule(source: str, selector: str) -> str:
    """The declarations of the first rule whose selector is exactly `selector`."""
    match = re.search(rf"^{re.escape(selector)} \{{(.*?)^\}}", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no rule {selector}")
    return match.group(1)


class BetEdgeGaugeTest(unittest.TestCase):
    """One two-tone look for every gauge, with its bounds and its value apart."""

    def test_budget_hero_uses_the_neutral_gauge_and_preserves_overrun(self) -> None:
        source = (ROOT / "src/js/blocks/01c-budget.js").read_text(encoding="utf-8")
        script = (
            """
const formatNumber = String;
const BUDGET_PERCENT = 100;
function el(tag, className, text) {
  return { tag, className, text, title: '', style: {}, attrs: {}, children: [],
    setAttribute(k, v) { this.attrs[k] = v; },
    appendChild(child) { this.children.push(child); return child; } };
}
"""
            + _js_function(source, "budgetPeriodPacePercent")
            + _js_function(source, "buildBudgetGauge")
            + _js_function(source, "buildBudgetHeroGauge")
            + "console.log(JSON.stringify(buildBudgetHeroGauge(195, { aujourdhui: 19, jours: 31 })));"
        )
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        wrapper = json.loads(result.stdout)
        row = wrapper["children"][0]
        gauge, label = row["children"]
        self.assertEqual((wrapper["className"], row["className"]), ("rk-viz bk-prog", "rk-prog-r"))
        self.assertEqual(
            (gauge["className"], gauge["attrs"]["aria-valuenow"], label["text"]),
            ("bk-jauge trop", "195", "195 %"),
        )

    def test_the_figure_stands_at_the_end_of_the_bar_and_the_caption_under_it(self) -> None:
        source = (ROOT / "src/js/core/05-viz.js").read_text(encoding="utf-8")
        script = (
            """
        const RK_MINI_PROGRESS_MIN_PCT = 3;
        function el(tag, name, text) {
          return {name, text, style: {setProperty() {}}, children: [],
            appendChild(child) { this.children.push(child); }};
        }
        """
            + _js_function(source, "rkMiniProgress")
            + "console.log(JSON.stringify(rkMiniProgress(31, '31 %', 'des recettes')));"
        )
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        row, caption = json.loads(result.stdout)["children"]
        self.assertEqual((row["children"][0]["name"], row["children"][1]["text"]), ("rk-prog", "31 %"))
        self.assertEqual([child["text"] for child in caption["children"]], ["des recettes"])

    def test_budget_envelope_and_system_gauges_share_the_two_tones(self) -> None:
        glass = GLASS_CSS.read_text(encoding="utf-8")
        track = _css_rule(glass, ":root body.rk :is(.env-b, .vt-jauge .p)")
        self.assertIn("color-mix(in srgb, var(--t) 25%, transparent)", track)
        # Budget spending gauge switched to neutral frosted monochrome
        budget_gauge = _css_rule(glass, ":root body.rk .bk-jauge")
        self.assertIn("--t: var(--rk-t2);", budget_gauge)
        self.assertNotIn("--rk-bleu", budget_gauge)
        self.assertIn("repeating-linear-gradient", _css_rule(glass, ":root body.rk .bk-jauge > span.bk-g-trop"))
        self.assertIn("box-shadow:", _css_rule(glass, ":root body.rk .bk-jauge > i.bk-g-cap"))

    def test_the_range_uses_the_same_two_tone_track_as_progress(self) -> None:
        glass = GLASS_CSS.read_text(encoding="utf-8")
        track = _css_rule(glass, ":root body.rk .rk-plage")
        progress = _css_rule(glass, ":root body.rk .rk-prog")
        for rule in (track, progress):
            self.assertIn("color-mix(in srgb, var(--t, var(--rk-bleu)) 25%, transparent)", rule)
        self.assertRegex(
            glass,
            r"(?s)\.rk-prog i,\s*:root body\.rk \.rk-plage \.valeur,[^{]*\{[^}]*"
            r"background: linear-gradient\([^}]*var\(--t, var\(--rk-bleu\)\)",
        )
        self.assertIn("background: var(--rk-fond);", _css_rule(glass, ":root body.rk .rk-plage .borne"))

    def test_the_gauge_is_not_narrowed_inside_its_cell(self) -> None:
        self.assertNotIn("pr-plage", SPORTS_CSS.read_text(encoding="utf-8"))

    def test_the_physical_age_gauge_is_grey(self) -> None:
        source = (ROOT / "src/js/core/05-viz.js").read_text(encoding="utf-8")
        script = (
            """
        const rkApplyTint = (visual, token) => ({...visual, token});
        const rkMiniRange = (value, low, high) => ({value, low, high});
        """
            + _js_function(source, "rkFitnessVisual")
            + """
        const note = 'pour 31 ans ; atteignable 24 ans';
        console.log(JSON.stringify(rkFitnessVisual({item: {}, label: 'âge physique', note, number: 28})));
        """
        )
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), {"value": 28, "low": 24, "high": 31, "token": "rk-t3"})

    def test_range_value_and_bounds_remain_distinct_at_extremes(self) -> None:
        source = (ROOT / "src/js/core/05-viz.js").read_text(encoding="utf-8")
        function = _js_function(source, "rkMiniRange")
        script = (
            """
        function el(tag, name, text) {
          return {name, text, style: {setProperty() {}}, children: [],
            appendChild(child) { this.children.push(child); }};
        }
        """
            + function
            + """
        const values = [-20, 0, 4, 58, 100, 120];
        console.log(JSON.stringify(values.map(value =>
          rkMiniRange(value, 45, 65, {trackMin: 0, trackMax: 100, hideLegend: true}).children[0]
        )));
        """
        )
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        tracks = json.loads(result.stdout)
        for track, width in zip(tracks, [0, 0, 4, 58, 100, 100], strict=True):
            fill, low, high = track["children"]
            self.assertEqual(fill["name"], "valeur")
            self.assertAlmostEqual(float(fill["style"]["width"].removesuffix("%")), width)
            self.assertEqual((low["style"]["left"], high["style"]["left"]), ("45%", "65%"))

    def test_progress_extremes_remain_bounded_and_keep_the_existing_minimum(self) -> None:
        source = (ROOT / "src/js/core/05-viz.js").read_text(encoding="utf-8")
        constant = re.search(r"const RK_MINI_PROGRESS_MIN_PCT = \d+;", source)
        self.assertIsNotNone(constant)
        script = (
            """
        function el(tag, name) {
          return {name, style: {setProperty(key, value) { this[key] = value; }}, children: [],
            appendChild(child) { this.children.push(child); }};
        }
        """
            + constant.group(0)
            + _js_function(source, "rkMiniProgress")
            + """
        console.log(JSON.stringify([-1, 0, 4, 100, 120].map(value =>
          rkMiniProgress(value).children[0].children[0].style['--p']
        )));
        """
        )
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), ["3%", "3%", "4%", "100%", "100%"])


if __name__ == "__main__":
    unittest.main()
