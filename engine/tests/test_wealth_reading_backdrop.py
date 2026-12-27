"""Backdrop mapping for the wealth, home loan and car loan reading frames."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT / "tests"))

from page_owner import OWNER_ENV  # noqa: E402

GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"


class WealthReadingBackdropTest(unittest.TestCase):
    def test_wealth_and_loan_readings_get_their_backdrops(self) -> None:
        script = r"""
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const sliceFn = name => {
  const start = source.indexOf(`function ${name}(`);
  const end = source.indexOf('\n}', start);
  if (start < 0 || end < 0) throw new Error(`${name} missing`);
  return source.slice(start, end + 2);
};
let painted = [], classes = [];
const frame = {classList: {add: name => classes.push(name)}};
const ctx = {
  rkCardFrame: () => frame,
  rkHealthReadingGlow: () => null,
  rkApplyFreelanceReadingBackdrop: () => {},
  rkApplyInboxBackdrop: () => {},
  rkRenderBrandIcon: name => name,
  rkPaintBackdrop: (node, url, options) => painted.push([node, url, options.logo]),
};
vm.createContext(ctx);
vm.runInContext(process.env.OWNER_JS, ctx);
vm.runInContext(['rkApplyWealthReadingBackdrop', 'rkDressPlainBlock', 'rkWrapPlainBlock']
  .map(sliceFn).join('\n'), ctx);
const wrapper = {querySelector: () => null, childNodes: [{}], appendChild() {}};
const run = (theme, type, title) => {
  painted = []; classes = [];
  ctx.rkWrapPlainBlock(wrapper, {type, sur_titre: title}, {id: theme});
  return {painted, classes};
};

const bilan = run('patrimoine', 'analyse', 'Lecture du patrimoine');
if (bilan.painted.length !== 0 || bilan.classes.join(',') !== 'rk-wealth-reading-bankin')
  throw new Error('wrong bilan backdrop: ' + JSON.stringify(bilan));

const maison = run('patrimoine', 'analyse', "Lecture de l'emprunt");
if (maison.painted.length !== 1 || maison.painted[0][0] !== frame ||
    maison.painted[0][1] !== 'credit-agricole.fr' || !maison.painted[0][2] ||
    maison.classes.join(',') !== 'rk-wealth-reading-backdrop')
  throw new Error('wrong home loan backdrop: ' + JSON.stringify(maison));

const voiture = run('patrimoine', 'analyse', 'Lecture du crédit voiture');
if (voiture.painted.length !== 1 || voiture.painted[0][0] !== frame ||
    voiture.painted[0][1] !== 'example.com' || !voiture.painted[0][2] ||
    voiture.classes.join(',') !== 'rk-car-loan-reading-backdrop')
  throw new Error('wrong car loan backdrop: ' + JSON.stringify(voiture));

for (const args of [
  ['sante', 'analyse', 'Lecture du patrimoine'],
  ['sante', 'analyse', "Lecture de l'emprunt"],
  ['sante', 'analyse', 'Lecture du crédit voiture'],
  ['patrimoine', 'analyse', 'Autre'],
  ['patrimoine', 'autre', 'Lecture du patrimoine'],
  ['patrimoine', 'autre', "Lecture de l'emprunt"],
  ['patrimoine', 'autre', 'Lecture du crédit voiture'],
]) {
  const res = run(...args);
  if (res.painted.length !== 0 || res.classes.length !== 0)
    throw new Error('unexpected backdrop for ' + JSON.stringify(args) + ': ' + JSON.stringify(res));
}
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, env=OWNER_ENV, check=True, capture_output=True, text=True)

    def test_css_defines_bankin_and_white_backed_mobilize(self) -> None:
        css = GLASS_CSS.read_text(encoding="utf-8")
        self.assertIn(":root body.rk .rk-cadre.rk-wealth-reading-bankin::before", css)
        self.assertIn(":root[data-theme='dark'] body.rk .rk-cadre.rk-wealth-reading-bankin::before", css)
        light_sel = ":root body.rk .rk-cadre.rk-car-loan-reading-backdrop::before {"
        dark_sel = ":root[data-theme='dark'] body.rk .rk-cadre.rk-car-loan-reading-backdrop::before {"
        light_mobilize = css.split(light_sel, 1)[1].split("}", 1)[0]
        dark_mobilize = css.split(dark_sel, 1)[1].split("}", 1)[0]
        self.assertIn("background-color: rgba(255, 255, 255,", light_mobilize)
        self.assertIn("background-color: rgba(255, 255, 255,", dark_mobilize)


if __name__ == "__main__":
    unittest.main()
