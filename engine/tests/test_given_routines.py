"""The answers of the person's routines, given by the program around, and what the page asks the web."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from build import given_routines  # noqa: E402
from core.owner import owner_from  # noqa: E402

CORE_JS = ROOT / "src" / "js" / "core"


class AnswersTests(unittest.TestCase):
    """One card for each routine that said something."""

    def test_the_first_sentence_is_the_title(self) -> None:
        text = "- Deux rendez-vous aujourd'hui. Le premier à 9 h.\n\n* Pense au parapluie."
        answers = [{"name": "Le matin", "text": text}, {"name": "Silencieuse", "text": " "}]
        with mock.patch.object(given_routines, "given", return_value={"answers": answers}):
            (card,) = given_routines.routine_readings()
        self.assertEqual((card["sur_titre"], card["titre"]), ("Le matin", "Deux rendez-vous aujourd'hui."))
        self.assertEqual([point["texte"] for point in card["points"]], ["Le premier à 9 h.", "Pense au parapluie."])

    def test_without_a_program_around_there_is_none(self) -> None:
        with mock.patch.object(given_routines, "given", return_value=None):
            self.assertEqual(given_routines.routine_readings(), [])


@unittest.skipUnless(shutil.which("node"), "node is needed")
class LogosTests(unittest.TestCase):
    """The logos are asked to the web, unless the person refused."""

    def address(self, settings: dict[str, bool]) -> str:
        told = json.dumps(owner_from(settings).to_page())
        scripts = "\n".join((CORE_JS / name).read_text(encoding="utf-8") for name in ("00a-owner.js", "01-brands.js"))
        code = f"globalThis.__rkOwner = {told};\n{scripts}\nconsole.log(rkRenderBrandIcon('exemple.fr'));"
        done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        return done.stdout.strip()

    def test_a_refusal_is_kept(self) -> None:
        self.assertIn("exemple.fr", self.address({}))
        self.assertEqual(self.address({"logos": False}), "data:,")


if __name__ == "__main__":
    unittest.main()
