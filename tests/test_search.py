"""What the other programs of the machine know, turned into leads: no secret shown, nothing offered twice."""

import json
import urllib.request
from unittest import main, mock

from kit.connections import Draft
from kit.dashboard import Dashboard, Install
from kit.detection import Candidate, search_machine
from tests.support import Answer, KitTest

SECRET_LINK = "https://calendar.google.com/calendar/ical/alice/private-abc123/basic.ics"
PREFERENCES = f"""// Mozilla User Preferences
user_pref("mail.server.server1.type", "none");
user_pref("mail.server.server2.hostname", "imap.gmail.com");
user_pref("mail.server.server2.type", "imap");
user_pref("mail.server.server2.userName", "alice@example.org");
user_pref("mail.server.server3.hostname", "imap.example.org");
user_pref("mail.server.server3.type", "imap");
user_pref("mail.server.server3.userName", "ali\\u00e9 \\"x\\"");
user_pref("mail.server.server4.type", "pop3");
user_pref("calendar.registry.aa.name", "Perso");
user_pref("calendar.registry.aa.type", "ics");
user_pref("calendar.registry.aa.uri", "{SECRET_LINK}");
user_pref("calendar.registry.bb.type", "caldav");
user_pref("calendar.registry.bb.uri", "https://cloud.example.org/remote.php/dav/calendars/alice/perso/");
user_pref("calendar.registry.bb.username", "alice");
user_pref("calendar.registry.cc.type", "caldav");
user_pref("calendar.registry.cc.uri", "https://cloud.example.org/remote.php/dav/calendars/alice/travail/");
user_pref("calendar.registry.cc.username", "alice");
user_pref("calendar.registry.dd.type", "caldav");
user_pref("calendar.registry.dd.uri", "https://apidata.googleusercontent.com/caldav/v2/alice/events/");
user_pref("calendar.registry.ee.type", "storage");
user_pref("calendar.registry.ee.uri", "moz-storage-calendar://");
"""
GNOME = """[Account account_1]
Provider=google
Identity=123
PresentationIdentity=alice@example.org
MailEnabled=true
CalendarEnabled=true

[Account account_2]
Provider=imap_smtp
Identity=bob@example.net
ImapHost=mail.example.net
ImapUserName=bob
"""
EXPORT = "Date;Libellé;Montant\n24/12/2026;Boulangerie;-3,20\n"


