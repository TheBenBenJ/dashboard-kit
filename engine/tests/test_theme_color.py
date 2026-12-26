#!/usr/bin/env python3
"""The colour iOS paints around the notch follows the Dashboard's mode, not the phone's.

The two `theme-color` metas followed `prefers-color-scheme` (the phone's mode) and never changed with the Dashboard's
own switch. Now one meta, set by the boot script from the saved mode and by `rkSyncThemeColor` on every switch, holds
the page's base colour (`95-verre.css`), picked from the ambient background at the top of a phone, so the notch band
meets no edge. Offline.

python3 -I tests/test_theme_color.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "brief-template.html"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _base_colours() -> dict[str, str]:
    """The page's base colour per mode, as `95-verre.css` paints `html`."""
    css = GLASS_CSS.read_text(encoding="utf-8")
    light = re.search(r":root:has\(> body\.rk\) \{[^}]*background: (#[0-9a-f]{6}) !important;", css)
    dark = re.search(r":root\[data-theme='dark'\]:has\(> body\.rk\) \{\s*background: (#[0-9a-f]{6}) !important;", css)
    assert light and dark
    return {"light": light.group(1), "dark": dark.group(1)}


class TemplateTest(unittest.TestCase):
    """One meta, right after the boot script, set from the saved mode."""

    def setUp(self) -> None:
        self.html = TEMPLATE.read_text(encoding="utf-8")

    def test_a_single_theme_color_without_media_query(self) -> None:
        metas = re.findall(r"<meta name=\"theme-color\"[^>]*>", self.html)
        self.assertEqual(metas, [f'<meta name="theme-color" content="{_base_colours()["light"]}">'])

    def test_the_boot_script_follows_the_saved_mode(self) -> None:
        colours = _base_colours()
        after_meta = self.html[self.html.index('name="theme-color"') :]
        boot = after_meta[after_meta.index("<script>") : after_meta.index("</script>")]
        self.assertLess(self.html.index("perso:mode"), self.html.index('name="theme-color"'), "the mode is read first")
        self.assertIn(
            "document.querySelector('meta[name=\"theme-color\"]').content =\n"
            f"  document.documentElement.dataset.theme === 'dark' ? '{colours['dark']}' : '{colours['light']}';",
            boot,
        )


class NotchSeamTest(unittest.TestCase):
    """The notch's colour matches the top of the phone's ambient background, so the flat notch band meets no edge."""

    def setUp(self) -> None:
        self.css = GLASS_CSS.read_text(encoding="utf-8")

    def test_the_base_colour_matches_the_phone_ambient_top_edge(self) -> None:
        self.assertEqual(_base_colours(), {"light": "#eef2fb", "dark": "#0a0e1f"})
        phone_ambient = re.search(
            r"@media \(max-width: 860px\) \{\s*:root body\.rk \{\s*--v-ambient:(.*?)\n  \}\s*"
            r":root\[data-theme='dark'\] body\.rk \{\s*--v-ambient:(.*?)\n  \}\s*\}",
            self.css,
            re.S,
        )
        self.assertIsNotNone(phone_ambient, "phone ambient override must exist for light and dark modes")
        light_ambient, dark_ambient = phone_ambient.groups()
        for mode, ambient, base in (
            ("light", light_ambient, "#eef2fb"),
            ("dark", dark_ambient, "#0a0e1f"),
        ):
            with self.subTest(mode=mode):
                self.assertIn(
                    f"{base} calc(var(--v-overscan) + env(safe-area-inset-top, 0px))",
                    ambient,
                )
                radii = [int(width) for width in re.findall(r"radial-gradient\(\s*(\d+)px\s+\d+px", ambient)]
                self.assertEqual(len(radii), 3)
                self.assertTrue(all(width < 400 for width in radii), f"phone glows must stay narrow: {radii}")

    def test_the_phone_bar_paints_no_flat_band(self) -> None:
        self.assertNotIn("--v-base", self.css)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SwitchTest(unittest.TestCase):
    """A switch recolours the notch with the new mode's base colour."""

    def test_the_switch_recolours_the_meta(self) -> None:
        source = RANKETTA_JS.read_text(encoding="utf-8")
        code = """
const meta = {content: '#eef2fb'};
const base = {light: 'rgb(238, 242, 251)', dark: 'rgb(11, 13, 26)'};
const document = {documentElement: {dataset: {theme: 'dark'}}, querySelector: () => meta};
const getComputedStyle = (node) => ({backgroundColor: base[node.dataset.theme]});
const saved = [];
const writeStorage = (key, value) => saved.push([key, value]);
"""
        code += _js_function(source, "rkSyncThemeColor") + _js_function(source, "rkToggleThemeMode")
        code += """
rkToggleThemeMode();
const light = meta.content;
rkToggleThemeMode();
console.log(JSON.stringify({light, dark: meta.content, saved}));
"""
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(
            json.loads(result.stdout),
            {
                "light": "rgb(238, 242, 251)",
                "dark": "rgb(11, 13, 26)",
                "saved": [["perso:mode", "light"], ["perso:mode", "dark"]],
            },
        )

    def test_every_render_syncs_the_meta(self) -> None:
        self.assertIn("rkSyncThemeColor();", _js_function(RANKETTA_JS.read_text(encoding="utf-8"), "rkPostRender"))


if __name__ == "__main__":
    unittest.main()
