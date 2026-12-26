"""A list row whose brand logo cannot be drawn shows its pictogram, never a broken image (`rkRowPicture`). Offline."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from test_whatsapp_logo import js_function  # noqa: E402

PAGE_JS = """
const box = { classes: ['rk-li-pic', 'rk-a-logo'] };
box.classList = { remove: name => { box.classes = box.classes.filter(kept => kept !== name); } };
const rkImg = domain => ({ domain, closest: () => box, replaceWith(other) { box.shown = other; } });
const createIcon = name => 'pictogram ' + name;
"""
RUN_JS = """
const found = rkRowPicture('urssaf.fr', 'euro');
const before = [found.logo, found.picture.domain, box.classes.length];
found.picture.onerror();
console.log(JSON.stringify({ before, shown: box.shown, classes: box.classes, none: rkRowPicture(null, 'euro') }));
"""

CHIP_JS = """
const el = (tag, cls, text) => ({
  tag, cls, text, kids: [], classList: { add() {} }, appendChild(kid) { this.kids.push(kid); return kid; },
});
const rkResolveBrand = name => (name === 'drive' ? 'carrefour.fr' : null);
const MEALS_PICTOGRAMS = { drive: 'courses', ubereats: 'rk-sac' };
"""
CHIP_RUN_JS = """
rkImg = domain => ({ domain, classList: { add() {} } });
const shown = source => mealsSlotChip({ jour: 'lun', num: 1 }, { source, libelle: '' }, 'midi').kids.map(
  kid => kid.domain || kid.text || kid
);
console.log(JSON.stringify(['drive', 'ubereats', 'libre'].map(shown)));
"""


class RowLogoFallbackTests(unittest.TestCase):
    """The logos are turned off, or their service does not answer."""

    def test_the_pictogram_takes_the_place_of_a_failed_logo(self) -> None:
        source = (ROOT / "src/js/core/01-brands.js").read_text(encoding="utf-8")
        code = PAGE_JS + js_function(source, "rkRowPicture") + RUN_JS
        done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        out = json.loads(done.stdout)
        self.assertEqual(out["before"], [True, "urssaf.fr", 2])
        self.assertEqual((out["shown"], out["classes"]), ("pictogram euro", ["rk-li-pic"]))
        self.assertEqual(out["none"], {"picture": "euro", "logo": False})

    def test_a_covered_meal_always_shows_what_covers_it(self) -> None:
        """On a phone the picture is all that is left of the meal: without it the day looks empty."""
        brands = (ROOT / "src/js/core/01-brands.js").read_text(encoding="utf-8")
        blocks = (ROOT / "src/js/blocks/01f-groceries-drive.js").read_text(encoding="utf-8")
        page = PAGE_JS.replace("const rkImg", "let rkImg") + CHIP_JS
        code = page + js_function(brands, "rkRowPicture") + js_function(blocks, "mealsSlotChip") + CHIP_RUN_JS
        done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(
            json.loads(done.stdout),
            [["carrefour.fr", "midi"], ["pictogram rk-sac", "midi"], ["midi, à prévoir"]],
        )


if __name__ == "__main__":
    unittest.main()
