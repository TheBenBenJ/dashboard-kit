"""All note tiles share the light yellow paper, in both themes."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NotesYellowTest(unittest.TestCase):
    def test_all_note_tiles_use_the_theme_aware_yellow_surface(self) -> None:
        css = (ROOT / "src/css/blocks/06l-notes.css").read_text(encoding="utf-8")
        papers = re.findall(r"\.nt-carte \{[^}]*background: linear-gradient\(165deg, (#\w+), (#\w+)\)", css)
        self.assertEqual(papers, [("#4a4329", "#3a3522"), ("#fff6d6", "#fbeecb")])
        self.assertIn("--rk-texte: #1d1a10", css, "the ink follows the paper, not the theme")
        renderer = (ROOT / "src/js/blocks/06-notes.js").read_text(encoding="utf-8")
        self.assertIn("tile: el('article', 'nt-carte')", renderer)


if __name__ == "__main__":
    unittest.main()
