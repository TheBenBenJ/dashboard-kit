#!/usr/bin/env python3
"""Recovery card polish: no dashed baselines, lighter header text, compact inline baselines.

Offline: reads source files and executes the real JS helpers in Node.

python3 -I tests/test_recovery_card_polish.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CARDIO_JS = ROOT / "src" / "js" / "blocks" / "03c-cardio-dossier.js"
FITNESS_CSS = ROOT / "src" / "css" / "blocks" / "03-fitness.css"
RECOVERY_JS = ROOT / "src" / "js" / "blocks" / "03b-modals-treatments-recovery.js"
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"


def _js_function(source: str, name: str) -> str:
    """Extract a top-level JS function definition by name."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"missing JS function {name}")
    return match.group(0)


def _js_const(source: str, name: str) -> str:
    """Extract a top-level JS const declaration by name."""
    match = re.search(rf"^const {name} = .*?;\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"missing JS const {name}")
    return match.group(0)


class RecoveryCardPolishTests(unittest.TestCase):
    """Guard the streamlined 'Ta récupération' visuals and text reduction."""

    def test_mini_charts_have_no_dashed_baseline_or_gap_bridge(self) -> None:
        fitness = FITNESS_CSS.read_text(encoding="utf-8")
        cardio = CARDIO_JS.read_text(encoding="utf-8")
        base_rule = re.search(r"body\.rk \.cf-mini \.base \{([^}]*)\}", fitness)
        self.assertIsNotNone(base_rule)
        self.assertNotIn("stroke-dasharray", base_rule.group(1))
        self.assertNotIn("body.rk .cf-mini .ligne.trou", fitness)
        self.assertIn("body.rk .cf-mini .base-zone", fitness)
        self.assertIn("body.rk .cf-mini .base-line", fitness)
        self.assertIn("rkSmoothPath(", cardio)
        self.assertIn("chartAppendAreaGradient(", cardio)
        self.assertIn("chartRoundedBarPath(", cardio)
        self.assertIn("barsGlassLayer(", cardio)

    def test_metric_pictograms_use_round_glass_chips(self) -> None:
        fitness = FITNESS_CSS.read_text(encoding="utf-8")
        glass = GLASS_CSS.read_text(encoding="utf-8")
        pic_rule = re.search(r"body\.rk \.cf-n-pic \{([^}]*)\}", fitness)
        self.assertIsNotNone(pic_rule)
        self.assertIn("border-radius: 50%;", pic_rule.group(1))
        self.assertIn(".cf-n-pic", glass)

    def test_header_and_compact_base_behavior_in_node(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        source = CARDIO_JS.read_text(encoding="utf-8")
        snippet = "\n".join(
            [
                _js_const(source, "CARDIO_UNITS"),
                _js_const(source, "CARDIO_ALL_RESTED_RE"),
                _js_function(source, "cardioCompactBase"),
                _js_function(source, "cardioShortGuidance"),
                _js_function(source, "cardioTestKmLink"),
                _js_function(source, "cardioHeaderText"),
                """
function el(tag, cls, text) {
  return {
    tag,
    cls: cls || '',
    text: text || '',
    children: [],
    appendChild(child) { this.children.push(child); return child; },
  };
}
const document = { createTextNode: (t) => ({ tag: '#text', text: t }) };
const createIcon = (name) => ({ tag: 'svg', name });
const rkShortDate = (d) => d;
const pacingUpdate = (s) => s.slice(0, 1).toUpperCase() + s.slice(1);
const openCardioEasyPaceModal = () => {};
const flattenText = (node) =>
  (node.text || '') + (node.children || []).map(flattenText).join('');

const restedHead = cardioHeaderText({
  conclusion: {
    ton: 'vert',
    etat: 'Récupéré',
    pourquoi: 'sur 5 repères, tous dans tes valeurs reposées',
    texte: "Si tu cours : kilomètre test d'abord, puis 20 à 30 min sous 140 bpm s'il dit récupéré.",
  },
  derniere: { date: '2026-12-17' },
});
const cappedHead = cardioHeaderText({
  conclusion: {
    ton: 'rouge',
    etat: 'À ménager',
    course: 'marche',
    pourquoi: 'sur 3 repères, tous dans tes valeurs reposées',
    texte: "Pas de course aujourd'hui : marche douce ou repos.",
  },
});
const pastHead = cardioHeaderText({
  nuit_du: '2026-12-19',
  etat_nuit: 'Récupéré',
  conclusion: {
    etat: 'En attente',
    pourquoi: 'nuit pas encore calculée',
    texte: "Si tu cours, le kilomètre test d'abord.",
  },
});

const out = {
  compactHr: cardioCompactBase({ cle: 'fc_sommeil', valeur: '56 bpm', base: '56 bpm' }),
  compactHrv: cardioCompactBase({ cle: 'vfc', valeur: '71 ms', base: '72 ms' }),
  compactSleep: cardioCompactBase({ cle: 'profond', valeur: '1 h 39', base: '1 h 04' }),
  compactRecharge: cardioCompactBase({ cle: 'recharge', valeur: '+72', base: '+66' }),
  restedLines: restedHead.children.map((c) => [c.tag, flattenText(c)]),
  cappedLines: cappedHead.children.map((c) => [c.tag, flattenText(c)]),
  pastLines: pastHead.children.map((c) => [c.tag, flattenText(c)]),
};
console.log(JSON.stringify(out));
""",
            ]
        )
        proc = subprocess.run([node, "-e", snippet], check=True, capture_output=True, text=True)
        result = json.loads(proc.stdout)
        self.assertEqual(result["compactHr"], "56")
        self.assertEqual(result["compactHrv"], "72")
        self.assertEqual(result["compactSleep"], "1 h 04")
        self.assertEqual(result["compactRecharge"], "+66")
        self.assertEqual(
            result["restedLines"],
            [["b", "Récupéré"], ["span", "Kilomètre test·20\u201330 min sous 140 bpm"]],
        )
        self.assertEqual(
            result["cappedLines"],
            [["b", "À ménager"], ["span", "Repos ou marche douce"]],
        )
        self.assertEqual(result["pastLines"][0], ["b", "Récupéré · nuit du 2026-12-19"])

    def test_last_run_view_is_drawn_like_the_day_view(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        source = RECOVERY_JS.read_text(encoding="utf-8")
        names = ("recoveryRow", "recoverySeries", "recoverySeriesBars")
        constants = re.findall(r"^const (?:RECOVERY|CARDIO)_\w+ = [\d.]+;\n", source, re.M)
        cardio = CARDIO_JS.read_text(encoding="utf-8")
        constants += re.findall(r"^const CARDIO_(?:BAR_GAP|MINI_BAR_MIN_WIDTH)_PX = \d+;\n", cardio, re.M)
        script = "".join(constants) + "\n".join(_js_function(source, name) for name in names)
        script += """
const drawn = [];
const cardioMiniBaseline = (chart, plot) => drawn.push(['base', plot.shape, plot.baseline, plot.yOf(plot.baseline)]);
const cardioMiniBars = (chart, plot) => drawn.push(['bars', plot.values, plot.litFrom, plot.barWidth]);
const recoveryIndexStubs = () => drawn.push(['stubs']);
const geometry = {width: 1100, height: 100, padTop: 0, padBottom: 100};
const block = {
  indice: [{v: 93}, {v: 100}, null, {v: 20}, {v: 80}, {v: 12}, {v: 50}, {v: 100}, {v: 49}, {v: 49}, null],
  lignes: [{cle: 'charge', serie: [20, 0, 26, 0, 20, 0, 0, 96, 0, 0, null], seuil: 30}],
};
recoverySeriesBars({}, {key: 'indice', block, geometry, today: 2, dayCount: 4});
recoverySeriesBars({}, {key: 'charge', block, geometry, today: 2, dayCount: 4});
recoverySeriesBars({}, {key: 'charge', block: {}, geometry: {...geometry, width: 121}, today: 2, dayCount: 4});
recoverySeriesBars({}, {key: 'indice', block: {indice: block.indice}, geometry: {...geometry, width: 121},
  today: 2, dayCount: 4});
console.log(JSON.stringify(drawn));
"""
        proc = subprocess.run([node, "-e", script], check=True, capture_output=True, text=True)
        index_base, index_bars, stubs, load_base, load_bars, *phone = json.loads(proc.stdout)
        self.assertEqual(index_base, ["base", "barres", 80, 20])
        self.assertEqual(index_bars[2:], [7, 34], "lit from the run on, as slim as the day view's bars")
        self.assertEqual(stubs, ["stubs"])
        self.assertEqual(load_base, ["base", "barres", 30, 68.75], "the highest load fills the drawing")
        self.assertEqual(load_bars[1][7], 96)
        self.assertEqual([entry[0] for entry in phone], ["base", "bars", "stubs"], "nothing without a reading")
        self.assertEqual(phone[1][3], 7, "the day view's gap between two bars")

    def test_last_run_view_has_the_header_and_figure_row_of_the_day_view(self) -> None:
        source = RECOVERY_JS.read_text(encoding="utf-8")
        header = _js_function(source, "recoveryHeader")
        self.assertIn("'haut cf-jour rc-tete'", header)
        self.assertIn("'cf-nuit-date'", header)
        self.assertNotIn("el(\n      'small'", header, "no capital letters above the title")
        self.assertIn("'cf-n-val'", _js_function(source, "recoveryCell"))
        self.assertNotIn(".cf-mini .j0", FITNESS_CSS.read_text(encoding="utf-8"), "no dashed line at the run")

    def test_bars_light_the_last_reading_or_every_one_from_a_given_day(self) -> None:
        bars = _js_function(CARDIO_JS.read_text(encoding="utf-8"), "cardioMiniBars")
        self.assertIn("const { litFrom = geometry.last } = geometry;", bars)
        self.assertIn("if (i >= litFrom)", bars)


if __name__ == "__main__":
    unittest.main()
