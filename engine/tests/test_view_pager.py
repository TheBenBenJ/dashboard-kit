#!/usr/bin/env python3
"""The arrows of « Ta dernière activité » swap its figures and its map in place.

Offline: runs the shared pager and the card's assembly in node, over a small DOM.

python3 -I tests/test_view_pager.py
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

CONTROLS_JS = ROOT / "src" / "js" / "core" / "02d-controls.js"
COMPONENTS_JS = ROOT / "src" / "js" / "core" / "02-components.js"
RUNNING_JS = ROOT / "src" / "js" / "blocks" / "03e-running.js"

DOM_STUB = """
function el(tag, className, text) {
  const names = new Set((className || '').split(' ').filter(Boolean));
  const node = { tag, names, children: [], attributes: {}, textContent: text || '' };
  node.classList = {
    add(...added) { added.forEach(name => names.add(name)); },
    toggle(name, on) { if (on) names.add(name); else names.delete(name); },
    contains(name) { return names.has(name); },
  };
  node.append = (...added) => { node.children.push(...added); };
  node.insertBefore = (child) => { node.children.unshift(child); return child; };
  node.appendChild = (child) => { node.children.push(child); return child; };
  node.setAttribute = (name, value) => { node.attributes[name] = value; };
  return node;
}
const window = { fetch() {} };
const createIcon = (name) => el('svg', name);
const saved = {};
const sessionStorage = {
  getItem(key) { if (BLOCKED) throw new Error('blocked'); return saved[key] || null; },
  setItem(key, value) { if (BLOCKED) throw new Error('blocked'); saved[key] = value; },
};
"""

SCENARIO = """
const build = (withMap) => {
  const card = el('div');
  const parts = { header: el('div'), figures: el('div'), mapBox: withMap ? el('div') : null };
  runCardFillViews(card, parts);
  const nav = parts.header.children[0];
  const state = () => ({
    figures: !parts.figures.classList.contains('cachee') && !parts.figures.inert,
    map: Boolean(parts.mapBox) && !parts.mapBox.classList.contains('cachee') && !parts.mapBox.inert,
    icons: nav ? nav.children.map((button) => [button.textContent, button.children.length]) : [],
    labels: nav ? nav.children.map((button) => button.attributes['aria-label']) : [],
  });
  return { card, nav, state };
};
const first = build(true);
const steps = [first.state()];
first.nav.children[1].onclick({ stopPropagation() {} });
steps.push(first.state());
const rebuilt = build(true).state();
first.nav.children[1].onclick({ stopPropagation() {} });
steps.push(first.state());
first.nav.children[0].onclick({ stopPropagation() {} });
steps.push(first.state());
const bare = build(false);
console.log(JSON.stringify({ steps, rebuilt, bare: bare.state(), bareParts: bare.card.children.length }));
"""


def run_pager(*, storage_blocked: bool) -> dict:
    """Plays the clicks in node and returns the state after each one."""
    running = RUNNING_JS.read_text(encoding="utf-8")
    start = running.index("const RUN_VIEW_STORAGE_KEY")
    assembly = running[start : running.index("\n}\n", start) + 3]
    blocked = f"const BLOCKED = {json.dumps(storage_blocked)};"
    script = "\n".join(
        [
            blocked,
            DOM_STUB,
            *(path.read_text(encoding="utf-8") for path in (COMPONENTS_JS, CONTROLS_JS)),
            assembly,
            SCENARIO,
        ]
    )
    result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, check=False)
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is missing")
class ViewPagerTest(unittest.TestCase):
    def test_arrows_swap_figures_and_map_both_ways(self) -> None:
        steps = run_pager(storage_blocked=False)["steps"]
        self.assertEqual([step["figures"] for step in steps], [False, True, False, True])
        self.assertEqual([step["map"] for step in steps], [True, False, True, False], "arrives on the map")
        self.assertEqual(steps[0]["icons"], [["", 1]] * 2, "a drawn chevron, never an arrow character")
        self.assertEqual(steps[0]["labels"], ["Voir les chiffres"] * 2)
        self.assertEqual(steps[1]["labels"], ["Voir la carte"] * 2)

    def test_the_view_survives_a_page_reload(self) -> None:
        self.assertTrue(run_pager(storage_blocked=False)["rebuilt"]["figures"])

    def test_a_blocked_storage_only_loses_the_choice(self) -> None:
        result = run_pager(storage_blocked=True)
        self.assertTrue(result["steps"][1]["figures"])
        self.assertTrue(result["rebuilt"]["map"])

    def test_an_activity_without_route_has_no_arrow(self) -> None:
        result = run_pager(storage_blocked=False)
        self.assertEqual(result["bare"], {"figures": True, "map": False, "icons": [], "labels": []})
        self.assertEqual(result["bareParts"], 2)

    def test_a_record_is_a_trophy_on_the_line_of_the_hour(self) -> None:
        source = RUNNING_JS.read_text(encoding="utf-8")
        start = source.index("function runMarkRecord(")
        mark = source[start : source.index("\n}\n", start) + 3]
        script = (
            DOM_STUB
            + mark
            + """
const line = el('p', null, '15 h 10');
line.prepend = (...items) => { line.children = [...items, ...line.children]; };
runMarkRecord({ querySelector: (selector) => (selector.endsWith(' p') ? line : null) });
const [record, separator] = line.children;
console.log(JSON.stringify([record.title, record.children.map((child) => child.textContent), separator]));
"""
        )
        script = "const BLOCKED = false;" + script
        result = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), ["Record sur cette sortie", ["", "Record"], " · "])
        self.assertNotIn("rkStatusBadge('Record", source)

    def test_the_map_wears_the_blues_of_the_page_in_both_themes(self) -> None:
        css = (ROOT / "src" / "css" / "blocks" / "03-fitness.css").read_text(encoding="utf-8")
        for theme in ("sombre", "clair"):
            self.assertRegex(css, rf"\.rk-so-carte\.plan\.fond\.{theme} \{{\s*filter: [^;]*hue-rotate\(")

    def test_the_arrows_never_resize_the_card(self) -> None:
        for path in page_files("css"):
            for rule in re.findall(r"\.rk-vues > \.cachee \{([^}]*)\}", path.read_text(encoding="utf-8")):
                self.assertNotRegex(rule, r"height:|display: none|position:", path.name)

    def test_on_a_phone_the_figures_stay_as_low_as_the_map(self) -> None:
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        cases = r":root body\.rk \.rk-sortie \.rk-vues \.rk-kpis\.plat \.rk-kpi \{[^}]*min-height: 0 !important;"
        self.assertRegex(css, cases)
        drawing = r"\.rk-vues \.rk-kpi > :is\(\.rk-viz,[^{]*\{[^}]*position: absolute !important;[^}]*height: 26px"
        self.assertRegex(css, drawing)

    def test_the_views_fill_a_card_stretched_by_its_neighbour(self) -> None:
        css = (ROOT / "src" / "css" / "blocks" / "03-fitness.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.rk-damier \.rk-sortie > :is\(\.rk-vues, \.rk-so-inf\),[^}]*flex: 1 0 auto;")
        self.assertRegex(css, r"\[data-type='sortie_lecture'\] \.lecture > \.rk-kpis \{[^}]*flex: 1 0 auto;")
        self.assertRegex(css, r"\[data-type='sortie_lecture'\] \.rk-kpi \{\s*grid-template-rows: auto auto auto 1fr;")


if __name__ == "__main__":
    unittest.main()
