#!/usr/bin/env python3
"""The treatments card uses the bundled official Carte Vitale image offline."""

from __future__ import annotations

import base64
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

from build.assemble import assemble_template  # noqa: E402
from build.shell_assets import build_shell_assets  # noqa: E402


class CarteVitaleBackdropTest(unittest.TestCase):
    @needs("assets/brands/carte-vitale.webp")
    def test_logo_is_bundled_in_both_page_formats(self) -> None:
        image = base64.b64encode((ROOT / "assets/brands/carte-vitale.webp").read_bytes()).decode("ascii")
        self.assertIn(image, assemble_template(ROOT))
        self.assertIn(image.encode(), build_shell_assets(ROOT).js_bytes)

    def test_treatments_backdrop_uses_carte_vitale(self) -> None:
        script = """
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const start = source.indexOf('function rkPaintPharmacyBackdrop('), end = source.indexOf('\\n}', start);
if (start < 0 || end < 0) throw new Error('helper missing');
const painted = [], frame = {};
const ctx = {rkRenderBrandIcon: name => name,
  rkPaintBackdrop: (node, url, options) => painted.push([node, url, options.logo])};
vm.createContext(ctx); vm.runInContext(source.slice(start, end + 2), ctx);
ctx.rkPaintPharmacyBackdrop(frame);
if (painted.length !== 1 || painted[0][0] !== frame || painted[0][1] !== 'carte-vitale' ||
    !painted[0][2]) throw new Error('wrong backdrop');
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)

    def test_pacing_overview_layout(self) -> None:
        """Reading, today, programme, follow-up with the doctor dossier last.

        A missing card leaves its neighbour alone in full width; an emptied wrapper goes away.
        """
        script = """
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('src/js/blocks/03a1-pacing-overview.js', 'utf8');
const ALL = ['analyse', 'pacing_jour', 'pacing_journee', 'pacing_traitements', 'pacing_frise',
  'pacing_palier', 'pacing_dossier'];
function run(types) {
  let rows = null, first = null;
  const removed = [];
  const node = (_, name, text) => ({name, text, children: [], append(...items) {this.children.push(...items)},
    appendChild(item) {this.children.push(item)}});
  const band = {classList: {add() {}}, replaceChildren: (...items) => { rows = items; }};
  const cards = Object.fromEntries(types.map(type => [type, {name: type, closest: () =>
    ({querySelector: () => null, remove: () => removed.push(type)})}]));
  const section = {prepend: item => { first = item; }, querySelector: sel => {
    if (sel.includes('kpis')) return band;
    return cards[/data-type="(\\w+)"/.exec(sel)[1]] || null;
  }};
  const ctx = {briefs: [{}], dayIndex: 0, rkFindBlockByType: () => null,
    rkMiniSparkline: () => null, rkKpiBanner: () => ({name: 'figures'}), el: node};
  vm.createContext(ctx);
  vm.runInContext(source, ctx);
  const skies = [];
  ctx.pacingRecoveryCard = () => ({name: 'recovery', classList: {add: sky => skies.push(sky)}});
  const light = {ico: 'rk-batterie', libelle: 'Feu', visuel: {dates: ['2026-12-21']}};
  ctx.pacingOverview(section, {blocs: [{type: 'kpis', items: [light]}]});
  assert.equal(first, band);
  assert.deepEqual(skies, ['rk-sky-night']);
  assert.deepEqual(removed.sort(), [...types].sort());
  return rows.map(row => row.text || [row.name, ...row.children.map(card => card.name)].join(' '));
}
assert.deepEqual(run(ALL), [
  'pc-row analyse',
  'Aujourd’hui',
  'pc-row pair pacing_jour recovery',
  'pc-row pair heart pacing_journee pc-daily-kpis',
  'Ton programme',
  'pc-row pacing_palier',
  'Ton suivi',
  'pc-row pair pacing_traitements pacing_frise',
  'pc-row pacing_dossier',
]);
assert.deepEqual(run(['pacing_frise', 'pacing_dossier']), [
  'Aujourd’hui', 'pc-row recovery', 'pc-row pc-daily-kpis',
  'Ton suivi', 'pc-row pacing_frise', 'pc-row pacing_dossier']);
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, text=True)

    def test_pacing_reading_is_drawn_like_the_training_reading(self) -> None:
        script = """
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('src/js/blocks/01e-analysis-charts.js', 'utf8');
const start = source.indexOf('function analysisPacingAsTraining('), end = source.indexOf('\\n}', start);
const ctx = {}; vm.createContext(ctx); vm.runInContext(source.slice(start, end + 2), ctx);
const block = {sur_titre: 'Lecture du pacing', feu: 'rouge', titre: 'Feu rouge : repos',
  points: [{titre: 'Charge.', viz: {type: 'barres'}}]};
const copy = ctx.analysisPacingAsTraining(block);
assert.equal(copy.feu, null);
assert.equal(copy.points[0].viz, null);
assert.equal(block.points[0].viz.type, 'barres');
assert.equal(copy.titre, 'Feu rouge : repos');
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, text=True)


if __name__ == "__main__":
    unittest.main()
