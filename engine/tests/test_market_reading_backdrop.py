"""The Revolut backdrop is applied only to the market reading."""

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


class MarketReadingBackdropTest(unittest.TestCase):
    def test_only_market_reading_gets_revolut(self) -> None:
        script = r"""
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const start = source.indexOf('function rkDressPlainBlock(');
const end = source.indexOf('\n}', source.indexOf('function rkWrapPlainBlock(', start));
if (start < 0 || end < 0) throw new Error('frame wrapper missing');
let painted = [], classes = [];
const frame = {classList: {add: name => classes.push(name)}};
const ctx = {rkCardFrame: () => frame, rkHealthReadingGlow: () => null,
  rkRenderBrandIcon: name => name, rkPaintBackdrop: (node, url, options) => painted.push([node, url, options.logo])};
vm.createContext(ctx); vm.runInContext(process.env.OWNER_JS, ctx);
vm.runInContext(source.slice(start, end + 2), ctx);
const wrapper = {querySelector: () => null, childNodes: [{}], appendChild() {}};
const check = (theme, type, title, expected) => {
  painted = []; classes = [];
  ctx.rkWrapPlainBlock(wrapper, {type, sur_titre: title}, {id: theme});
  if (expected ? painted.length !== 1 || painted[0][0] !== frame || painted[0][1] !== 'revolut.com' ||
      !painted[0][2] || !classes.includes('rk-market-reading-backdrop') : painted.length !== 0)
    throw new Error('wrong backdrop');
};
check('finances', 'analyse', 'Lecture des marchés', true);
check('sante', 'analyse', 'Lecture des marchés', false);
check('finances', 'analyse', 'Autre', false);
check('finances', 'autre', 'Lecture des marchés', false);
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, env=OWNER_ENV, check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
