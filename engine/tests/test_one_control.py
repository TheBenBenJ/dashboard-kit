#!/usr/bin/env python3
"""One drawing per small control.

`rkButton`, `rkStepButtons`, `rkCrossButton`, `rkMiniSegments`, `rkMiniSwitch`, `rkSearchField` and `rkEmptyState` are
the only builders, `08-controls.css` alone draws what is not a text button: these tests refuse a copy written by hand.

python3 -I tests/test_one_control.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

CONTROLS_JS = "02d-controls.js"
CONTROLS_CSS = "08-controls.css"
VIZ_JS = "05-viz.js"

# What a screen may never set again on a shared control: it places the control, it does not redraw it.
LOOK = re.compile(r"^\s*(?:background(?:-color)?|box-shadow|border(?:-color|-radius)?|font(?:-size|-weight)?):", re.M)
SHARED = re.compile(r"\.(?:rk-step|rk-f-x|rk-search|rk-choices|rk-choice(?:-li|-tx|-mark|-pic)?|vide)(?=$|[:\s])")

HARNESS = """
const fs = require('fs'), vm = require('vm');
const el = (tag, name, text) => ({ tag, className: name || '', textContent: text || '', children: [], attributes: {},
  setAttribute(key, value) { this.attributes[key] = value; },
  appendChild(child) { this.children.push(child); return child; } });
const ctx = { el, rkSvg: glyph => glyph, RK_GLYPHS: { cross: 'cross' },
  createIcon: name => el('svg', 'ico ' + name),
  rkButton: (text, options) => ({ text, ...options, names: [],
    classList: { add(...names) { this.names = names; } } }) };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/core/02d-controls.js', 'utf8'), ctx);
const steps = [];
let stopped = 0;
const arrows = ctx.rkStepButtons({ labels: ['Avant', 'Après'], onStep: step => steps.push(step) });
arrows.forEach(arrow => arrow.onClick(arrow, { stopPropagation() { stopped += 1; } }));
const cross = ctx.rkCrossButton('Fermer', () => {});
const empty = ctx.rkEmptyState('Rien', 'li');
const picked = [];
const choices = ctx.rkChoiceList([
  { title: 'Automatique', subtitle: 'par défaut', selected: true, onSelect: () => picked.push('auto') },
  { picture: 'agenda', title: 'Remboursé', selected: false, onSelect: () => picked.push('done') },
], { label: 'Remboursement' });
choices.children[1].children[0].onclick();
console.log(JSON.stringify({ steps, stopped, labels: arrows.map(arrow => [arrow.text, arrow.icon, arrow.ariaLabel]),
  cross: [cross.type, cross.attributes['aria-label'], cross.innerHTML], empty: [empty.tag, empty.textContent],
  choices: {
    role: choices.attributes.role,
    label: choices.attributes['aria-label'],
    rows: choices.children.map(li => {
      const btn = li.children[0];
      return {
        role: btn.attributes.role,
        checked: btn.attributes['aria-checked'],
        hasMark: btn.children.some(child => child.className === 'rk-choice-mark'),
        hasPic: btn.children.some(child => child.className === 'rk-choice-pic'),
      };
    }),
    picked,
  } }));
"""


def _found(pattern: str, *owners: str) -> list[str]:
    """Every match in the JavaScript sources, comments and the files that own the builder excepted."""
    found = []
    for path in page_files("js"):
        if path.name in owners:
            continue
        code = re.sub(r"/\*.*?\*/|^\s*//[^\n]*", "", path.read_text(encoding="utf-8"), flags=re.S | re.M)
        found += [f"{path.name}: {match.group(0)}" for match in re.finditer(pattern, code)]
    return found


def _redrawn() -> list[str]:
    """The rules outside the controls' own file that end on a shared control and change its look."""
    found = []
    for path in page_files("css"):
        if path.name == CONTROLS_CSS:
            continue
        css = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            last = [selector.split()[-1] for selector in selectors.split(",") if selector.split()]
            if any(SHARED.match(part) for part in last) and LOOK.search(body):
                found.append(f"{path.name}: {selectors.strip()}")
    return found


class OneControlTest(unittest.TestCase):
    """The builders, and what nothing else may do."""

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_the_builders(self) -> None:
        done = subprocess.run(["node", "-e", HARNESS], cwd=ROOT, check=True, capture_output=True, text=True)
        built = json.loads(done.stdout)
        self.assertEqual((built["steps"], built["stopped"]), ([-1, 1], 2))
        self.assertEqual(built["labels"], [["", "chevron", "Avant"], ["", "chevron", "Après"]])
        self.assertEqual(built["cross"], ["button", "Fermer", "cross"])
        self.assertEqual(built["empty"], ["li", "Rien"])
        self.assertEqual(built["choices"]["role"], "radiogroup")
        self.assertEqual(built["choices"]["label"], "Remboursement")
        self.assertEqual(
            built["choices"]["rows"],
            [
                {"role": "radio", "checked": "true", "hasMark": True, "hasPic": False},
                {"role": "radio", "checked": "false", "hasMark": False, "hasPic": True},
            ],
        )
        self.assertEqual(built["choices"]["picked"], ["done"])

    def test_no_button_is_drawn_by_hand(self) -> None:
        by_hand = r"el\(\s*'(?:button|a)',\s*'(?:[^']* )?(?:rk-btn|rond|rk-li-act|rk-step|fleche)(?: [^']*)?'"
        self.assertEqual(_found(by_hand, VIZ_JS), [], "use rkButton, rkRowAction or rkStepButtons")
        self.assertEqual(_found(r"'[‹›×✕]'"), [], "use rkStepButtons or rkCrossButton")
        self.assertEqual(_found(r"'rk-f-x'", CONTROLS_JS), [], "use rkCrossButton")

    def test_no_segment_switch_nor_search_is_built_by_hand(self) -> None:
        self.assertEqual(_found(r"'maison-switch", VIZ_JS), [], "use rkMiniSwitch")
        self.assertEqual(_found(r"type = 'search'|type: 'search'", VIZ_JS), [], "use rkSearchField")
        self.assertEqual(_found(r"\b\w*[sS]eg\w*\.appendChild\(\s*el\('button'"), [], "use rkMiniSegments")

    def test_an_empty_state_has_one_builder(self) -> None:
        by_hand = r"el\(\s*'(?:p|li|span|small|div)',\s*'(?:[\w-]+ )?(?:rk-pc-)?vide'"
        allowed = [found for found in _found(by_hand, CONTROLS_JS) if "'carte vide'" not in found]
        self.assertEqual(allowed, [], "use rkEmptyState")

    def test_a_screen_places_a_control_without_redrawing_it(self) -> None:
        self.assertEqual(_redrawn(), [], "the look of a control is in core/08-controls.css")

    def test_no_choice_list_or_legacy_sheet_picker_by_hand(self) -> None:
        self.assertEqual(_found(r"'rk-choice(?:s|-li|-mark)?'", CONTROLS_JS), [], "use rkChoiceList or rkChoiceRow")
        legacy = r"\b(?:bk-acts|bk-pick(?:-m)?|bk-coche|rk-feuille-p|tk-f-pied)\b"
        self.assertEqual(_found(legacy), [], "use rkChoiceList and the canonical sheet footer")
        css_hits = [
            f"{path.name}: {match.group(0)}"
            for path in page_files("css")
            for match in re.finditer(legacy, re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S))
        ]
        self.assertEqual(css_hits, [], "legacy sheet picker/footer CSS classes are retired")


if __name__ == "__main__":
    unittest.main()
