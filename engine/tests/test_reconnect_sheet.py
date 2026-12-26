"""The shared « Se reconnecter » button and sheet (src/js/blocks/10c-reconnect.js), run offline in node."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402


class ReconnectSheetTest(unittest.TestCase):
    def test_keys_steps_and_button(self) -> None:
        subprocess.run(["node", "tests/reconnect_sheet.cjs"], cwd=ROOT, check=True)

    @needs("addons/admin")
    def test_every_reconnection_uses_the_shared_button(self) -> None:
        """The car, the problems and the Outlook tile all open the same sheet."""
        js = ROOT / "src" / "js" / "blocks"
        problems = (ROOT / "addons/admin/js/12-notifications.js").read_text(encoding="utf-8")
        self.assertIn("rkReconnectButton({ key: 'voiture' })", (js / "04-car.js").read_text(encoding="utf-8"))
        self.assertIn("rkReconnectKeyOf(issue.id)", problems)
        self.assertIn("rkOpenReconnectSheet", (js / "05b-todo-sheets.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
