#!/usr/bin/env python3
"""The refraction of the phone tab bar (src/js/core/04d-glass-lens.js): bent copies of the page along its rim.

CSS transforms only, no SVG displacement filter. The pure functions run in node.

python3 -I tests/test_glass_lens.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LENS_JS = (ROOT / "src/js/core/04d-glass-lens.js").read_text(encoding="utf-8")
BAR_CSS = (ROOT / "src/css/blocks/92-tab-bar.css").read_text(encoding="utf-8")
GLASS_CSS = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
BAR_HEIGHT_PX = 60


def _function(name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^(?:async )?function {name}\(.*?^}}\n", LENS_JS, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _node(expression: str) -> object:
    """Evaluates `expression` in node with the pure functions of the lens."""
    code = "".join(re.findall(r"^const LENS_(?:RIM|BEND|DEPTHS|RINGS|WRAP)_PX = .*;\n", LENS_JS, re.M))
    code += re.search(r"^const LENS_STILL =.*?;\n", LENS_JS, re.S | re.M).group(0)
    code += "".join(
        _function(name) for name in ("lensLooksAt", "lensBands", "lensBandsLookAt", "lensRings", "lensStyles")
    )
    code += f"console.log(JSON.stringify({expression}));"
    result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LensShapeTest(unittest.TestCase):
    """The rim bends towards the inside of the bar, the middle does not."""

    def setUp(self) -> None:
        self.bands = _node(f"lensBands({BAR_HEIGHT_PX})")

    def _seen(self, band: dict[str, float], line: float) -> float:
        """The line of the page that a band shows at a line of the bar."""
        return (line - band["shift"]) / band["scale"]

    def test_the_edge_looks_far_inside_and_the_inner_side_straight(self) -> None:
        self.assertEqual(_node("[lensLooksAt(0), lensLooksAt(20), lensLooksAt(30)]"), [26, 20, 30])

    def test_the_bands_cover_the_rim_only(self) -> None:
        spans = sorted((band["top"], band["top"] + band["height"]) for band in self.bands)
        self.assertEqual(spans, [(0, 3), (3, 10), (10, 20), (40, 50), (50, 57), (57, 60)])

    def test_neighbours_and_the_real_page_meet_on_the_same_line(self) -> None:
        upper, lower = self.bands[:3], self.bands[3:]
        for outer, inner in ((upper[0], upper[1]), (upper[1], upper[2])):
            self.assertAlmostEqual(self._seen(outer, inner["top"]), self._seen(inner, inner["top"]))
        for outer, inner in ((lower[0], lower[1]), (lower[1], lower[2])):
            self.assertAlmostEqual(self._seen(outer, outer["top"]), self._seen(inner, outer["top"]))
        self.assertAlmostEqual(self._seen(upper[2], 20), 20)
        self.assertAlmostEqual(self._seen(lower[2], 40), 40)

    def test_the_bottom_mirrors_the_top(self) -> None:
        for top, bottom in zip(self.bands[:3], self.bands[3:], strict=True):
            line = top["top"] + 1
            seen = self._seen(bottom, BAR_HEIGHT_PX - line)
            self.assertAlmostEqual(seen, BAR_HEIGHT_PX - self._seen(top, line))

    def test_no_band_reads_outside_the_bar(self) -> None:
        for band in self.bands:
            for line in (band["top"], band["top"] + band["height"]):
                self.assertTrue(0 <= self._seen(band, line) <= BAR_HEIGHT_PX)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LensRingsTest(unittest.TestCase):
    """The two round ends bend too, towards their centre."""

    def setUp(self) -> None:
        self.rings = _node(f"lensRings({BAR_HEIGHT_PX})")
        self.radius = BAR_HEIGHT_PX / 2

    def test_the_rings_go_from_the_edge_to_the_inner_side_of_the_rim(self) -> None:
        insets = [ring["inset"] for ring in self.rings]
        self.assertEqual(insets[0], 0)
        self.assertEqual(insets, sorted(set(insets)))
        self.assertLess(insets[-1], 20)

    def test_a_ring_shows_what_the_straight_bands_show_at_the_same_depth(self) -> None:
        # turned the other way round, a ring showed what lies outside the bar
        insets = [ring["inset"] for ring in self.rings]
        upper = _node(f"lensBands({BAR_HEIGHT_PX})")[:3]
        for ring, inner in zip(self.rings[:-1], insets[1:], strict=True):
            depth = (ring["inset"] + inner) / 2
            band = next(one for one in upper if one["top"] <= depth <= one["top"] + one["height"])
            seen = self.radius - (self.radius - depth) / ring["scale"]
            self.assertAlmostEqual(seen, (depth - band["shift"]) / band["scale"], delta=0.8)

    def test_a_ring_shows_nothing_nearer_to_the_edge_than_the_bands(self) -> None:
        # stretched along the rim, less than a pixel more made a patch cut straight where the end begins
        nearest = min(_node("LENS_DEPTHS_PX.map(lensLooksAt)"))
        for ring in self.rings[:-1]:
            seen = self.radius - (self.radius - ring["inset"]) / ring["scale"]
            self.assertGreaterEqual(round(seen, 6), round(nearest, 6))

    def test_the_page_grows_towards_the_edge_and_is_itself_inside(self) -> None:
        scales = [ring["scale"] for ring in self.rings]
        self.assertEqual(scales, sorted(scales, reverse=True))
        self.assertEqual(scales[-1], 1)


_FAKE_PAGE = """
class SVGElement {}
const Node = { TEXT_NODE: 3 };
const box = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height });
const node = (name, rect, look = {}, children = []) => ({
  name, children, childNodes: children, clientLeft: 0, clientTop: 0,
  getBoundingClientRect: () => rect,
  look: { display: 'block', transform: 'none', ...look },
  cloneNode() {
    const pins = {};
    return { name, pins, parts: [], appendChild(part) { this.parts.push(part); },
      style: { pins, setProperty(key, value) { pins[key] = value; }, get display() { return pins.display; } } };
  },
});
const getComputedStyle = (one, pseudo) => (pseudo ? { content: 'none' } : one.look);
const lensCopy = (child, reach) => {
  const copy = child.cloneNode();
  if (lensIsBeside(child, reach)) copy.style.setProperty('display', 'none');
  return copy;
};
const reach = { left: 0, right: 30 };
"""


def _pinning(expression: str) -> object:
    """Evaluates `expression` in node with the functions that pin the narrow copy, over a fake page."""
    code = _FAKE_PAGE + re.search(r"^const LENS_WRAP_PX = .*;\n", LENS_JS, re.M).group(0)
    code += "".join(_function(name) for name in ("lensIsBeside", "lensCanPin", "lensPin", "lensPinned"))
    code += f"console.log(JSON.stringify({expression}));"
    result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LensNarrowCopyTest(unittest.TestCase):
    """A round end holds only what passes under it, each element pinned where the page shows it."""

    ROW = (
        "node('row', box(10, 100, 300, 50), { display: 'grid' }, "
        "[node('logo', box(20, 107, 36, 36)), node('amount', box(250, 110, 50, 20))])"
    )

    def test_an_element_keeps_its_place_and_its_size(self) -> None:
        copy = _pinning(f"lensPinned({self.ROW}, box(10, 100, 300, 50), reach)")
        self.assertEqual(copy["pins"]["position"], "relative", "its children are placed from it")
        logo = copy["parts"][0]["pins"]
        self.assertEqual((logo["left"], logo["top"], logo["height"]), ("10px", "7px", "36px"))
        # in a grid, a pinned element would start from its cell, 16 px away
        self.assertEqual(logo["grid-area"], "auto")

    def test_what_lies_beside_stays_as_a_hidden_element(self) -> None:
        copy = _pinning(f"lensPinned({self.ROW}, box(10, 100, 300, 50), reach)")
        self.assertEqual(copy["parts"][1]["pins"], {"display": "none"})

    def test_words_and_turned_elements_are_not_pinned_unless_beside(self) -> None:
        def pinned(left: int, look: str) -> object:
            return _pinning(f"lensCanPin(node('a', null, {{}}, [node('b', box({left}, 0, 9, 9), {look})]), reach)")

        self.assertTrue(pinned(5, "{}"))
        self.assertFalse(pinned(5, "{ display: 'inline' }"))
        self.assertFalse(pinned(5, "{ transform: 'matrix(0, 1, -1, 0, 0, 0)' }"))
        self.assertTrue(pinned(200, "{ transform: 'matrix(0, 1, -1, 0, 0, 0)' }"))

    def test_an_element_without_a_box_is_where_its_children_are(self) -> None:
        def beside(left: int) -> object:
            wrapper = f"node('a', box(0, 0, 0, 0), {{ display: 'contents' }}, [node('b', box({left}, 0, 9, 9))])"
            return _pinning(f"lensIsBeside({wrapper}, reach)")

        self.assertFalse(beside(5))
        self.assertTrue(beside(200))


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LensShiftedScreenTest(unittest.TestCase):
    """The bar left mid-screen by the iPhone's keyboard: plain glass while the page is shifted."""

    def _panes(self, offset_top: float, take: str) -> object:
        code = f"""
const LENS_REACH_PX = 600, LENS_BEND_PX = 26, RK_VIEWPORT_SLACK_PX = 1;
const window = {{ scrollY: 0, visualViewport: {{ offsetTop: {offset_top} }} }};
const taken = {{ source: {{ getBoundingClientRect: () => ({{ left: 13, top: 700, height: 40 }}) }}, scroll: 0,
  bar: {{ left: 13, top: 800 }}, offset: {{ x: 0, y: 0 }} }};
const pane = (take) => ({{ frame: {{ style: {{}} }}, parts: [{{ take, sheet: {{ style: {{}} }} }}] }});
const lens = {{ panes: [pane(taken), pane({take})] }};
"""
        code += "".join(_function(name) for name in ("lensScreenShifted", "lensPlaceOf", "lensPlace"))
        code += "lensPlace(lens); console.log(JSON.stringify([...lens.panes.map((v) => v.frame.style.visibility),"
        code += " lens.away]));"
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        return json.loads(result.stdout)

    def test_the_copies_go_away_while_the_page_is_shifted(self) -> None:
        self.assertEqual(self._panes(0, "taken"), ["", "", False])
        self.assertEqual(self._panes(358, "taken"), ["hidden", "hidden", True])

    def test_a_pane_without_its_copies_waits_alone(self) -> None:
        self.assertEqual(self._panes(0, "null"), ["", "hidden", True])

    def test_the_glass_is_emptied_in_the_background(self) -> None:
        self.assertIn("document.hidden ? lensEmpty(lens) : lensSchedule(lens)", LENS_JS)

    def test_nothing_in_the_lens_asks_for_a_graphics_layer(self) -> None:
        rules = re.findall(r"[^{}]*lens[^{}]*\{([^{}]*)\}", BAR_CSS + GLASS_CSS)
        self.assertGreaterEqual(len(rules), 5)
        code = re.sub(r"/\*.*?\*/", "", LENS_JS, flags=re.S).replace("transform.startsWith('matrix3d')", "")
        for layer in ("translateZ", "translate3d", "matrix3d", "filter:", "opacity"):
            self.assertNotIn(layer, "".join(rules) + code)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LensStylesTest(unittest.TestCase):
    """The page's sheet reaches the copy, whose tree has neither `html` nor `body`."""

    def test_root_and_body_become_the_wrappers(self) -> None:
        css = ":root[data-theme='dark'] body.rk .a{x:y}\nbody::before{x:y}html,body{x:y}"
        self.assertEqual(
            _node(f"lensStyles({json.dumps(css)})"),
            ".rk-lens-root[data-theme='dark'] rk-lens-body.rk .a{x:y}\n"
            "rk-lens-body::before{x:y}.rk-lens-root,rk-lens-body{x:y}",
        )

    def test_class_names_that_contain_the_words_are_kept(self) -> None:
        css = ".tbody .my-body{x:y} .rk-html{x:y}"
        self.assertEqual(_node(f"lensStyles({json.dumps(css)})"), css)

    def test_what_moves_or_looks_behind_is_left_out(self) -> None:
        css = (
            ".a{color:red;-webkit-backdrop-filter:blur(2px)!important;backdrop-filter:blur(2px);top:0}"
            ".b{ animation: spin 1s infinite; will-change: transform }.c{transition-delay:1s;left:0}"
        )
        kept = re.sub(r"[\s;]", "", str(_node(f"lensStyles({json.dumps(css)})")))
        self.assertEqual(kept, ".a{color:redtop:0}.b{}.c{left:0}")

    def test_a_support_query_is_kept(self) -> None:
        css = "@supports (backdrop-filter:blur(1px)){.a{x:y}}"
        self.assertEqual(_node(f"lensStyles({json.dumps(css)})"), css)

    def test_the_fonts_are_left_out(self) -> None:
        css = "@font-face { font-family: A; src: url(data:font/woff2;base64,AA==) }.a{x:y}"
        self.assertEqual(_node(f"lensStyles({json.dumps(css)})"), ".a{x:y}")


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LensSheetTest(unittest.TestCase):
    """« Là, ça ne marche plus du tout »: in production, the lens had no rules.

    Production links to the style sheet, the lens only read the `<style>`: its copies covered the whole bar.
    """

    def _attach(self, *, position: str = "absolute", status: int = 200, bars: int = 1) -> dict[str, object]:
        """Attaches the lens on a page with a `<style>` and a linked sheet; returns what the page ends up with."""
        code = f"""
let glassLens = null, lensSheet = null;
const LENS_SCREEN = '';
const LENS_STILL = ['animation'];
const kept = [], errors = [], fetched = [];
console.error = (error) => errors.push(error.message);
class CSSStyleSheet {{ replaceSync(css) {{ this.css = css; }} }}
const node = () => ({{ setAttribute() {{}}, appendChild: (child) => child, attachShadow: () => node(),
  remove() {{ kept.splice(kept.indexOf(this), 1); }} }});
const el = node;
const lensPanes = () => [{{ frame: node() }}];
const lensBindPage = () => {{}}, lensFit = () => {{}}, lensSchedule = () => {{}};
const getComputedStyle = () => ({{ position: '{position}' }});
const window = {{ matchMedia: () => ({{ matches: true }}) }};
const document = {{ querySelectorAll: (selector) => [
  {{ of: 'style', textContent: 'body{{a:b}}' }},
  {{ of: 'link[rel="stylesheet"]', href: '/assets/app.1.css' }},
].filter((sheet) => selector.split(', ').includes(sheet.of)) }};
const fetch = async (url) => {{
  fetched.push(url);
  return {{ ok: {status} === 200, status: {status}, text: async () => ':root{{c:d}}' }};
}};
const capsule = {{ isConnected: true, attachShadow() {{}}, prepend: (host) => kept.push(host) }};
"""
        names = ("lensStyles", "lensPageRules", "lensReadSheet", "lensAttach", "rkAttachGlassLens")
        code += "".join(_function(name) for name in names)
        code += f"""
(async () => {{
  for (let bar = 0; bar < {bars}; bar++) await rkAttachGlassLens(capsule);
  await rkAttachGlassLens({{ ...capsule, isConnected: false }});
  const css = lensSheet && (await lensSheet.catch(() => ({{}}))).css;
  console.log(JSON.stringify({{ css, shown: kept.length, lens: !!glassLens, errors, fetched: fetched.length }}));
}})();"""
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        return json.loads(result.stdout)

    def test_the_linked_sheet_is_read_like_the_one_in_the_page(self) -> None:
        page = self._attach()
        self.assertEqual(page["css"], "rk-lens-body{a:b}\n.rk-lens-root{c:d}")
        self.assertEqual((page["shown"], page["lens"], page["errors"]), (1, True, []))

    def test_the_sheet_is_read_once_and_a_bar_already_replaced_gets_no_lens(self) -> None:
        page = self._attach(bars=3)
        self.assertEqual((page["fetched"], page["shown"]), (1, 3))

    def test_copies_without_their_rules_are_never_shown(self) -> None:
        page = self._attach(position="static")
        self.assertEqual((page["shown"], page["lens"]), (0, False))
        self.assertEqual(page["errors"], ["The glass of the tab bar has no style sheet"])

    def test_a_sheet_that_cannot_be_read_leaves_the_plain_glass_and_is_asked_again(self) -> None:
        page = self._attach(status=404)
        self.assertEqual((page["shown"], page["lens"], page["fetched"]), (0, False, 2))
        self.assertEqual(page["errors"], ["/assets/app.1.css: HTTP 404"] * 2)

    def test_the_sheet_that_production_serves_keeps_the_rules_of_the_lens(self) -> None:
        """Production serves the rules without comments nor indentation: the wrappers must still be found there."""
        sys.path.insert(0, str(ROOT))
        from build.shell_assets import build_shell_assets

        shell = build_shell_assets(ROOT)
        self.assertIn(f'<link rel="stylesheet" href="{shell.css_path}">'.encode(), shell.shell_html_bytes)
        with tempfile.TemporaryDirectory() as folder:
            served = Path(folder) / "app.css"
            served.write_bytes(shell.css_bytes)
            css = str(_node(f"lensStyles(require('fs').readFileSync({json.dumps(str(served))}, 'utf8'))"))
        rules = " ".join(css.split())
        self.assertIn(".rk-lens-band, .rk-lens-ring) { position: absolute; overflow: hidden; }", rules)
        self.assertNotRegex(css, r"(?m)^\s*(?::root|body|html)\b")
        self.assertNotRegex(css, r"(?m)^\s*(?:-webkit-)?backdrop-filter:")


