#!/usr/bin/env python3
"""No screen opens on a sentence. Offline.

python3 -I tests/test_no_intro_sentence.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

SCREENS_JS = ROOT / "src/js/core/03a-screens.js"
PAGE_STUB = """
const added = [];
const el = (tag, cls, text) => ({ tag, cls, text, style: {} });
const slide = { dataset: {}, appendChild: (node) => (added.push(node), node), querySelector: () => null };
const navBuildSlideBlock = () => el('block');
const rkDecorateSlide = () => {};
"""


class NoIntroSentenceTests(unittest.TestCase):
    """The summary of a theme stays in the data."""

    def test_a_screen_shows_its_blocks_alone(self) -> None:
        source = SCREENS_JS.read_text(encoding="utf-8")
        steps = "function navThemeSteps" + source.split("function navThemeSteps", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
        theme = {"id": "papiers", "resume": "574 fichiers dans iCloud.", "blocs": [{"type": "fichiers"}]}
        run = f"navThemeSteps({{}}, {{ slide, theme: {json.dumps(theme)} }}).forEach((step) => step());"
        code = PAGE_STUB + steps + run + "console.log(JSON.stringify(added.map((node) => node.tag)));"
        done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(json.loads(done.stdout), ["block"])

    def test_no_script_reads_the_summary_of_a_theme_or_part(self) -> None:
        for path in page_files("js"):
            code = re.sub(r"/\*.*?\*/|//[^\n]*", "", path.read_text(encoding="utf-8"), flags=re.S)
            self.assertNotRegex(code, r"\b(theme|part)\.resume\b", path.name)


if __name__ == "__main__":
    unittest.main()
