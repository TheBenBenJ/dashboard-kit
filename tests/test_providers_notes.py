"""The services of notes: Markdown read as the page shows it, codes recognised, and what each service lists."""

import json
import os
import subprocess
import unittest
import urllib.request
import zipfile
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest import mock

from kit.contract import Context, ProviderError
from kit.notes import from_markdown, is_secret, notes_data, without_title
from kit.shapes import CheckItem, Note, NoteLink, NotesData
from tests.support import NOW, ZONE, KitTest, context, provider


def plugged(name: str = "Mes notes", **settings: str) -> Context:
    """The context of a connection."""
    return Context(settings, NOW, ZONE, connection="c1", name=name)


def titles(data: NotesData) -> list[str]:
    """The notes, in the order kept."""
    return [note.title for note in data.notes]


class Markdown(unittest.TestCase):
    """What the page shows of a text written with marks."""

    def test_the_marks_leave_and_the_words_stay(self) -> None:
        cases = {
            "# Titre\n\nUn **mot** et *un autre*, `code` et ~~barré~~.": "Titre\n\nUn mot et un autre, code et barré.",
            "- un\n  - deux\n1. trois": "• un\n  • deux\n1. trois",
            "> [!note] Astuce\n> suite": "Astuce\nsuite",
            "Voir [[Dossier/Page|la page]] et [[Autre]]": "Voir la page et Autre",
            "![photo](a.png)Texte ![[b.png]]": "Texte",
            "2 * 3 * 4 et snake_case_name": "2 * 3 * 4 et snake_case_name",
            "a\n\n---\n\nb<!-- caché -->%%aussi%%": "a\n\nb",
            "```\n# pas un titre\n- [ ] pas une case\n```": "# pas un titre\n- [ ] pas une case",
            "| Bois | Prix |\n|:--|---|\n| [[a|Pin]] | 5 \\| 6 € |": "Bois · Prix\nPin · 5 | 6 €",
            "R&amp;D \\*tel quel\\*": "R&D *tel quel*",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(from_markdown(source).text, expected)

    def test_boxes_links_and_the_header(self) -> None:
        source = "---\npinned: true\ntags: [a]\n---\nListe\r\n- [ ] Pain\n* [x] [Lait](https://example.org/lait)\n"
        body = from_markdown(source)
        self.assertEqual((body.text, body.pinned), ("Liste", True))
        self.assertEqual(body.items, [CheckItem("Pain", False), CheckItem("Lait", True)])
        self.assertEqual(body.links, [NoteLink("Lait", "https://example.org/lait")])
        self.assertEqual(from_markdown("[clic](javascript:alert(1))").links, [])
        self.assertEqual(from_markdown(r"[a\_b](https://a.example/a\_b)").links[0].url, "https://a.example/a_b")

    def test_a_title_is_said_once(self) -> None:
        self.assertEqual(without_title("Menu\n\nSoupe", "Menu"), "Soupe")
        self.assertEqual(without_title("Menus de la semaine", "Menu"), "Menus de la semaine")


class Codes(unittest.TestCase):
    """Which notes wait for a touch, and are never given to an AI."""

    def test_what_holds_a_code(self) -> None:
        cases = [
            ("Wi-Fi de la box", ""),
            ("Mot de passe", ""),
            ("", "identifiant: alice"),
            ("", "4821"),
            ("Carte", "pin 4821"),
            ("PIN", ""),
            ("", "Portail : digicode B12"),
            ("", "FR76 3000 6000 0112 3456 7890 189"),
            ("", "4111 1111 1111 1111"),
            ("Site", "alice\nTr0ub4dor&3"),
            ("", "ghp_" + "a" * 24),
        ]
        for title, text in cases:
            with self.subTest(title=title, text=text):
                self.assertTrue(is_secret(title, text))

    def test_what_does_not(self) -> None:
        cases = [
            ("Courses", "Pain, 2 baguettes"),
            ("Code de la route", "Réviser les panneaux"),
            ("", "06 12 34 56 78"),
            ("Terrasse", "Pin, chêne ou mélèze"),
            ("Vacances", "Départ le 12 juillet 2026 à 14h30"),
            ("À lire", "https://example.org/Article-2026?id=A1b2"),
            ("Commande", "Référence 1234 5678 9012 3456"),
        ]
        for title, text in cases:
            with self.subTest(title=title, text=text):
                self.assertFalse(is_secret(title, text))


class Keeping(unittest.TestCase):
    """What the core receives."""

    def test_the_newest_are_kept_and_those_pinned_with_them(self) -> None:
        found = [Note(f"{day}", f"{day}", f"2026-12-0{day}T08:00:00+00:00", pinned=day == 1) for day in range(1, 6)]
        with mock.patch("kit.notes.NOTES_KEPT", 3):
            data = notes_data(plugged(), found)
        self.assertEqual((titles(data), data.is_complete), (["1", "5", "4"], False))
        self.assertEqual((data.notes[0].id, data.notes[0].source), ("c1.1", "Mes notes"))

    def test_a_folder_is_left_out_with_what_it_holds(self) -> None:
        found = [
            Note(f"{rank}", folder, "2026-12-01T08:00:00+00:00", folder=folder)
            for rank, folder in enumerate(("Travail/2026", "Perso", ""))
        ]
        self.assertEqual(sorted(titles(notes_data(plugged(excluded="travail\n"), found))), ["", "Perso"])


class Page(unittest.TestCase):
    """`notes-page`: every gesture of the person, one after the other."""

    module = provider("notes-page")

    def setUp(self) -> None:
        self.kept: dict[str, Any] = {}
        self.save(title="Courses", text="Samedi\n- Pain\n- Lait")

    def edit(self, action: str, **change: Any) -> None:
        kept = self.module.edit(plugged(), self.kept, {"action": action, **change})
        self.kept = self.kept if kept is None else json.loads(json.dumps(kept))

    def save(self, ident: str = "", **note: str) -> None:
        self.edit("save", id=ident, note=note)

    def shown(self) -> NotesData:
        found: NotesData = self.module.collect(replace(plugged(), received=self.kept))
        return found

    def test_a_dash_makes_a_box_that_is_ticked(self) -> None:
        (note,) = self.shown().notes
        self.assertEqual((note.title, note.text), ("Courses", "Samedi"))
        self.assertEqual(note.items, [CheckItem("Pain", False), CheckItem("Lait", False)])
        self.edit("tick", id=note.id, item=1, done=True)
        (note,) = self.shown().notes
        self.assertEqual([item.done for item in note.items], [False, True])
        self.assertEqual(note.typed, "Samedi\n☐ Pain\n☑ Lait")
        with self.assertRaisesRegex(ProviderError, "n'existe plus"):
            self.edit("tick", id=note.id, item=2, done=True)

    def test_a_note_is_changed_pinned_put_away_and_removed(self) -> None:
        (note,) = self.shown().notes
        self.save(note.id, title="Courses", text="☑ Pain\nPoivre")
        self.edit("pin", id=note.id, on=True)
        (changed,) = self.shown().notes
        self.assertEqual((changed.text, changed.items, changed.pinned), ("Poivre", [CheckItem("Pain", True)], True))
        self.edit("archive", id=note.id, on=True)
        (changed,) = self.shown().notes
        self.assertEqual((changed.archived, changed.pinned), (True, False))
        self.edit("remove", id=note.id)
        self.assertEqual(self.shown().notes, [])
        self.assertTrue(self.shown().writable)

    def test_what_belongs_to_another_service_is_left_alone(self) -> None:
        before = self.kept
        for ident in ("c2.x", "c1.gone", ""):
            with self.subTest(ident=ident):
                self.assertIsNone(self.module.edit(plugged(), self.kept, {"action": "pin", "id": ident, "on": True}))
        self.assertEqual(self.kept, before)

    def test_what_is_refused_is_named(self) -> None:
        with self.assertRaisesRegex(ProviderError, "écris d'abord"):
            self.save(title="  ", text="\n")
        with self.assertRaisesRegex(ProviderError, "action inconnue"):
            self.edit("burn", id="x")
        with mock.patch.object(self.module, "MAX_NOTES", 1), self.assertRaisesRegex(ProviderError, "pleine"):
            self.save(title="Une de plus")

    def test_the_trial_counts(self) -> None:
        self.assertIn("première note", self.module.test(plugged()))
        self.assertEqual(self.module.test(replace(plugged(), received=self.kept)), "1\u00a0note écrite ici.")


class Machine(KitTest):
    """`notes-machine`: what is on this machine, with a home folder of its own."""

    module = provider("notes-machine")

    def setUp(self) -> None:
        super().setUp()
        self.home = (self.folder / "home").resolve()
        self.home.mkdir()
        patch = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, path: str, text: str, day: int = 1) -> Path:
        """A file of the person, changed on this day of December."""
        file = self.home / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        moment = datetime(2026, 12, day, 8, tzinfo=UTC).timestamp()
        os.utime(file, (moment, moment))
        return file

    def vault(self) -> None:
        """A vault of Obsidian, opened last, after another one that left."""
        self.write("Coffre/Accueil.md", "Bonjour **toi**", 3)
        self.write("Coffre/Projets/Été & co.md", "- [ ] Peindre", 5)
        self.write("Coffre/Projets/image.png", "x", 6)
        self.write("Coffre/.trash/vieux.md", "non", 7)
        marks = {"items": [{"type": "group", "items": [{"type": "file", "path": "Accueil.md"}]}]}
        self.write("Coffre/.obsidian/bookmarks.json", json.dumps(marks))
        known = {"a": {"path": str(self.home / "gone"), "ts": 9}, "b": {"path": str(self.home / "Coffre"), "ts": 1}}
        self.write(".config/obsidian/obsidian.json", json.dumps({"vaults": known}))

    def test_the_vault_of_obsidian(self) -> None:
        self.assertIsNone(self.module.available(plugged(service="obsidian")))
        with self.assertRaisesRegex(ProviderError, "aucun coffre"):
            self.module.collect(plugged(service="obsidian"))
        self.vault()
        found = self.module.available(plugged(service="obsidian"))
        self.assertEqual((found.key, found.detail), (str(self.home / "Coffre"), "Coffre « Coffre »"))
        first, second = self.module.collect(plugged(service="obsidian")).notes
        self.assertEqual((first.title, first.text, first.pinned), ("Accueil", "Bonjour toi", True))
        self.assertEqual((second.folder, second.items), ("Projets", [CheckItem("Peindre", False)]))
        self.assertEqual(second.modified, "2026-12-05T08:00:00+00:00")
        self.assertEqual(second.link, "obsidian://open?vault=Coffre&file=Projets%2F%C3%89t%C3%A9%20%26%20co")

    def test_a_folder_of_texts(self) -> None:
        self.write("Textes/a.txt", "Un", 2)
        self.write("Textes/b.markdown", "# Deux", 1)
        (self.home / "Textes" / "link.md").symlink_to("/etc/hostname")
        chosen = plugged(service="folder", path="~/Textes")
        data = self.module.collect(chosen)
        self.assertEqual(
            [(note.title, note.text, note.link) for note in data.notes], [("a", "Un", ""), ("b", "Deux", "")]
        )
        self.assertEqual(self.module.test(chosen), "2\u00a0notes.")

    def test_a_folder_that_cannot_be_read_is_explained(self) -> None:
        with self.assertRaisesRegex(ProviderError, "n'existe pas"):
            self.module.collect(plugged(service="folder", path="~/absent"))
        file = self.write("a.txt", "Un")
        with self.assertRaisesRegex(ProviderError, "chemin d'un dossier"):
            self.module.collect(plugged(service="folder", path=str(file)))
        closed = PermissionError(1, "refused", str(self.home))
        with mock.patch("os.scandir", side_effect=closed), self.assertRaisesRegex(ProviderError, "pas le droit"):
            self.module.collect(plugged(service="folder", path="~"))

    def keep(self) -> dict[str, str]:
        """The files of an export of Google."""
        day = 1_764_576_000_000_000  # 1 December 2026, in microseconds, as Google writes it
        day += 365 * 86_400 * 1_000_000 - day % (86_400 * 1_000_000)
        usual = {"isTrashed": False, "isPinned": False, "isArchived": False, "createdTimestampUsec": day}
        notes = [
            {**usual, "title": "Voyage", "textContent": "Lyon", "labels": [{"name": "Été"}], "isPinned": True},
            {**usual, "title": "Liste", "listContent": [{"text": "Sel", "isChecked": True}], "isArchived": True},
            {**usual, "title": "Jetée", "textContent": "", "isTrashed": True},
        ]
        notes[0]["annotations"] = [{"title": "Guide", "url": "https://example.org"}, {"source": "SHEETS"}]
        files = {}
        for rank, note in enumerate(notes):
            files[f"Takeout/Keep/{rank}.json"] = json.dumps({**note, "userEditedTimestampUsec": day + rank})
        return {**files, "Takeout/Keep/Labels.txt": "Été", "Takeout/archive_browser.json": "{}"}

    def test_the_export_of_google_keep_packed_or_not(self) -> None:
        archive = self.home / "takeout.zip"
        with zipfile.ZipFile(archive, "w") as packed:
            for path, text in self.keep().items():
                packed.writestr(path, text)
                self.write(path, text)
        for path in (str(archive), "~/Takeout", "~/Takeout/Keep"):
            with self.subTest(path=path):
                travel, groceries = self.module.collect(plugged(service="keep", path=path)).notes
                self.assertEqual((travel.title, travel.text, travel.folder), ("Voyage", "Lyon", "Été"))
                self.assertEqual((travel.pinned, travel.links), (True, [NoteLink("Guide", "https://example.org")]))
                self.assertEqual((groceries.archived, groceries.items), (True, [CheckItem("Sel", True)]))

    def test_another_file_is_not_an_export(self) -> None:
        self.write("a.zip", "no")
        with self.assertRaisesRegex(ProviderError, "n'est pas une archive"):
            self.module.collect(plugged(service="keep", path="~/a.zip"))
        with self.assertRaisesRegex(ProviderError, "as-tu coché"):
            self.module.collect(plugged(service="keep", path="~"))

    def apple(self, code: int = 0, said: str = "", error: str = "") -> NotesData:
        """The notes of a Mac whose application answers this."""
        done = subprocess.CompletedProcess([], code, said, error)
        with mock.patch("sys.platform", "darwin"), mock.patch("subprocess.run", return_value=done):
            found: NotesData = self.module.collect(plugged(service="apple"))
        return found

    def test_the_notes_of_a_mac(self) -> None:
        with self.assertRaisesRegex(ProviderError, "que sur un Mac"):
            self.module.collect(plugged(service="apple"))
        facts = {"changed": "2026-12-24T08:00:00.000Z", "created": "2026-12-01T08:00:00.000Z", "folder": "Notes"}
        (note,) = self.apple(said=json.dumps([{"id": "x", "title": "Menu", "text": "Menu\nSoupe", **facts}])).notes
        self.assertEqual((note.title, note.text, note.folder), ("Menu", "Soupe", "Notes"))
        self.assertEqual(note.modified, "2026-12-24T08:00:00+00:00")
        with self.assertRaisesRegex(ProviderError, "Automatisation"):
            self.apple(1, error="execution error: Not authorized to send Apple events to Notes. (-1743)")
        with self.assertLogs(level="WARNING"), self.assertRaisesRegex(ProviderError, "ouvre l'application"):
            self.apple(1, error="execution error: something else")