class LensWiringTest(unittest.TestCase):
    """What would bend the page wrongly, or let the copies disturb it."""

    def test_no_svg_filter_nor_mask(self) -> None:
        code = re.sub(r"/\*.*?\*/", "", LENS_JS, flags=re.S)
        for forbidden in ("feDisplacementMap", "feImage", "svg(", ".filter", "mask"):
            self.assertNotIn(forbidden, code)
        self.assertNotRegex(BAR_CSS, r"(?<!-)filter: url\(|mask")

    def test_the_copies_are_out_of_reach_of_the_page_queries(self) -> None:
        self.assertIn("host.attachShadow({ mode: 'open' })", LENS_JS)
        self.assertIn("host.inert = true;", LENS_JS)
        self.assertIn("'iframe, video, audio, script'", LENS_JS)

    def test_a_copy_scrolls_and_pins_nothing(self) -> None:
        self.assertIn("lensFlatten(first.sheet);", LENS_JS)

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_a_row_scrolled_sideways_is_noted_even_when_it_is_the_copied_element(self) -> None:
        code = (
            _function("lensKeepScrolls")
            + """
const node = (scrollLeft, ...inner) => ({ scrollLeft, dataset: {}, querySelectorAll: () => inner });
const copy = node(0, node(0), node(0));
lensKeepScrolls(node(150, node(0), node(40)), copy);
console.log(JSON.stringify([copy, ...copy.querySelectorAll()].map((one) => one.dataset.lensScroll ?? null)));"""
        )
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(json.loads(result.stdout), ["150", None, "40"])

    def test_a_refresh_is_spread_over_frames_and_waits_for_the_scroll_to_end(self) -> None:
        work = _function("lensWork")
        self.assertIn("if (!lens.following && performance.now() > lensTapUntil) {", work)
        self.assertIn("requestAnimationFrame(turn);", work)

    def test_the_middle_of_the_bar_shows_the_real_page(self) -> None:
        wrappers = re.search(
            r":host > \.rk-lens-root,\s+:host > \.rk-lens-root > rk-lens-body\.rk \{([^}]*)\}", BAR_CSS
        )
        self.assertIsNotNone(wrappers)
        self.assertIn("display: contents;", wrappers.group(1))


if __name__ == "__main__":
    unittest.main()
