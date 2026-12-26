#!/usr/bin/env python3
"""No approximate sign is shown on the Dashboard."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOWN_FOLDERS = ("src", "build", "core", "collectors", "api", "panels", "addons", "prompts", "templates")
SUFFIXES = {".py", ".js", ".css", ".html", ".md"}
SIGNS = "≈≃∼"


class NoApproximateSignTest(unittest.TestCase):
    """Every file that writes what the page shows."""

    def test_no_figure_follows_a_tilde(self) -> None:
        """Neither `~{figure}` in a Python string nor `'~' + figure` in JavaScript."""
        tilde = re.compile(r"""[ "']~\{\w+[\[}]|'~' \+ (?!i )""")
        found = [
            str(path.relative_to(ROOT))
            for folder in ("src/js", "build", "core", "collectors", "api", "panels", "addons")
            for path in sorted((ROOT / folder).rglob("*"))
            if path.suffix in {".py", ".js"} and tilde.search(path.read_text(encoding="utf-8"))
        ]
        self.assertEqual(found, [])

    def test_no_file_writes_the_sign(self) -> None:
        """An estimate is shown as a plain figure."""
        found = [
            str(path.relative_to(ROOT))
            for folder in SHOWN_FOLDERS
            for path in sorted((ROOT / folder).rglob("*"))
            if path.suffix in SUFFIXES and any(sign in path.read_text(encoding="utf-8") for sign in SIGNS)
        ]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