class Nextcloud(KitTest):
    """`notes-nextcloud`."""

    module = provider("notes-nextcloud")

    def test_each_note_is_in_its_category(self) -> None:
        note = {"id": 7, "title": "Menu", "content": "# Menu\n- [x] Soupe", "category": "Maison/Cuisine"}
        other = {"id": 8, "title": "", "content": "", "category": "", "modified": 0, "favorite": False, "error": True}
        fake = self.web(lambda _: json.dumps([{**note, "modified": 1_798_099_200, "favorite": True}, other]))
        settings = {"url": "https://cloud.example/nuage/index.php/apps/notes/", "user": "alice", "password": "x"}
        (found,) = self.module.collect(plugged(**settings)).notes
        self.assertEqual((found.title, found.text, found.items), ("Menu", "", [CheckItem("Soupe", True)]))
        self.assertEqual((found.folder, found.pinned), ("Maison/Cuisine", True))
        self.assertEqual(found.link, "https://cloud.example/nuage/index.php/apps/notes/note/7")
        self.assertEqual(fake.requests[0].full_url, "https://cloud.example/nuage/index.php/apps/notes/api/v1/notes")

    def test_refusals_are_explained(self) -> None:
        for status, reason in ((401, "mot de passe d'application"), (404, "n'est pas installée")):
            with self.subTest(status=status), self.assertRaisesRegex(ProviderError, reason):
                self.web(lambda _, status=status: (status, ""))
                self.module.test(plugged(url="https://cloud.example", user="a", password="b"))