class Searching(KitTest):
    """`search_machine`, in an invented home folder."""

    def setUp(self) -> None:
        super().setUp()
        self.home = self.folder / "home"
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        for name in ("ai-command", "ai-openai-url"):  # what the real machine has is another test's subject
            module = self.dashboard.connections.provider(name).module
            patch = mock.patch.object(module, "available", return_value=None)
            patch.start()
            self.addCleanup(patch.stop)
        self.web(lambda _: (404, ""))

    def write(self, path: str, text: str | bytes) -> None:
        file = self.home / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text.encode() if isinstance(text, str) else text)

    def found(self, provider: str) -> list[Candidate]:
        candidates = search_machine(self.dashboard.connections, self.home)
        return [item for item in candidates if item.draft.provider == provider]

    def test_an_empty_home_gives_nothing(self) -> None:
        self.assertEqual(search_machine(self.dashboard.connections, self.home), [])

    def test_the_mailboxes_of_thunderbird_and_gnome_come_once(self) -> None:
        self.write(".thunderbird/x.default/prefs.js", PREFERENCES)
        self.write(".config/goa-1.0/accounts.conf", GNOME)
        found = {item.draft.settings["user"]: item for item in self.found("mail-imap")}
        self.assertEqual(set(found), {"alice@example.org", 'alié "x"', "bob"})
        gmail, own = found["alice@example.org"], found["bob"]
        self.assertEqual((gmail.draft.settings["service"], own.draft.settings["service"]), ("gmail", "other"))
        self.assertEqual((gmail.source, own.source), ("Thunderbird", "Comptes en ligne GNOME"))
        self.assertEqual(gmail.missing, ("Mot de passe d'application",))

    def test_a_private_link_is_found_and_never_shown(self) -> None:
        self.write(".thunderbird/x.default/prefs.js", PREFERENCES)
        (lead,) = self.found("calendar-link")
        self.assertEqual((lead.draft.settings["link"], lead.missing), (SECRET_LINK, ()))
        shown = lead.to_dict()
        self.assertEqual((shown["found_but_hidden"], shown["settings"]["service"]), (["link"], "google"))
        self.assertNotIn("private-abc123", json.dumps(shown))

    def test_the_calendars_of_an_account_are_one_lead(self) -> None:
        self.write("Library/Thunderbird/Profiles/x/prefs.js", PREFERENCES)
        (lead,) = self.found("calendar-caldav")  # Google takes no password there: it is left to the other providers
        self.assertEqual((lead.draft.settings["service"], lead.draft.settings["user"]), ("nextcloud", "alice"))

    def test_a_google_account_of_gnome_leads_to_the_secret_link(self) -> None:
        self.write(".config/goa-1.0/accounts.conf", GNOME)
        (lead,) = self.found("calendar-link")
        self.assertEqual((lead.draft.name, lead.hidden, len(lead.missing)), ("alice@example.org", (), 1))

    def test_the_feeds_followed_elsewhere_are_gathered(self) -> None:
        self.write(".newsboat/urls", '# mine\nhttps://a.example.org/rss "~A"\n\nfile:///tmp/x\n')
        self.write(".thunderbird/x.default/prefs.js", "")
        self.write(".thunderbird/x.default/Mail/Feeds/feeds.json", '[{"url": "https://b.example.org/rss"}, 3]')
        feeds = {item.source: item.draft.settings["feeds"] for item in self.found("news-rss")}
        self.assertEqual(feeds, {"Newsboat": "https://a.example.org/rss", "Thunderbird": "https://b.example.org/rss"})

    def test_only_a_bank_export_is_kept_among_the_downloads(self) -> None:
        self.write("Téléchargements/compte.CSV", EXPORT.encode("cp1252"))
        self.write("Downloads/contacts.csv", "Nom;Prénom\nDurand;Alice\n")
        self.write("Documents/huge.csv", b"x" * 2_000_001)
        (lead,) = self.found("bank-csv")
        self.assertEqual((lead.draft.name, lead.hidden), ("compte", ("file",)))
        self.assertNotIn("Boulangerie", json.dumps(lead.to_dict()))

    def test_a_music_server_of_this_machine_answers(self) -> None:
        def answer(request: urllib.request.Request) -> Answer:
            return '{"subsonic-response": {"status": "failed"}}' if ":4533/rest/ping" in request.full_url else (404, "")

        self.web(answer)
        (lead,) = self.found("music-subsonic")
        self.assertEqual(lead.missing, ("Nom d'utilisateur", "Mot de passe"))

    def test_what_is_plugged_in_is_not_a_lead_any_more(self) -> None:
        self.write(".thunderbird/x.default/prefs.js", PREFERENCES)
        settings = {"service": "gmail", "user": "alice@example.org", "password": "x"}
        self.dashboard.connections.save(Draft("mail-imap", settings=settings))
        self.dashboard.connections.save(self.found("calendar-link")[0].draft)
        self.assertEqual([item.draft.settings["user"] for item in self.found("mail-imap")], ['alié "x"'])
        self.assertEqual(self.found("calendar-link"), [])

    def test_a_damaged_file_hides_nothing_else(self) -> None:
        self.write(".config/goa-1.0/accounts.conf", "no section\n")
        self.write(".thunderbird/x.default/prefs.js", b"\xff\xfe")
        self.write(".newsboat/urls", "https://a.example.org/rss\n")
        self.assertEqual(len(search_machine(self.dashboard.connections, self.home)), 1)

    def test_the_same_lead_keeps_its_id(self) -> None:
        self.write(".newsboat/urls", "https://a.example.org/rss\n")
        self.assertEqual(self.found("news-rss")[0].id, self.found("news-rss")[0].id)


if __name__ == "__main__":
    main()
