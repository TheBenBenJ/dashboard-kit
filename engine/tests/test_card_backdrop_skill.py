"""The brand glows behind the cards follow the rules of the skill `.claude/skills/card-backdrop`.

The skill promises that a new backdrop needs an image and a registry line, never CSS: these tests hold the images, the
registry, the painting function and the two shared CSS rules to it, for the present glows and the future ones.

python3 -I tests/test_card_backdrop_skill.py
"""

from __future__ import annotations

import base64
import importlib.util
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

sys.path.insert(0, str(ROOT))

from build.assemble import assemble_template  # noqa: E402
from build.shell_assets import build_shell_assets  # noqa: E402

SKILL = ROOT / ".claude" / "skills" / "card-backdrop"
MAKE_GLOW = SKILL / "scripts" / "make_glow.py"
BRANDS_JS = ROOT / "src/js/core/01-brands.js"
COMPONENTS_JS = ROOT / "src/js/core/02-components.js"
MAX_GLOW_BYTES = 20_000  # each glow is embedded in the page
HAS_PILLOW = importlib.util.find_spec("PIL") is not None


def _glow_images() -> dict[str, bytes]:
    folder = ROOT / "assets" / "brands"
    return {path.name.removesuffix("-glow.webp"): path.read_bytes() for path in folder.glob("*-glow.webp")}


def _registry() -> str:
    script = BRANDS_JS.read_text(encoding="utf-8")
    start = script.index("const RK_GLOWS = {")
    return script[start : script.index("\n};", start)]


