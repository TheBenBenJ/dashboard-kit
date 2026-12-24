"""What the program of the page is given of the kit: the answers of the services, and the name of the person."""

import json
import stat
from typing import Any
from unittest import mock

from kit.connections import TOKEN_KEY, Draft
from kit.dashboard import Dashboard, Install
from kit.giving import Giving
from kit.shapes import Article, File, FilesData, NewsData
from tests.support import KitTest


def news(title: str) -> NewsData:
    """The answer of a newspaper with one article."""
    return NewsData([Article(title, "https://example.org/1", "Journal", "2026-12-24T08:00:00+01:00", "")])


class Handed(KitTest):
    """One file per capability, that says what its services say."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        self.given, self.config = self.folder / "given", self.folder / "settings"
        self.given.mkdir()
        self.config.mkdir()
        self.giving = Giving(self.dashboard.collector, self.dashboard.connections, self.given, self.config)

    def plug(self, provider: str, answer: Any) -> str:
        """Plug a service in, whose answer is chosen."""
        module = self.dashboard.connections.provider(provider).module
        patch = mock.patch.object(module, "collect", return_value=answer)
        self.collect = patch.start()
        self.addCleanup(patch.stop)
        return self.dashboard.save(Draft(provider))

    def read(self, name: str) -> Any:
        """One of the files of the program."""
        return json.loads((self.given / f"{name}.json").read_text())

    def test_nothing_plugged_in_gives_nothing(self) -> None:
        self.assertEqual(self.giving.refresh(), set())
        self.assertEqual(list(self.given.iterdir()), [])

    def test_only_what_changed_is_said(self) -> None:
        self.plug("news-rss", news("Un titre"))
        self.assertEqual(self.giving.refresh(), {"news"})
        self.assertEqual(self.read("news")["articles"][0]["title"], "Un titre")
        self.assertEqual(stat.S_IMODE((self.given / "news.json").stat().st_mode), 0o600)
        self.assertEqual(self.giving.refresh(), set())
        self.collect.return_value = news("Un autre")
        self.dashboard.collector.refresh_all()
        self.assertEqual(self.giving.refresh(), {"news"})
        self.assertEqual(self.read("news")["articles"][0]["title"], "Un autre")

    def test_an_unplugged_service_leaves_nothing_behind(self) -> None:
        ident = self.plug("news-rss", news("Un titre"))
        self.giving.refresh()
        self.dashboard.connections.delete(ident)
        self.assertEqual(self.giving.refresh(), {"news"})
        self.assertFalse((self.given / "news.json").exists())

    def test_the_mails_of_an_unplugged_mailbox_are_emptied(self) -> None:
        """Without a file, the program would keep the last mails it saw."""
        (self.given / "mail.json").write_text('{"mails": [{"subject": "Bonjour"}]}')
        self.assertEqual(self.giving.refresh(), {"mail"})
        self.assertEqual(self.read("mail"), {})
        self.assertEqual(self.giving.refresh(), set())

    def test_what_a_service_forbids_to_copy_is_not_given(self) -> None:
        self.plug("news-rss", news("Un titre"))
        with mock.patch.object(self.dashboard.collector, "_forbids", return_value=True):
            self.assertEqual(self.dashboard.collector.copied(["news"]), {})
        self.assertEqual(list(self.dashboard.collector.copied(["news", "bank"])), ["news"])
        self.assertEqual(self.dashboard.collector.copied(["bank"]), {})

    def test_the_ais_are_named_and_only_the_chosen_one_reads_by_itself(self) -> None:
        settings = {"url": "http://localhost:1/v1", "model": "m"}
        first, second = (
            self.dashboard.save(Draft("ai-openai-url", name=name, settings=settings)) for name in ("Une", "Autre")
        )
        self.assertEqual(self.giving.refresh(), {"ai"})
        models = [{"id": first, "name": "Une"}, {"id": second, "name": "Autre"}]
        self.assertEqual(self.read("ai"), {"models": models, "writer": ""})
        self.dashboard.save_preferences({"writer": second})
        self.assertEqual(self.giving.refresh(), {"ai"})
        self.assertEqual(self.read("ai")["writer"], second)
        self.dashboard.save_preferences({"writer": "somebody"})
        self.dashboard.mute(second, muted=True)
        self.giving.refresh()
        self.assertEqual(self.read("ai"), {"models": models[:1], "writer": ""})
        self.dashboard.connections.delete(first)
        self.assertEqual(self.giving.refresh(), {"ai"})
        self.assertFalse((self.given / "ai.json").exists())

    def test_of_the_music_only_what_can_be_done_is_written(self) -> None:
        ident = self.dashboard.save(Draft("music-spotify", settings={"client_id": "0" * 32}))
        self.assertEqual(self.giving.refresh(), {"music"})
        self.assertEqual(self.read("music"), {"heard": True, "player": False})
        self.store.write(f"secrets/{ident}.json", {TOKEN_KEY: {"access_token": "T"}})
        self.assertEqual(self.giving.refresh(), {"music"})
        self.assertEqual(self.read("music"), {"heard": True, "player": True})
        self.dashboard.mute(ident, muted=True)
        self.giving.refresh()
        self.assertFalse((self.given / "music.json").exists())

    def test_the_name_is_given_and_the_rest_stays(self) -> None:
        owner = self.config / "owner.json"
        owner.write_text('{"first_name": "", "city": "Lyon"}')
        self.assertFalse(self.giving.introduce())
        self.dashboard.connections.change_config(name="Alice")
        self.assertTrue(self.giving.introduce())
        self.assertEqual(json.loads(owner.read_text()), {"first_name": "Alice", "city": "Lyon"})
        self.assertFalse(self.giving.introduce())

    def test_a_damaged_file_is_said_and_left_alone(self) -> None:
        self.dashboard.connections.change_config(name="Alice")
        (self.config / "owner.json").write_text("{")
        with self.assertLogs("kit.giving", "WARNING"):
            self.assertFalse(self.giving.introduce())
        self.assertEqual((self.config / "owner.json").read_text(), "{")

    def test_an_empty_list_of_medicines_is_given_with_its_name(self) -> None:
        """The page of the program then has a screen, where the first medicine is added."""
        ident = self.dashboard.save(Draft("treatment-list", name="Ma liste", settings={"phone": "02"}))
        self.assertEqual(self.giving.refresh(), {"treatment"})
        told = self.read("treatment")
        self.assertEqual((told["medicines"], told["phone"]), ([], "02"))
        self.assertEqual(told["lists"], [{"id": ident, "name": "Ma liste"}])
        self.dashboard.connections.delete(ident)
        self.assertEqual(self.giving.refresh(), {"treatment"})
        self.assertFalse((self.given / "treatment.json").exists())

    def test_of_the_notes_only_where_to_write_is_given(self) -> None:
        self.dashboard.save(Draft("notes-page", name="Mes notes"))
        self.dashboard.edit("notes", {"action": "save", "note": {"title": "Secret", "text": "rien"}})
        self.assertEqual(self.giving.refresh(), {"notes"})
        self.assertEqual([item["name"] for item in self.read("notes")["lists"]], ["Mes notes"])
        self.assertNotIn("Secret", (self.given / "notes.json").read_text())

    def test_the_files_are_given_drive_by_drive(self) -> None:
        drive = FilesData(
            "Mon nuage", [File("1", "plan.pdf", "2026-12-24T08:00:00+00:00", link="https://example.org/1")]
        )
        self.plug("files-folder", drive)
        self.assertEqual(self.giving.refresh(), {"files"})
        [source] = self.read("files")["sources"]
        self.assertEqual((source["name"], source["files"][0]["name"]), ("Mon nuage", "plan.pdf"))
