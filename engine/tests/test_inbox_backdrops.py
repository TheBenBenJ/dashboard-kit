"""Inbox frames use the correct app logos without changing other sections."""

from __future__ import annotations

import base64
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

from build.assemble import assemble_template  # noqa: E402
from build.shell_assets import build_shell_assets  # noqa: E402


class InboxBackdropTest(unittest.TestCase):
    def test_inbox_frames_use_the_correct_app(self) -> None:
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
const ctx = {rkCardFrame: () => frame, rkHealthReadingGlow: () => null, RK_READING_TITLE: 'Lecture du jour',
  rkRenderBrandIcon: name => name, rkPaintBackdrop: (node, url, options) => painted.push([node, url, options.logo])};
vm.createContext(ctx);
vm.runInContext(['rkDressPlainBlock', 'rkWrapPlainBlock', 'rkApplyInboxBackdrop'].map(pick).join('\n'), ctx);
const wrapper = {querySelector: () => null, childNodes: [{}], appendChild() {}};
const check = (theme, block, expected) => {
  painted = []; classes = [];
  ctx.rkWrapPlainBlock(wrapper, block, {id: theme});
  if (expected ? painted.length !== 1 || painted[0][0] !== frame || painted[0][1] !== expected ||
      !painted[0][2] || !classes.includes('rk-inbox-backdrop') : painted.length !== 0)
    throw new Error('wrong backdrop');
};
const gmail = 'https://ssl.gstatic.com/ui/v1/icons/mail/logo_loading_2x.png';
check('a-traiter', {type: 'analyse'}, gmail);
check('a-traiter', {type: 'analyse', sur_titre: 'Lecture du jour'}, gmail);
check('a-traiter', {type: 'items', titre: 'Mails et messages'}, null);
check('sante', {type: 'analyse', sur_titre: 'Lecture du jour'}, null);
check('a-traiter', {type: 'analyse', sur_titre: 'Autre'}, null);
check('a-traiter', {type: 'items', titre: 'Autre'}, null);
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)

    @needs("assets/brands/apple-messages.jpg")
    def test_messages_icon_is_bundled_in_both_page_formats(self) -> None:
        asset = base64.b64encode((ROOT / "assets/brands/apple-messages.jpg").read_bytes()).decode("ascii")
        self.assertIn(asset, assemble_template(ROOT))
        self.assertIn(asset.encode(), build_shell_assets(ROOT).js_bytes)


if __name__ == "__main__":
    unittest.main()
