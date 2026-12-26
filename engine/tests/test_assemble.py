#!/usr/bin/env python3
"""Offline unit tests for build/assemble.py (source collection, template assembly, and script extraction).

python3 -I tests/test_assemble.py
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import assemble  # noqa: E402
from core.paths import template_path  # noqa: E402


class AssembleTests(unittest.TestCase):
    """Collection of the JS sources and extraction of the inline scripts of the template."""

    def test_collect_sources_orders_core_then_blocks_and_skips_typedefs(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "src/js/core").mkdir(parents=True)
            (root / "src/js/blocks").mkdir(parents=True)
            (root / "src/js/core/00-types.js").write_text("/** @typedef {object} X */", encoding="utf-8")
            (root / "src/js/core/01-a.js").write_text("const a = 1;", encoding="utf-8")
            (root / "src/js/blocks/02-b.js").write_text("const b = 2;", encoding="utf-8")
            tpl = template_path("brief-template.html", root=root)
            tpl.parent.mkdir(parents=True, exist_ok=True)
            tpl.write_text(
                "<style>/* {{SRC_CSS}} */</style><script>/* {{SRC_JS}} */</script>",
                encoding="utf-8",
            )
            html = assemble.assemble_template(root)
            self.assertNotIn("@typedef", html)
            self.assertLess(html.index("const a = 1;"), html.index("const b = 2;"))

    def test_extract_scripts_skips_json_scripts(self) -> None:
        html = (
            '<script type="application/json">{"x": 1}</script>\n'
            "<script>const ok = true;</script>\n"
            '<script type="application/ld+json">{}</script>\n'
        )
        scripts = assemble.extract_scripts(html)
        self.assertEqual(len(scripts), 1)
        self.assertEqual(scripts[0][1], "const ok = true;")


if __name__ == "__main__":
    unittest.main()