class Joplin(KitTest):
    """`notes-joplin`, when the application is open."""

    module = provider("notes-joplin")

    def setUp(self) -> None:
        super().setUp()
        self.settings = plugged(url="http://localhost:41184", token="secret")

    def answer(self, request: urllib.request.Request) -> str:
        address = urllib.request.urlparse(request.full_url)
        asked = dict(urllib.parse.parse_qsl(address.query))
        self.assertEqual(asked["token"], "secret")
        if address.path == "/folders":
            return json.dumps({"items": [{"id": "f", "title": "Maison"}], "has_more": False})
        facts = {"parent_id": "f", "updated_time": 1_798_099_200_000, "created_time": 1_798_000_000_000}
        usual = {**facts, "is_todo": 0, "todo_completed": 0, "encryption_applied": 0}
        if asked["page"] == "1":
            locked = {**usual, "id": "l", "title": "", "body": "", "encryption_applied": 1}
            note = {**usual, "id": "n", "title": "Menu", "body": "**Soupe**"}
            return json.dumps({"items": [note, locked], "has_more": True})
        task = {**usual, "id": "t", "title": "Appeler", "body": "Avant midi", "is_todo": 1, "todo_completed": 5}
        return json.dumps({"items": [{**task, "updated_time": 1_798_000_000_000}], "has_more": False})

    def test_the_notes_and_the_tasks_of_every_page(self) -> None:
        self.web(self.answer)
        note, task = self.module.collect(self.settings).notes
        self.assertEqual((note.title, note.text, note.folder), ("Menu", "Soupe", "Maison"))
        self.assertEqual(note.link, "joplin://x-callback-url/openNote?id=n")
        self.assertEqual((task.title, task.text, task.items), ("", "Avant midi", [CheckItem("Appeler", True)]))

    def test_refusals_are_explained(self) -> None:
        self.web(lambda _: (403, ""))
        with self.assertRaisesRegex(ProviderError, "copie-le de nouveau"):
            self.module.test(self.settings)

        def closed(_: urllib.request.Request) -> str:
            raise ConnectionRefusedError

        self.web(closed)
        with self.assertRaisesRegex(ProviderError, "Web Clipper"):
            self.module.test(self.settings)


