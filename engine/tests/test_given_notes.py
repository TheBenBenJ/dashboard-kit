#!/usr/bin/env python3 -I
"""The notes plugged in around this program: asked when the screen opens, never written here."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from api import read_routes  # noqa: E402
from build_pipeline import themes  # noqa: E402
from core import given_notes  # noqa: E402


def note(**more: Any) -> dict[str, Any]:
    """One note as the program around tells it."""
    texts = {"id": "c1.a", "title": "Courses", "text": "", "folder": "Maison/Cuisine", "link": "", "source": "Ma liste"}
    states = {"pinned": True, "archived": False, "secret": False, "typed": None}
    moments = {"modified": "2026-12-24T10:00:00+00:00", "created": ""}
    return {**texts, **states, **moments, "items": [], "links": [], **more}


class NotesTests(unittest.TestCase):
    """The shape of the page, and the door to the notes."""

    def test_a_note_in_the_shape_of_the_wall(self) -> None:
        wire = given_notes.to_wire(note(items=[{"text": "pain", "done": True}], typed="☑ pain"))
        self.assertEqual((wire["titre"], wire["dossier"], wire["epingle"]), ("Courses", "Maison › Cuisine", True))
        self.assertEqual((wire["items"], wire["saisie"]), ([{"t": "pain", "c": True}], "☑ pain"))
        self.assertEqual((wire["maj"], wire["cree"]), ("2026-12-24", None))

    def test_a_note_that_is_only_read_cannot_be_changed(self) -> None:
        wire = given_notes.to_wire(note(text="Bonjour"))
        self.assertNotIn("saisie", wire)
        self.assertNotIn("items", wire)

    def test_the_wall_and_one_note_are_asked_around(self) -> None:
        with (
            mock.patch.object(read_routes, "written_lists", return_value=[]),
            mock.patch.object(given_notes, "ask_around", side_effect=[{"notes": [note()]}, note(text="abc")]) as asked,
            mock.patch.object(read_routes, "read_json_secret", side_effect=AssertionError),
        ):
            self.assertEqual([item["id"] for item in read_routes.list_notes()["notes"]], ["c1.a"])
            whole = read_routes.get_full_note("c1.a/../x")
        assert whole is not None
        self.assertEqual(whole["texte"], "abc")
        self.assertEqual([call.args[0] for call in asked.call_args_list], ["/notes", "/notes/c1.a%2F..%2Fx"])

    def test_a_change_goes_around_and_its_refusal_comes_back(self) -> None:
        change = {"action": "pin", "id": "c1.a", "on": True}
        with mock.patch.object(given_notes, "tell_around") as told:
            self.assertEqual(given_notes.change_note(change), {"id": "c1.a"})
        told.assert_called_once_with("/notes", change)
        with (
            mock.patch.object(given_notes, "tell_around", side_effect=OSError),
            self.assertRaisesRegex(ValueError, "tes notes ne répondent pas"),
        ):
            given_notes.change_note(change)
        with self.assertRaises(ValueError):
            given_notes.change_note([])

    def test_the_tab_says_where_one_can_write(self) -> None:
        with mock.patch.object(given_notes, "given", return_value={"lists": [{"id": "l", "name": "Ma liste"}]}):
            theme = themes.build_notes_theme()
        assert theme is not None
        self.assertEqual(theme["blocs"], [{"type": "notes", "listes": [{"id": "l", "nom": "Ma liste"}]}])


if __name__ == "__main__":
    unittest.main()
