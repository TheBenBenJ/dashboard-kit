"""The screens of the menu, and those the person leaves out of it (`api/screens.py`)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

from api import screens  # noqa: E402

TITLES = {"actu": "Actu", "budget": "Budget", "patrimoine": "Patrimoine", "emprunt": "Emprunt"}
THEMES = {"ordre": ["actu", "budget"], "titres": TITLES, "masques": []}
PAGE = [
    {"id": "actu", "titre": "Actu"},
    {"id": "systeme", "titre": "Système"},
    {"id": "routines", "titre": "Routines"},
    {"id": "musique", "titre": "Musique"},
    {"id": "finances", "titre": "Investissement"},
]


class ScreensTests(unittest.TestCase):
    """The settings and the page, each in a file of a folder of the test."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for name in ("config_path", "output_path"):
            patch = mock.patch.object(screens, name, self.folder.joinpath)
            patch.start()
            self.addCleanup(patch.stop)
        sheet = {"spreadsheet_id": "abc"}
        self.write("routine-config.json", {"themes": THEMES, "mails": {"traites": [1]}, "freelance": sheet})
        self.write("brief-data.json", {"briefs": [{"themes": PAGE}, {"themes": []}]})

    def write(self, name: str, content: Any) -> None:
        (self.folder / name).write_text(json.dumps(content), encoding="utf-8")

    def listed(self) -> list[tuple[str, bool]]:
        found = screens.read_screens()["ecrans"]
        return [(item["titre"], item["montre"]) for item in found if not item["vide"] and item["id"] != "finances"]

    @needs("addons/admin")
    def test_the_parts_of_the_system_go_with_it(self) -> None:
        self.assertEqual(self.listed(), [("Actu", True), ("Système", True), ("Musique", True)])

    @needs("addons/admin")
    def test_a_screen_left_out_can_come_back(self) -> None:
        for ident in ("musique", "actu"):
            screens.show_screen({"id": ident, "montre": False})
        self.assertEqual(self.listed(), [("Système", True), ("Musique", False), ("Actu", False)])
        screens.show_screen({"id": "musique", "montre": True})
        saved = json.loads((self.folder / "routine-config.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["themes"]["masques"], saved["mails"]), (["actu"], {"traites": [1]}))

    def test_a_screen_with_nothing_to_show_waits_for_its_settings(self) -> None:
        def waiting() -> list[str]:
            return [item["id"] for item in screens.read_screens()["ecrans"] if item["vide"]]

        self.assertEqual(waiting(), ["patrimoine", "emprunt", "missions", "forme"])
        self.assertTrue(all(item["reglable"] for item in screens.read_screens()["ecrans"] if item["vide"]))
        merged = {"id": "patrimoine", "titre": "Patrimoine", "parties": [{"id": "bilan"}, {"id": "maison"}]}
        self.write("brief-data.json", {"briefs": [{"themes": [*PAGE, merged]}]})
        self.assertEqual(waiting(), ["missions", "forme"], "the loan is then a part of the screen of what is owned")
        activity = {"id": "freelance", "titre": "Freelance", "parties": [{"id": "activite"}, {"id": "missions"}]}
        self.write("brief-data.json", {"briefs": [{"themes": [*PAGE, merged, activity]}]})
        self.assertEqual(waiting(), ["forme"], "the missions are then a part of the activity")

    def test_the_activity_is_typed_by_who_has_no_sheet(self) -> None:
        self.write("routine-config.json", {"themes": THEMES})
        waiting = [item["id"] for item in screens.read_screens()["ecrans"] if item["vide"] and item["reglable"]]
        self.assertEqual(waiting, ["patrimoine", "emprunt", "freelance", "missions", "forme"])

    def test_what_is_not_a_screen_is_refused(self) -> None:
        for body in ({"id": "inconnu", "montre": False}, {"id": "actu"}, {"id": None, "montre": True}):
            self.assertRaises(ValueError, screens.show_screen, body)
        self.assertEqual(json.loads((self.folder / "routine-config.json").read_text())["themes"], THEMES)


if __name__ == "__main__":
    unittest.main()
