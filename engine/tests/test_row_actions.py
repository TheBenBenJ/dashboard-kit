#!/usr/bin/env python3
"""The actions of a list row stay on the right of its text. Offline.

Under the text, « Itinéraire » or « Voir sur Strava » made its row taller than the others.

python3 -I tests/test_row_actions.py
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

SCRIPTS = {path.name: path.read_text(encoding="utf-8") for path in page_files("js")}
# A box of links, or a link, put inside the text of a row.
UNDER_THE_TEXT = re.compile(r"\.rk-li-tx'\)\s*\.appendChild\((?:doc\w*|\w*[Ll]ink\w*)[(.)]")


class RowActionsTest(unittest.TestCase):
    """One component for the action of a row, never a button under its text."""

    def test_no_list_puts_a_link_under_the_text_of_a_row(self) -> None:
        self.assertEqual([name for name, code in SCRIPTS.items() if UNDER_THE_TEXT.search(code)], [])

    def test_the_action_keeps_a_name_without_its_text(self) -> None:
        action = SCRIPTS["02-components.js"].split("function rkRowAction(", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("ariaLabel: name", action)
        self.assertIn("button.title = name", action)

    def test_the_lists_that_had_the_defect_use_it(self) -> None:
        for name in ("01a-items-agenda.js", "01b-tv-papers.js", "01e-analysis-charts.js"):
            self.assertIn("rkRowAction(", SCRIPTS[name], name)

    def test_the_action_is_not_taller_than_the_pictogram(self) -> None:
        css = (ROOT / "src/css/core/08-controls.css").read_text(encoding="utf-8")
        rule = css.split(".rk-li-dr > .rk-btn.rk-li-act {", 1)[1].split("}", 1)[0]
        self.assertRegex(rule, r"\bheight: 32px;")


if __name__ == "__main__":
    unittest.main()
