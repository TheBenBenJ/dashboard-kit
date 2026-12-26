"""The « À faire » sheets (src/js/blocks/05b-todo-sheets.js), run offline in node."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TodoSheetsTest(unittest.TestCase):
    def test_mails_and_files(self) -> None:
        subprocess.run(["node", "tests/todo_sheets.cjs"], cwd=ROOT, check=True, timeout=30)

    def test_no_brand_logo_vouches_for_an_unverified_sender(self) -> None:
        source = (ROOT / "src/js/blocks/05b-todo-sheets.js").read_text(encoding="utf-8")
        self.assertNotIn("rkApplyBrandBadge", source)


if __name__ == "__main__":
    unittest.main()
