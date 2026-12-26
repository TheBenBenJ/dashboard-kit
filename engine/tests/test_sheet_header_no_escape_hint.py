#!/usr/bin/env python3
"""A sheet's header shows no « Échap » key hint.

The hint belonged to the shared sheet header (`rkSheetHeader`, used by every `rkOpenSheetModal`), so it goes everywhere;
the Escape key still closes a sheet. Offline: reads the sources only.

python3 -I tests/test_sheet_header_no_escape_hint.py
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

SHEET_JS = ROOT / "src" / "js" / "blocks" / "03b-modals-treatments-recovery.js"
CSS_BLOCKS = ROOT / "src" / "css" / "blocks"


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


class SheetHeaderTest(unittest.TestCase):
    """No key hint in the header, no style left for it, Escape still closes."""

    source = SHEET_JS.read_text(encoding="utf-8")

    def test_the_header_has_no_escape_hint(self) -> None:
        header = _js_function(self.source, "rkSheetHeader")
        self.assertNotIn("kbd", header)
        self.assertNotIn("Échap", header)
        self.assertIn("head.appendChild(closeButton);", header)

    def test_no_style_is_left_for_the_hint(self) -> None:
        for path in page_files("css"):
            with self.subTest(path=path.name):
                self.assertNotIn("rk-f-kbd", path.read_text(encoding="utf-8"))

    def test_escape_still_closes_the_sheet(self) -> None:
        self.assertRegex(self.source, r"key === 'Escape'")


if __name__ == "__main__":
    unittest.main()