class Notion(KitTest):
    """`notes-notion`."""

    module = provider("notes-notion")

    def answer(self, request: urllib.request.Request) -> str | tuple[int, str]:
        self.assertEqual(request.get_header("Authorization"), "Bearer ntn")
        if request.full_url.endswith("/search"):
            named = {"Nom": {"type": "title", "title": [{"plain_text": "Voy"}, {"plain_text": "age"}]}}
            dates = {"last_edited_time": "2026-12-24T08:00:00.000Z", "created_time": "2026-12-01T08:00:00.000Z"}
            page = {"properties": named, "url": "https://app.notion.com/p/1", **dates}
            pages = [{**page, "id": "1"}, {**page, "id": "gone"}, {**page, "id": "3", "in_trash": True}]
            return json.dumps({"results": pages})
        if "/pages/gone/" in request.full_url:
            return 404, "{}"
        self.assertTrue(request.full_url.endswith("/pages/1/markdown"), request.full_url)
        return json.dumps({"markdown": "# Lyon\n- [ ] Billets"})

    def test_the_last_pages_with_their_text(self) -> None:
        self.web(self.answer)
        (note,) = self.module.collect(plugged(token="ntn")).notes
        self.assertEqual((note.title, note.text, note.items), ("Voyage", "Lyon", [CheckItem("Billets", False)]))
        self.assertEqual((note.link, note.created), ("https://app.notion.com/p/1", "2026-12-01T08:00:00+00:00"))

    def test_an_expired_token_is_named(self) -> None:
        self.web(lambda _: (401, "{}"))
        with self.assertRaisesRegex(ProviderError, "expiré"):
            self.module.test(context(token="ntn"))


if __name__ == "__main__":
    unittest.main()
