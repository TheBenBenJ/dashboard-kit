#!/usr/bin/env python3
"""A sheet's header is its title, a grey context line and the close button.

`rkSheetHeader` (shared by every `rkOpenSheetModal`) drops the guessed pictogram and the tinted band; the ticket sheet
still finds the context line to rewrite it. `rkSheetHeader` runs in node over a small DOM stand-in. Offline: reads the
sources only.

python3 -I tests/test_sheet_header_layout.py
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
from parts import needs  # noqa: E402

SHEET_JS = ROOT / "src" / "js" / "blocks" / "03b-modals-treatments-recovery.js"
TICKETS_JS = ROOT / "addons" / "admin" / "js" / "11-tickets.js"
TYPES_JS = ROOT / "src" / "js" / "core" / "00-types.js"
SRC = ROOT / "src"
DOM_STUB = """
const el = (tag, className, text) => ({
  tag,
  className: className || '',
  text: text || '',
  children: [],
  appendChild(child) { this.children.push(child); },
});
const shape = (node) => ({ tag: node.tag, className: node.className, text: node.text,
  children: node.children.map(shape) });
"""


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _render_header(subtitle: str | None) -> dict:
    """The tree `rkSheetHeader` builds for a title and the given context line."""
    source = SHEET_JS.read_text(encoding="utf-8")
    call = json.dumps({"title": "Confirmation de commande", "subtitle": subtitle, "titleId": "t1"})
    code = (
        DOM_STUB
        + _js_function(source, "rkSheetHeader")
        + f"const spec = {call};\n"
        + "spec.closeButton = el('button', 'rk-f-x');\n"
        + "console.log(JSON.stringify(shape(rkSheetHeader(spec))));\n"
    )
    result = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(result.stdout)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SheetHeaderLayoutTest(unittest.TestCase):
    """Title then context line, close button; no icon box."""

    def test_title_then_context_then_close(self) -> None:
        header = _render_header("Google Play · aujourd'hui, 15 h 32")
        self.assertEqual(header["className"], "rk-f-tete")
        self.assertEqual([child["className"] for child in header["children"]], ["rk-f-titres", "rk-f-x"])
        titles = header["children"][0]["children"]
        self.assertEqual([(node["tag"], node["text"]) for node in titles][0], ("h2", "Confirmation de commande"))
        self.assertEqual(titles[1]["className"], "rk-f-contexte")
        self.assertEqual(titles[1]["text"], "Google Play · aujourd'hui, 15 h 32")

    def test_an_empty_context_line_is_kept_for_the_ticket_sheet(self) -> None:
        titles = _render_header(None)["children"][0]["children"]
        self.assertEqual(titles[1]["className"], "rk-f-contexte")
        self.assertEqual(titles[1]["text"], "")


class SheetHeaderSourcesTest(unittest.TestCase):
    """No icon box is left anywhere, and the ticket sheet reads the new context line."""

    def test_no_icon_box_is_left(self) -> None:
        for path in page_files("js") + page_files("css"):
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("rk-f-ic", text)
                self.assertNotIn("rkSheetIcon", text)

    def test_sheet_options_have_no_icon_or_logo(self) -> None:
        types = TYPES_JS.read_text(encoding="utf-8")
        sheet_options = types[types.index("@typedef {Object} SheetOptions") :]
        sheet_options = sheet_options[: sheet_options.index("*/")]
        self.assertNotIn("[icon]", sheet_options)
        self.assertNotIn("[logo]", sheet_options)

    @needs("addons/admin")
    def test_the_ticket_sheet_reads_the_context_line(self) -> None:
        self.assertIn("pan.querySelector('.rk-f-contexte')", TICKETS_JS.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
