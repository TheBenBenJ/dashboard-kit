"""What the program of the page is given of the kit: the answers of the services, and the name of the person."""

import json
import stat
from typing import Any
from unittest import mock

from kit.connections import TOKEN_KEY, Draft
from kit.dashboard import Dashboard, Install
from kit.giving import Giving
from kit.shapes import (
    Article,
    CarData,
    DayForecast,
    File,
    FilesData,
    GroceriesData,
    NewsData,
    OrderMail,
    WeatherData,
)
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
        self.giving = self.new_giving()

    def new_giving(self) -> Giving:
        """What a dashboard that starts holds."""
        board = self.dashboard
        return Giving(board.collector, board.connections, board.runner, self.given, self.config)

    def plug(self, provider: str, answer: Any, **settings: str) -> str:
        """Plug a service in, whose answer is chosen."""
        module = self.dashboard.connections.provider(provider).module
        patch = mock.patch.object(module, "collect", return_value=answer)
        self.collect = patch.start()
        self.addCleanup(patch.stop)
        return self.dashboard.save(Draft(provider, settings=dict(settings)))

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

    def test_a_new_reading_of_the_car_is_given_without_building_the_page_again(self) -> None:
        ident = self.plug("car-home-assistant", CarData(name="Zoé", battery=64), token="t")
        self.assertEqual(self.giving.refresh(), {"car"})
        self.collect.return_value = CarData(name="Zoé", battery=60)
        self.dashboard.collector.refresh_all()
        self.assertEqual((self.giving.refresh(), self.read("car")["battery"]), (set(), 60))
        self.dashboard.connections.delete(ident)
        self.assertEqual(self.giving.refresh(), {"car"})

    def test_what_is_written_completes_the_screens_of_the_program(self) -> None:
        written = {"capability": "car", "records": [{"kind": "car", "values": {"name": "Zoé", "bought": "05/03/2024"}}]}
        ident = self.dashboard.parts.accept(written)
        self.assertEqual(self.giving.refresh(), {"records"})
        told = self.read("records")
        self.assertEqual([item["values"] for item in told["car"]], [{"name": "Zoé", "bought": "2024-03-05"}])
        self.assertEqual((sorted(told["car"][0]), told["settings"]), (["id", "kind", "values"], {}))
        self.assertFalse((self.given / "car.json").exists())
        self.dashboard.connections.delete(ident)
        self.assertEqual(self.giving.refresh(), {"records"})
        self.assertFalse((self.given / "records.json").exists())

    def test_the_orders_are_given_without_what_the_person_wrote(self) -> None:
        self.dashboard.parts.accept(
            {"capability": "groceries", "records": [{"kind": "product", "values": {"name": "Lait"}}]}
        )
        self.assertEqual(self.giving.refresh(), {"records"})
        mail = OrderMail("shop@example.org", "Commande", "2026-12-24T10:00:00+01:00", "a", "Lait 2 €")
        settings = {"service": "gmail", "user": "a@example.org", "password": "p"}
        self.plug("groceries-mail", GroceriesData([mail]), **settings)
        self.assertEqual(self.giving.refresh(), {"groceries"})
        given = self.read("groceries")
        self.assertEqual((list(given), given["mails"][0]["text"]), (["mails"], "Lait 2 €"))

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
        models = [
            {"id": first, "name": "Une", "domain": "ollama.com"},
            {"id": second, "name": "Autre", "domain": "ollama.com"},
        ]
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

    def test_two_ais_with_the_same_name_get_distinct_labels(self) -> None:
        first = self.dashboard.save(
            Draft("ai-openai-url", name="Modèle local", settings={"url": "http://localhost:1/v1", "model": "qwen"})
        )
        second = self.dashboard.save(
            Draft("ai-openai-url", name="Modèle local", settings={"url": "http://localhost:2/v1", "model": "qwen"})
        )
        self.giving.refresh()
        self.assertEqual(
            self.read("ai")["models"],
            [
                {"id": first, "name": "Modèle local (qwen)", "domain": "ollama.com"},
                {"id": second, "name": "Modèle local (2)", "domain": "ollama.com"},
            ],
        )
        self.dashboard.connections.delete(first)
        self.giving.refresh()
        self.assertEqual(self.read("ai")["models"], [{"id": second, "name": "Modèle local", "domain": "ollama.com"}])

    def test_ai_models_carry_their_brand_domain_when_known(self) -> None:
        claude = self.dashboard.save(
            Draft("ai-command", name="Claude", settings={"tool": "claude", "command": "claude -p"})
        )
        ollama = self.dashboard.save(
            Draft("ai-openai-url", name="Ollama", settings={"service": "ollama", "url": "http://localhost:11434/v1"})
        )
        other = self.dashboard.save(
            Draft("ai-openai-url", name="Modèle local", settings={"service": "other", "url": "http://localhost:2/v1"})
        )
        self.giving.refresh()
        self.assertEqual(
            self.read("ai")["models"],
            [
                {"id": claude, "name": "Claude", "domain": "claude.ai"},
                {"id": ollama, "name": "Ollama", "domain": "ollama.com"},
                {"id": other, "name": "Modèle local"},
            ],
        )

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

    def owner(self) -> dict[str, Any]:
        """What the program knows of the person."""
        known: dict[str, Any] = json.loads((self.config / "owner.json").read_text())
        return known

    def test_the_forecast_names_its_service_and_gives_the_town(self) -> None:
        day = DayForecast("2026-12-24", 3, 1, 8)
        self.plug("weather-open-meteo", WeatherData("Nantes", 5, 3, [day]), city="Nantes")
        self.assertEqual(self.giving.refresh(), {"weather"})
        told = self.read("weather")
        self.assertEqual((told["place"], [credit["name"] for credit in told["credits"]]), ("Nantes", ["Open-Meteo"]))
        self.assertTrue(self.giving.introduce())
        self.assertEqual(self.owner(), {"city": "Nantes"})
        self.assertFalse(self.new_giving().introduce())
        self.collect.return_value = WeatherData("Brest", 5, 3, [day])
        self.dashboard.collector.refresh_all()
        self.giving.refresh()
        self.assertTrue(self.giving.introduce())
        self.assertEqual(self.owner()["city"], "Brest")

    def test_a_town_the_person_wrote_stays(self) -> None:
        (self.config / "owner.json").write_text('{"city": "Lyon"}')
        self.plug("weather-open-meteo", WeatherData("Nantes", 5, 3, []), city="Nantes")
        self.giving.refresh()
        self.assertFalse(self.giving.introduce())
        self.assertEqual(self.owner(), {"city": "Lyon"})

    def test_a_refusal_of_the_logos_is_told_and_can_be_taken_back(self) -> None:
        for wanted in (False, True):
            self.dashboard.save_preferences({"logos": wanted})
            self.assertTrue(self.giving.introduce())
            self.assertEqual(self.owner(), {"logos": wanted})
            self.assertFalse(self.giving.introduce())

    def test_the_answers_kept_on_the_home_page_are_given_in_their_order(self) -> None:
        routine = {"instruction": "Résume.", "reads": ["news"], "schedule": {"mode": "new"}}
        first, second, _ = (self.dashboard.save_routine({**routine, "name": name}) for name in ("Une", "Deux", "Trois"))
        others = [item.id for item in self.dashboard.routines.all() if item.id not in (first, second)]
        self.assertEqual(self.giving.refresh(), set())
        for ident, text in ((first, "Bonjour."), (second, "Bonsoir."), (others[-1], "Rien.")):
            self.store.write(f"cache/{ident}.json", {"text": text})
        self.dashboard.save_preferences({"home_order": [second, first], "home_hidden": others})
        self.assertEqual(self.giving.refresh(), {"routines"})
        told = [{"name": "Deux", "text": "Bonsoir."}, {"name": "Une", "text": "Bonjour."}]
        self.assertEqual(self.read("routines"), {"answers": told})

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
