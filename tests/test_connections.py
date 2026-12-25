"""Saving a service: presets, required fields, and secrets that never reach the page."""

import json
import unittest

from kit.connections import TOKEN_KEY, Connections, Draft
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.registry import discover
from tests.support import KitTest

IMAP = {"service": "gmail", "user": "alice@example.org", "password": "abcd efgh"}


class ConnectionsTest(KitTest):
    """The saved services."""

    def setUp(self) -> None:
        super().setUp()
        self.connections = Connections(self.store, discover(), "localhost")

    def save(self, provider: str, ident: str = "", **settings: object) -> str:
        return self.connections.save(Draft(provider, ident, "", dict(settings))).id

    def test_the_secret_is_kept_apart_in_a_private_file(self) -> None:
        ident = self.save("mail-imap", **IMAP)
        self.assertNotIn("abcd", (self.folder / "config.json").read_text(encoding="utf-8"))
        secret = self.folder / "secrets" / f"{ident}.json"
        self.assertEqual(json.loads(secret.read_text(encoding="utf-8")), {"password": "abcd efgh"})
        self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
        self.assertEqual(secret.parent.stat().st_mode & 0o777, 0o700)

    def test_a_preset_fills_the_fields_it_hides(self) -> None:
        connection = self.connections.get(self.save("mail-imap", **{**IMAP, "service": "icloud"}))
        self.assertEqual(connection.settings["host"], "imap.mail.me.com")

    def test_a_connection_without_a_name_takes_the_service_chosen(self) -> None:
        self.assertEqual(self.connections.get(self.save("mail-imap", **IMAP)).name, "Gmail")
        mailbox = self.save("mail-imap", **{**IMAP, "service": "other", "host": "imap.example.org"})
        self.assertEqual(self.connections.get(mailbox).name, "Boîte mail")
        self.assertEqual(self.connections.get(self.save("bank-bankin", mailbox=mailbox)).name, "Bankin'")

    def test_an_empty_secret_keeps_the_saved_one(self) -> None:
        ident = self.save("mail-imap", **IMAP)
        self.save("mail-imap", ident, **{**IMAP, "user": "bob@example.org", "password": ""})
        saved = self.connections.context(self.connections.get(ident))
        self.assertEqual((saved.text("user"), saved.text("password")), ("bob@example.org", "abcd efgh"))

    def test_the_access_of_an_account_opens_what_else_it_has(self) -> None:
        mails = self.save("mail-imap", **{**IMAP, "service": "icloud"})
        draft = Draft("calendar-caldav", settings={"service": "icloud"}, like=mails)
        saved = self.connections.context(self.connections.save(draft))
        self.assertEqual((saved.text("user"), saved.text("password")), ("alice@example.org", "abcd efgh"))
        self.assertEqual(saved.text("url"), "https://caldav.icloud.com")

    def test_nextcloud_has_an_address_for_each_door(self) -> None:
        access = {"user": "alice", "password": "secret"}
        files = "https://cloud.example/remote.php/dav/files/alice/"
        lender = self.save("files-webdav", service="nextcloud", url=files, **access)
        for provider, settings, address in (
            ("calendar-caldav", {"service": "nextcloud"}, "https://cloud.example/remote.php/dav"),
            ("notes-nextcloud", {}, "https://cloud.example"),
        ):
            with self.subTest(provider=provider):
                saved = self.connections.save(Draft(provider, settings=settings, like=lender))
                self.assertEqual(saved.settings["url"], address)
                back = self.connections.values(Draft("files-webdav", settings={"service": "nextcloud"}, like=saved.id))
                self.assertEqual((back["url"], back["password"]), (files, "secret"))

    def test_an_access_is_never_lent_to_another_brand(self) -> None:
        mails = self.save("mail-imap", **IMAP)
        for provider, service in (("calendar-caldav", "icloud"), ("calendar-caldav", "other")):
            with self.subTest(service=service), self.assertRaisesRegex(ProviderError, "pas le même accès"):
                self.connections.values(Draft(provider, settings={"service": service}, like=mails))

    def test_what_is_missing_is_named(self) -> None:
        with self.assertRaisesRegex(ProviderError, "Adresse mail, Mot de passe d'application"):
            self.save("mail-imap", service="gmail")
        with self.assertRaisesRegex(ProviderError, "Serveur IMAP"):
            self.save("mail-imap", **{**IMAP, "service": "other"})

    def test_unknown_settings_are_dropped(self) -> None:
        connection = self.connections.get(self.save("mail-imap", **IMAP, intruder="x"))
        self.assertNotIn("intruder", connection.settings)

    def test_one_place_for_the_weather_replaces_the_former_one(self) -> None:
        first = self.save("weather-open-meteo", city="Lyon")
        second = self.save("weather-open-meteo", city="Nantes")
        self.assertEqual([item.id for item in self.connections.all()], [second])
        self.assertFalse((self.folder / "secrets" / f"{first}.json").exists())

    def test_two_ai_live_together(self) -> None:
        self.save("ai-anthropic", key="sk-test")
        self.save("ai-openai-url", service="ollama")
        self.assertEqual(len(self.connections.of_capability("ai")), 2)

    def test_two_calendars_live_together(self) -> None:
        self.save("calendar-link", service="google", link="https://example.org/a.ics")
        self.save("calendar-link", service="google", link="https://example.org/b.ics")
        self.assertEqual(len(self.connections.of_capability("calendar")), 2)

    def test_the_first_service_of_a_screen_puts_it_in_the_menu(self) -> None:
        def tabs() -> list[str]:
            return list(self.connections.config()["tabs"])

        self.assertNotIn("treatment", tabs())
        self.save("treatment-list")
        self.save("ai-anthropic", key="sk-test")
        self.assertEqual((tabs()[-1], "ai" in tabs()), ("treatment", False))
        self.connections.change_config(tabs=["calendar"])  # taken off by the person: a second list leaves it off
        self.save("treatment-list")
        self.assertEqual(tabs(), ["calendar"])

    def test_deleting_erases_the_secret_and_the_data(self) -> None:
        ident = self.save("mail-imap", **IMAP)
        self.store.write(f"cache/{ident}.json", {"data": {}})
        self.connections.delete(ident)
        left = [path for name in ("secrets", "cache") for path in (self.folder / name).iterdir()]
        self.assertEqual((self.connections.all(), left), ([], []))

    def test_the_machine_has_another_name_inside_docker(self) -> None:
        docker = Connections(self.store, discover(), "host.docker.internal")
        saved = docker.save(Draft("ai-openai-url", settings={"service": "ollama"}))
        self.assertEqual(saved.settings["url"], "http://host.docker.internal:11434/v1")

    def test_bankin_reads_a_mailbox_already_connected(self) -> None:
        mailbox = self.save("mail-imap", **IMAP)
        ident = self.save("bank-bankin", mailbox=mailbox)
        linked = self.connections.context(self.connections.get(ident)).linked
        self.assertEqual(linked[mailbox]["password"], "abcd efgh")
        self.assertEqual(linked[mailbox]["host"], "imap.gmail.com")

    def test_the_access_is_lost_only_with_another_application(self) -> None:
        settings = {"client_id": "one", "client_secret": "s"}
        ident = self.save("calendar-google", **settings)
        saved = self.connections.secrets(ident)
        self.store.write(f"secrets/{ident}.json", {**saved, TOKEN_KEY: {"refresh_token": "r"}})
        self.save("calendar-google", ident, client_id="one", client_secret="", excluded="Fériés")
        self.assertIn(TOKEN_KEY, self.connections.secrets(ident))
        self.save("calendar-google", ident, client_id="two", client_secret="")
        self.assertNotIn(TOKEN_KEY, self.connections.secrets(ident))


class PublicState(KitTest):
    """What the page receives."""

    def test_no_secret_leaves_the_server(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        ident = dashboard.connections.save(Draft("mail-imap", settings=IMAP)).id
        saved = dashboard.connections.secrets(ident)
        self.store.write(f"secrets/{ident}.json", {**saved, TOKEN_KEY: {"access_token": "very-secret"}})
        state = dashboard.state()
        text = json.dumps(state)
        self.assertNotIn("abcd", text)
        self.assertNotIn("very-secret", text)
        self.assertEqual(state["connections"][0]["secretsSet"], ["password"])


if __name__ == "__main__":
    unittest.main()
