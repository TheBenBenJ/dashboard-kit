#!/usr/bin/env python3
"""WhatsApp uses a sharp vector while generic small favicons still trigger fallback."""

from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

from build.assemble import assemble_template, collect_sources  # noqa: E402
from build.shell_assets import build_shell_assets  # noqa: E402


def js_function(source: str, name: str) -> str:
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.M | re.S)
    if not match:
        raise AssertionError(name)
    return match.group(0)


def kept_logos(source: str) -> str:
    """The table of the logos the page carries, with their pictures."""
    match = re.search(r"^const RK_KEPT_LOGOS = \{.*?^\};\n", source, re.M | re.S)
    if not match:
        raise AssertionError("RK_KEPT_LOGOS")
    return match.group(0)


class WhatsappLogoTest(unittest.TestCase):
    @needs("assets/brands/whatsapp.svg")
    def test_vector_and_small_favicon_fallback(self) -> None:
        source = collect_sources(ROOT / "src/js", ".js")
        code = """
const RK_OWNER = {};
const FAVICON_SERVICE = 'https://example.test/?domain=';
const FAVICON_SIZE_PX = 128;
const GENERIC_FAVICON_MAX_WIDTH_PX = 16;
const el = () => ({naturalWidth: 16, addEventListener(event, callback) { this.loaded = callback; }});
"""
        code += kept_logos(source) + js_function(source, "rkRenderBrandIcon") + js_function(source, "rkImg")
        code += """
let failures = [];
for (const domain of ['whatsapp.com', 'example.com']) {
  const image = rkImg(domain);
  image.onerror = () => failures.push(domain);
  image.loaded();
}
console.log(JSON.stringify({whatsapp: rkRenderBrandIcon('whatsapp.com'), failures}));
"""
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        data = json.loads(result.stdout)
        self.assertTrue(data["whatsapp"].startswith("data:image/svg+xml;base64,"))
        self.assertEqual(
            base64.b64decode(data["whatsapp"].split(",", 1)[1]),
            (ROOT / "assets/brands/whatsapp.svg").read_bytes(),
        )
        self.assertEqual(data["failures"], ["example.com"])

    def test_a_logo_that_is_not_installed_gives_way_to_its_site(self) -> None:
        source = collect_sources(ROOT / "src/js", ".js")
        table = re.sub(r"base64,[^']+'", "base64,'", kept_logos(source))
        code = "const FAVICON_SERVICE = 'https://example.test/?domain=';\nconst FAVICON_SIZE_PX = 128;\n"
        code += "const NO_IMAGE = 'data:,';\nconst RK_OWNER = {};\n"
        code += table + js_function(source, "rkRenderBrandIcon")
        code += "console.log(rkRenderBrandIcon('peugeot')); RK_OWNER.sans_logos = true;"
        code += "console.log(rkRenderBrandIcon('peugeot'));"
        result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        asked, refused = result.stdout.split()
        self.assertEqual(asked, "https://example.test/?domain=peugeot.fr&sz=128")
        self.assertEqual(refused, "data:,", "someone who refuses the logos asks nobody for one")

    @needs("assets/brands/whatsapp.svg")
    def test_logo_is_bundled_in_both_page_formats(self) -> None:
        asset = base64.b64encode((ROOT / "assets/brands/whatsapp.svg").read_bytes()).decode("ascii")
        self.assertIn(asset, assemble_template(ROOT))
        self.assertIn(asset.encode(), build_shell_assets(ROOT).js_bytes)

    def test_row_and_sheet_share_the_whatsapp_logo(self) -> None:
        source = (ROOT / "src/js/blocks/01a-items-agenda.js").read_text(encoding="utf-8")
        self.assertIn("whatsapp: 'whatsapp.com'", source)
        picture = js_function(source, "itemsPicture")
        self.assertIn("rkExtractDomain(item)", picture)
        self.assertIn("rkApplyBrandBadge", picture)
        for caller in ("itemsBuildRow", "openItemSheet"):
            self.assertIn("itemsPicture(item)", js_function(source, caller))
        components = (ROOT / "src/js/core/02-components.js").read_text(encoding="utf-8")
        self.assertIn("rkApplyBrandBadge", js_function(components, "rkButton"))


if __name__ == "__main__":
    unittest.main()
