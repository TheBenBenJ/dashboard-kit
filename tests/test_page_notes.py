"""The notes screen: what the wall receives, when it reads it again, and what the home page says of the notes."""

import unittest
from typing import Any

from kit.page.brief import Page, brief
from kit.page.choices import Choices
from kit.page.notes import notes_block, notes_summary, wall
from kit.shapes import CheckItem, Note, NoteLink, NotesData, to_wire
from tests.support import NOW

MENU = Note(
    "c1.1",
    "Menu",
    "2026-12-23T23:30:00+00:00",
    text="Soupe",
    items=[CheckItem("Sel", True)],
    links=[NoteLink("Recette", "https://example.org")],
    folder="Maison/Cuisine",
    source="Obsidian",
)
OLD = Note("c1.2", "", "2026-07-01T08:00:00+00:00", created="2026-06-01T08:00:00+00:00", folder="Idées", pinned=True)
AWAY = Note("c1.3", "Rangée", "2026-12-24T08:00:00+00:00", archived=True)


def data(*notes: Note, writable: bool = False) -> dict[str, Any]:
    """What the collection leaves."""
    found: dict[str, Any] = to_wire(NotesData(list(notes), writable))
    return found


class Wall(unittest.TestCase):
    """What `/notes` answers, under the names the exported screen reads."""

    def test_a_note_under_the_names_of_the_page(self) -> None:
        self.assertEqual(
            wall(data(MENU), NOW)["notes"],
            [
                {
                    "id": "c1.1",
                    "titre": "Menu",
                    "texte": "Soupe",
                    "items": [{"t": "Sel", "c": True}],
                    "liens": [{"titre": "Recette", "url": "https://example.org"}],
                    "maj": "2026-12-24",  # past midnight here
                    "cree": "",
                    "dossier": "Maison › Cuisine",
                    "lien": "",
                    "source": "Obsidian",
                    "epingle": False,
                    "archive": False,
                    "sensible": False,
                }
            ],
        )
        self.assertEqual(wall(None, NOW), {"notes": []})

    def test_a_note_without_boxes_is_no_list(self) -> None:
        self.assertNotIn("items", wall(data(OLD), NOW)["notes"][0])

    def test_the_block_changes_with_the_notes(self) -> None:
        first, second = notes_block(data(MENU)), notes_block(data(MENU, OLD, writable=True))
        self.assertNotEqual(first["version"], second["version"])
        self.assertEqual((first["vide"], first["ecriture"], second["ecriture"]), (False, False, True))
        self.assertNotIn("Soupe", str(first))


class Screen(unittest.TestCase):
    """The screen and the home page."""

    def blocks(self, found: dict[str, Any]) -> list[str]:
        page = Page(data={"notes": found}, choices=Choices(), now=NOW, capabilities=frozenset({"notes"}))
        return [block["type"] for block in brief(page, ["notes"])["briefs"][0]["themes"][0]["blocs"]]

    def test_a_first_note_can_be_written_where_there_is_none(self) -> None:
        self.assertEqual(self.blocks(data(writable=True)), ["notes"])
        self.assertEqual(self.blocks(data()), ["ecran"])
        self.assertEqual(self.blocks(data(MENU))[-1], "notes")

    def test_the_home_page_names_what_is_pinned_then_the_last_ones(self) -> None:
        summary = notes_summary(data(AWAY, MENU, OLD), NOW)
        self.assertEqual(summary["titre"], "1\u00a0note modifiée cette semaine")
        self.assertEqual([point["titre"] for point in summary["points"]], ["Note sans titre", "Menu"])
        bare = notes_summary(data(Note("1", "Courses", "2026-12-24T08:00:00+00:00", source="Mes notes")), NOW)
        self.assertIn(
            "Mes notes", bare["points"][0].values()
        )  # the home page leaves out a line with nothing on its right
        self.assertEqual(notes_summary(data(OLD), NOW)["titre"], "Tes dernières notes")


if __name__ == "__main__":
    unittest.main()
