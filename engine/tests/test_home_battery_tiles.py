#!/usr/bin/env python3
"""Battery indicators of the Télécommande match the switch tiles.

Inside `#rk-batteries`, battery indicators share the `.maison-accs` grid and `.maison-acc-carte` horizontal glass tile
geometry (ring on the left, `.bt-corps` with short name + subtitle in the middle, percentage on the right). Offline:
reads the sources only and runs `batteryRing` in node.

python3 -I tests/test_home_battery_tiles.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME_JS = ROOT / "src" / "js" / "blocks" / "05-home-control.js"
DOM_UTILS_JS = ROOT / "src" / "js" / "core" / "00-dom-utils.js"
HOME_CSS = ROOT / "src" / "css" / "blocks" / "01-home.css"
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"

DOM_STUB = """
const document = {
  createElement(tag) {
    const vars = {};
    const node = {
      tag,
      className: '',
      dataset: {},
      children: [],
      textContent: '',
      title: '',
      style: { vars, setProperty(key, value) { vars[key] = String(value); } },
    };
    node.appendChild = (child) => node.children.push(child);
    node.insertBefore = (child, ref) => {
      const idx = node.children.indexOf(ref);
      if (idx === -1) node.children.push(child);
      else node.children.splice(idx, 0, child);
    };
    Object.defineProperty(node, 'firstChild', { get: () => node.children[0] || null });
    return node;
  },
  createElementNS(_ns, tag) {
    const vars = {};
    const style = { vars, setProperty(key, value) { vars[key] = String(value); } };
    const node = { tag, attributes: {}, dataset: {}, children: [], style };
    node.setAttribute = (key, value) => { node.attributes[key] = String(value); };
    node.appendChild = (child) => node.children.push(child);
    return node;
  },
};
const SVG_NAMESPACE = 'http://www.w3.org/2000/svg';
const createIcon = (name) => ({ tag: 'svg', icon: name });
const carFormatNumber = (value) => String(value);
const rkStatusBadge = (text, tone) => ({ tag: 'span', className: 'rk-etat', textContent: text, tone });
"""
FUNCTIONS = ("el", "svg", "batteryIcon", "batterySubtitle", "batteryArc", "batteryGlowLevel", "batteryRing")
CONSTANTS = (
    "HOME_BATTERY_MIN_ARC_PERCENT",
    "HOME_FULL_PERCENT",
    "HOME_BATTERY_RING_CENTER",
    "HOME_BATTERY_RING_RADIUS",
)


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _js_const(source: str, name: str) -> str:
    """The declaration line of a top-level JavaScript constant."""
    match = re.search(rf"^const {name} = .*?;\n", source, re.M)
    if not match:
        raise AssertionError(f"no constant {name}")
    return match.group(0)


def _eval_ring(device: dict[str, object], *, compact: bool = False) -> dict[str, object]:
    """Runs `batteryRing` in node on a stand-in DOM and returns the resulting node tree."""
    home = HOME_JS.read_text(encoding="utf-8")
    dom = DOM_UTILS_JS.read_text(encoding="utf-8")
    parts = [DOM_STUB]
    parts += [_js_const(home, name) for name in CONSTANTS]
    parts += [_js_function(dom if name in ("el", "svg") else home, name) for name in FUNCTIONS]
    code = f"console.log(JSON.stringify(batteryRing({json.dumps(device)}, {json.dumps({'compact': compact})})));"
    result = subprocess.run(["node", "-e", "".join(parts) + code], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def _css_block(css: str, selector: str) -> str:
    """Returns the declaration block of an exact CSS selector."""
    match = re.search(rf"{re.escape(selector)}\s*\{{([^}}]*)\}}", css)
    if not match:
        raise AssertionError(f"missing CSS rule: {selector}")
    return match.group(1)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class BatteryTileDomTest(unittest.TestCase):
    """`batteryRing` groups name and subtitle inside `.bt-corps` so tiles lay out horizontally or vertically."""

    def test_normal_charging_device_has_ring_level_and_body(self) -> None:
        node = _eval_ring(
            {
                "nom": "MacBook Pro",
                "court": "Mac",
                "type": "mac",
                "niveau": 88,
                "charge": True,
                "detail": "Relevé à 20 h 15",
            }
        )
        self.assertEqual(node["className"], "bt-an")
        self.assertEqual([child["className"] for child in node["children"]], ["bt-r", "bt-n", "bt-corps"])
        body_children = node["children"][2]["children"]
        self.assertEqual(
            [(c["tag"], c["className"], c["textContent"]) for c in body_children],
            [
                ("div", "bt-nom", "Mac"),
                ("small", "", "À 20 h 15"),
            ],
        )

    def test_a_low_battery_stays_green_without_a_label(self) -> None:
        """No « À recharger » label: the shade of green is enough."""
        low = {"nom": "Clavier", "type": "clavier", "niveau": 8, "alerte": "rouge", "detail": "Relevé à 20 h 15"}
        node = _eval_ring(low)
        arc = node["children"][0]["children"][0]["children"][1]
        self.assertEqual((node["dataset"], arc["dataset"], arc["style"]["vars"]), ({}, {}, {"--bt-vif": "0.08"}))
        self.assertEqual([c["textContent"] for c in node["children"][2]["children"]], ["Clavier", "À 20 h 15"])

    def test_low_fuel_keeps_its_alert_tone(self) -> None:
        node = _eval_ring({"nom": "Carburant", "type": "rk-carburant", "obj": "feu", "niveau": 10, "alerte": "rouge"})
        self.assertEqual(node["dataset"], {"ton": "rouge"})

    def test_compact_tile_keeps_name_and_level_only(self) -> None:
        """Only a low charging case is spelled out."""

        def body_texts(device: dict[str, object]) -> list[str]:
            return [c["textContent"] for c in _eval_ring(device, compact=True)["children"][2]["children"]]

        self.assertEqual(body_texts({"nom": "Clavier", "niveau": 80, "detail": "Relevé à 20 h 15"}), ["Clavier"])
        earbuds = {"nom": "AirPods", "niveau": 90, "boitier": 8, "detail": "Connecté · Boîtier 8 %"}
        self.assertEqual(body_texts(earbuds), ["AirPods"])
        self.assertEqual(body_texts({**earbuds, "alerte": "rouge"}), ["AirPods", "Boîtier 8 %"])

    def test_glow_variable_tracks_charge_and_skips_stale_or_absent(self) -> None:
        fresh = _eval_ring({"nom": "MacBook Pro", "court": "Mac", "type": "mac", "niveau": 88})
        stale = _eval_ring({"nom": "Clavier", "court": "Clavier", "type": "clavier", "niveau": 80, "perime": True})
        absent = _eval_ring({"nom": "Manette", "court": "Manette", "type": "manette", "niveau": None})
        self.assertEqual(fresh["style"]["vars"].get("--bt-niv"), "0.88")
        self.assertNotIn("--bt-niv", stale["style"]["vars"])
        self.assertNotIn("--bt-niv", absent["style"]["vars"])


class BatteryTileStyleTest(unittest.TestCase):
    """`#rk-batteries` uses the switch grid and horizontal glass tile while default `.bt-an` stays vertical for Car."""

    def test_batteries_grid_and_row_match_switches(self) -> None:
        css = HOME_CSS.read_text(encoding="utf-8")
        grid = _css_block(css, "body.rk #rk-batteries .bt-anneaux")
        for decl in ("display: grid", "repeat(auto-fill, minmax(230px, 1fr))", "gap: 12px"):
            with self.subTest(grid=decl):
                self.assertIn(decl, grid)
        tile = _css_block(css, "body.rk #rk-batteries .bt-an")
        for decl in ("flex-direction: row", "align-items: center", "gap: 12px", "padding: 12px 14px"):
            with self.subTest(tile=decl):
                self.assertIn(decl, tile)
        default_tile = _css_block(css, "body.rk .bt-an")
        self.assertIn("flex-direction: column", default_tile)

    def test_glass_layer_aligns_battery_tile_with_switch_tile(self) -> None:
        css = GLASS_CSS.read_text(encoding="utf-8")
        tile = _css_block(css, ":root body.rk #rk-batteries .bt-an")
        for decl in (
            "min-height: 72px",
            "border-radius: var(--r-lg)",
            "background: var(--v-glass)",
            "border-color: var(--v-rim)",
        ):
            with self.subTest(glass=decl):
                self.assertIn(decl, tile)
        glow = _css_block(css, ":root body.rk #rk-batteries .bt-an::before")
        for decl in ("--bt-niv", "--rk-vert", "box-shadow", "border:"):
            with self.subTest(glow=decl):
                self.assertIn(decl, glow)

    def test_phone_shows_two_compact_tiles_per_row_like_the_switches(self) -> None:
        """The batteries have the Home app's size, as the switches."""
        home = HOME_CSS.read_text(encoding="utf-8")
        phone = home[home.index("the size of the switches above") :]
        grid = _css_block(phone, "body.rk #rk-batteries .bt-anneaux")
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr))", grid)
        self.assertIn("width: 38px", _css_block(phone, "body.rk #rk-batteries .bt-r"))
        self.assertIn("grid-area: 2 / 2", _css_block(phone, "body.rk #rk-batteries .bt-n"))
        glass = GLASS_CSS.read_text(encoding="utf-8")
        tiles = re.findall(r":root body\.rk #rk-batteries \.bt-an \{([^}]*)\}", glass)
        self.assertIn("min-height: 62px", tiles[-1])


if __name__ == "__main__":
    unittest.main()
