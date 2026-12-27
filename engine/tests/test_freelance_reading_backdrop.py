"""Freelance readings use the logo of their respective source."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FreelanceReadingBackdropTest(unittest.TestCase):
    def test_readings_get_their_own_source(self) -> None:
        script = r"""
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const pick = name => {
  const start = source.indexOf('function ' + name + '('), end = source.indexOf('\n}', start);
  if (start < 0 || end < 0) throw new Error(name + ' missing');
  return source.slice(start, end + 2);
};
let painted = [], classes = [];
const frame = {classList: {add: name => classes.push(name)}};
const ctx = {rkCardFrame: () => frame, rkHealthReadingGlow: () => null,
  rkRenderBrandIcon: name => name, rkPaintBackdrop: (node, url, options) => painted.push([node, url, options.logo])};
vm.createContext(ctx);
vm.runInContext(['rkDressPlainBlock', 'rkWrapPlainBlock', 'rkApplyFreelanceReadingBackdrop'].map(pick).join('\n'), ctx);
const wrapper = {querySelector: () => null, childNodes: [{}], appendChild() {}};
const check = (theme, type, title, expected) => {
  painted = []; classes = [];
  ctx.rkWrapPlainBlock(wrapper, {type, sur_titre: title}, {id: theme});
  if (expected ? painted.length !== 1 || painted[0][0] !== frame || painted[0][1] !== expected ||
      !painted[0][2] || !classes.includes('rk-freelance-reading-backdrop') ||
      classes.includes('rk-freelance-reading-activity') !== (title === "Lecture de l'activité")
      : painted.length !== 0)
    throw new Error('wrong backdrop');
};
check('freelance', 'analyse', "Lecture de l'activité",
  'https://www.gstatic.com/images/branding/product/2x/sheets_2020q4_48dp.png');
check('freelance', 'analyse', 'Lecture des missions', 'free-work.com');
check('sante', 'analyse', 'Lecture des missions', null);
check('sante', 'analyse', "Lecture de l'activité", null);
check('freelance', 'analyse', 'Autre', null);
check('freelance', 'autre', 'Lecture des missions', null);
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