class CardBackdropSkillTest(unittest.TestCase):
    def test_each_glow_image_is_registered_and_each_entry_has_its_image(self) -> None:
        entries = re.findall(
            r"^  '?([a-z0-9-]+)'?: \{\s*image: '[^']*,__([A-Z0-9_]+)_GLOW_BASE64__'", _registry(), re.M
        )
        registered = {name for name, _ in entries}
        self.assertEqual(set(_glow_images()) - registered, set())
        if (ROOT / "assets/brands/strava-glow.webp").exists():  # the kit is published without the logos of others
            self.assertEqual(registered, set(_glow_images()))
        for name, marker in entries:
            self.assertEqual(marker, name.replace("-", "_").upper())

    def test_glow_images_are_small_transparent_and_lossless(self) -> None:
        for name, image in _glow_images().items():
            with self.subTest(name=name):
                self.assertEqual(image[8:16], b"WEBPVP8L", "lossless: a lossy blur shows bands")
                header = int.from_bytes(image[21:25], "little")
                self.assertEqual(((header & 0x3FFF) + 1, (header >> 14 & 0x3FFF) + 1), (128, 128))
                self.assertTrue(header >> 28 & 1, "transparent around the shape")
                self.assertLess(len(image), MAX_GLOW_BYTES)

    def test_glow_images_are_bundled_in_both_page_formats(self) -> None:
        page, shell = assemble_template(ROOT), build_shell_assets(ROOT).js_bytes
        for name, image in _glow_images().items():
            with self.subTest(name=name):
                asset = base64.b64encode(image).decode("ascii")
                self.assertIn(asset, page)
                self.assertIn(asset.encode(), shell)
        self.assertNotIn("_GLOW_BASE64__", page)

    def test_two_css_rules_serve_every_brand_without_surface_or_filter(self) -> None:
        css = "\n".join(path.read_text(encoding="utf-8") for path in page_files("css"))
        rules = re.findall(r"([^{}]*rk-fond-lueur[^{}]*)\{([^}]*)\}", css)
        self.assertEqual(len(rules), 2, "no rule for one card or one brand: correct the image instead")
        (_, colour), (ink_selector, ink) = rules
        for selector, _ in rules:
            self.assertTrue(selector.rstrip().endswith("::before"), "the card itself keeps its glass and its inks")
        self.assertIn("filter: none", colour, "iOS cuts a blur at the outline of the shape")
        self.assertIn("inset: 0;", colour)
        self.assertIn(".rk-fond-lueur-encre", ink_selector)
        self.assertNotIn("filter", ink)
        self.assertIn("background: var(--rk-texte)", ink)
        self.assertIn("-webkit-mask: var(--rk-fond-img)", ink)

    def test_paint_glow_marks_the_card_and_a_later_backdrop_clears_the_mark(self) -> None:
        script = r"""
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('src/js/core/02-components.js', 'utf8');
const pick = name => {
  const start = source.indexOf('function ' + name + '(');
  return source.slice(start, source.indexOf('\n}', start) + 2);
};
const classes = new Set(), style = {};
const card = {
  classList: {toggle: (name, on) => (on ? classes.add(name) : classes.delete(name))},
  style: {getPropertyValue: key => style[key], setProperty: (key, value) => { style[key] = value; }},
};
const ctx = {RK_GLOWS: {heart: {image: 'data:h'}, triangle: {image: 'data:t', ink: true}}};
vm.createContext(ctx);
vm.runInContext(pick('rkPaintBackdrop') + pick('rkPaintGlow'), ctx);
const marks = () => [...classes].sort().join(' ');
ctx.rkPaintGlow(card, 'triangle');
assert.equal(marks(), 'rk-fond-img rk-fond-logo rk-fond-lueur rk-fond-lueur-encre');
assert.equal(style['--rk-fond-img'], 'url("data:t")');
ctx.rkPaintGlow(card, 'heart');
assert.equal(marks(), 'rk-fond-img rk-fond-logo rk-fond-lueur');
ctx.rkPaintBackdrop(card, 'data:x', {logo: true});
assert.equal(marks(), 'rk-fond-img rk-fond-logo');
ctx.rkPaintBackdrop(card, null);
assert.equal(marks(), '');
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)

    def test_skill_names_code_that_exists(self) -> None:
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(skill, r"\A---\nname: card-backdrop\ndescription: .+\n---\n")
        for path in re.findall(r"`((?:src|tests|design-system)/[\w./-]+)`", skill):
            self.assertTrue((ROOT / path).is_file(), path)
        source = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "src/js/core").glob("*.js"))
        for name in set(re.findall(r"\brk[A-Z]\w+", skill)):
            self.assertIn(f"function {name}(", source)
        rules = (ROOT / "design-system" / "DESIGN_SYSTEM.md").read_text(encoding="utf-8")
        self.assertIn(".claude/skills/card-backdrop/SKILL.md", rules)

    @unittest.skipUnless(HAS_PILLOW, "Pillow is needed (system Python of the server)")
    def test_script_keeps_only_the_shape_of_the_logo(self) -> None:
        def draw(pen) -> None:
            pen.rectangle((0, 0, 255, 255), fill="white")
            pen.rectangle((20, 20, 60, 60), fill="black")
            pen.ellipse((96, 96, 160, 160), fill=(255, 80, 0))

        colour, ink = self._glow(draw, "color"), self._glow(draw, "ink")
        for glow in (colour, ink):
            self.assertEqual(glow.size, (128, 128))
            self.assertGreater(glow.getpixel((64, 64))[3], 100)
            self.assertEqual(glow.getpixel((125, 3))[3], 0, "the background of the logo is gone")
        red, green, blue, _ = colour.getpixel((64, 64))
        self.assertTrue(red > 240 and 60 < green < 100 and blue < 20, "the logo's own colour")
        self.assertLess(colour.getpixel((20, 20))[3], 10, "the black part of a coloured logo is gone")
        self.assertGreater(ink.getpixel((20, 20))[3], 50)
        self.assertEqual(ink.getpixel((64, 64))[:3], (0, 0, 0))

    @unittest.skipUnless(HAS_PILLOW, "Pillow is needed (system Python of the server)")
    def test_script_gives_the_white_sign_of_a_tile_the_colour_of_the_tile(self) -> None:
        def draw(pen) -> None:
            pen.rectangle((0, 0, 255, 255), fill="white")
            pen.rounded_rectangle((0, 0, 255, 255), radius=60, fill=(20, 200, 60))
            pen.ellipse((90, 90, 166, 166), fill="white")

        glow = self._glow(draw, "color")
        red, green, blue, centre = glow.getpixel((64, 64))
        self.assertGreater(centre, 100)
        self.assertTrue(red < 60 and green > 170 and blue < 100, "the colour of the tile, not its white")
        self.assertEqual(glow.getpixel((2, 2))[3], 0, "the white around the rounded tile is not a sign")
        self.assertLess(glow.getpixel((64, 14))[3], 10, "the tile itself is gone")

    @unittest.skipUnless(HAS_PILLOW, "Pillow is needed (system Python of the server)")
    def test_script_keeps_a_large_coloured_shape_that_has_no_sign(self) -> None:
        glow = self._glow(lambda pen: pen.ellipse((4, 4, 252, 252), fill=(20, 200, 60)), "color")
        self.assertGreater(glow.getpixel((64, 64))[3], 240)

    @unittest.skipUnless(HAS_PILLOW, "Pillow is needed (system Python of the server)")
    def test_zoom_enlarges_the_blurred_shape_about_its_centre(self) -> None:
        def draw(pen) -> None:
            pen.ellipse((96, 96, 160, 160), fill=(252, 76, 2))

        normal = self._glow(draw, "color")
        enlarged = self._glow(draw, "color", "--zoom", "1.15")
        self.assertEqual(normal.size, enlarged.size)
        for x in (45, 83):
            self.assertGreater(enlarged.getpixel((x, 64))[3], normal.getpixel((x, 64))[3])
        self.assertEqual(enlarged.getpixel((64, 64))[3], normal.getpixel((64, 64))[3])

    def _glow(self, draw, tone: str, *options: str):
        """Runs the script on a 256 px logo drawn on a transparent canvas, and returns the glow."""
        from PIL import Image, ImageDraw

        logo = Image.new("RGBA", (256, 256))
        draw(ImageDraw.Draw(logo))
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder, "logo.png"), Path(folder, "glow.webp")
            logo.save(source)
            command = [sys.executable, "-I", str(MAKE_GLOW), str(source), "test", "--tone", tone, "--out", str(target)]
            subprocess.run([*command, *options], check=True, capture_output=True, text=True)
            with Image.open(target) as opened:
                return opened.convert("RGBA")


if __name__ == "__main__":
    unittest.main()
