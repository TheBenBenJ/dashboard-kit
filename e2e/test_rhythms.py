"""What passes by itself: how often the services are read, and the routines that act on them."""

import unittest
from datetime import datetime, timedelta
from typing import Any
from unittest import mock

from e2e.support import PHONE, BrowserTest, Locator, expect
from kit.connections import TOKEN_KEY, Draft
from tests.imap_server import PASSWORD as MAIL_PASSWORD
from tests.imap_server import READ, ImapServer, written

LATE_MS = 600
# The page draws itself again after a change; here it does so while the person already types.
LATE_REDRAW = (
    f"const LATE_MS = {LATE_MS};"
    + """
  const real = window.fetch;
  window.fetch = async (path, options) => {
    const answer = await real(path, options);
    if (String(path).includes('/brief-data.json')) await new Promise((go) => setTimeout(go, LATE_MS));
    return answer;
  };
"""
)


DECADE = "Années 1990"


class Chores(BrowserTest):
    """A routine that acts, from what it depends on to what it did."""

    def setUp(self) -> None:
        super().setUp()
        self.install()
        self.sheet = self.page.locator(".rk-fiche")

    def grant(self) -> None:
        """Accept the access on the site of the service."""
        with self.page.context.expect_page() as opened:
            self.press("Autoriser")
        expect(opened.value.get_by_text("Accès accordé")).to_be_visible()
        opened.value.close()

    def need_met(self) -> None:
        """The sheet is back, with the service that was missing."""
        self.see("Une playlist par", self.sheet)
        expect(self.sheet.locator("li").filter(has_text="Spotify").get_by_text("Branché")).to_be_visible()

    def test_from_nothing_to_the_playlists(self) -> None:
        self.screen("routines")
        catalogue, mine = self.card("À installer"), self.card("Tes routines")
        self.see("Il lui faut : Un service de musique", catalogue)
        self.open_line("Ranger mes titres aimés", catalogue)
        self.expected.append(400)
        self.press("Installer")
        self.see("Branche d'abord un service de musique.", self.sheet)
        self.press("Brancher")
        expect(self.sheet.get_by_text("Last.fm")).to_have_count(0)  # it cannot create a playlist
        self.open_line("Spotify", self.sheet)
        self.field("Client ID", self.sheet).fill("app")
        self.press("Enregistrer")
        self.grant()
        self.need_met()
        self.field("À partir de combien de titres", self.sheet).fill("2")
        self.press("Essayer")
        self.see("3 titres ajoutés", self.sheet)
        self.assertEqual(self.internet.spotify.playlists, {})
        self.press("Installer")
        line = mine.locator("li").filter(has_text="Ranger mes titres aimés")
        line.get_by_role("button", name="Lancer").click()
        expect(line.get_by_text("Dernier")).to_be_visible()
        self.assertEqual(self.internet.spotify.playlists, {DECADE: [f"spotify:track:{rank}" for rank in range(3)]})
        self.open_line("Ranger mes titres aimés", mine)
        self.see("La dernière fois", self.sheet)
        expect(self.sheet.get_by_text("Tube 1")).to_have_count(0)  # Spotify forbids a copy of its titles
        self.press("Désinstaller")
        expect(line).to_have_count(0)

    def test_a_service_already_there_is_asked_for_more(self) -> None:
        ident = self.dashboard.connections.save(Draft("music-spotify", settings={"client_id": "app"})).id
        self.dashboard.store.write(
            f"secrets/{ident}.json", {TOKEN_KEY: {"access_token": "granted", "expires_at": 9e12}}
        )
        self.screen("services")
        self.page.get_by_role("button", name="Ouvrir Spotify").click()
        self.open_line("Ranger mes titres aimés", self.sheet)
        self.see("Attend ton autorisation", self.sheet)
        self.press("Autoriser")
        self.see("créer une playlist", self.sheet)
        self.grant()
        self.need_met()

    def test_the_mails_go_where_the_person_files_them(self) -> None:
        box = ImapServer()
        box.serve(self.addCleanup)
        box.put("Voyages", written("Vol de mai", "Avion <vol@air.example>"))
        box.put("INBOX", written("Vol de juin", "Avion <vol@air.example>"), READ)
        box.put("INBOX", written("Samedi", "Bob <bob@example.org>"), READ)
        settings = {"service": "other", "host": "imap.example", "user": "a@example.org", "password": MAIL_PASSWORD}
        self.dashboard.connections.save(Draft("mail-imap", settings=settings))
        self.dashboard.connections.save(Draft("ai-openai-url", settings={"url": "http://ai.example/v1"}))
        self.screen("routines")
        self.open_line("Trier mes mails", self.card("À installer"))
        self.see("Facultatif", self.sheet)
        expect(self.field("Une IA, pour les expéditeurs nouveaux", self.sheet)).to_have_value("")
        self.field("Reçus depuis combien de jours au plus", self.sheet).fill("3650")
        self.press("Essayer")
        self.see("Avion : Vol de juin", self.sheet)
        self.assertEqual(len(box.subjects("INBOX")), 2)
        self.press("Installer")
        line = self.card("Tes routines").locator("li").filter(has_text="Trier mes mails")
        line.get_by_role("button", name="Lancer").click()
        expect(line.get_by_text("Dernier")).to_be_visible()
        self.assertEqual((box.subjects("INBOX"), box.subjects("Voyages")), (["Samedi"], ["Vol de mai", "Vol de juin"]))

    def test_what_to_do_first_on_the_site_is_said(self) -> None:
        ident = self.dashboard.connections.save(Draft("files-dropbox", settings={"client_id": "app"})).id
        token = {"access_token": "granted", "expires_at": 9e12, "scope": "files.metadata.read"}
        self.dashboard.store.write(f"secrets/{ident}.json", {TOKEN_KEY: token})
        self.screen("routines")
        self.open_line("Ranger un dossier", self.card("À installer"))
        self.see("Attend ton autorisation", self.sheet)
        self.press("Autoriser")
        self.see("coche « files.content.write »", self.sheet)
        self.see("déplacer tes fichiers", self.sheet)


class Rhythms(BrowserTest):
    """The card « Synchronisation » of the routines."""

    def setUp(self) -> None:
        super().setUp()
        self.install()
        self.news = self.dashboard.save(Draft("news-hackernews"))
        self.sky = self.dashboard.save(Draft("weather-open-meteo", settings={"city": "Lyon"}))
        self.screen("routines")
        self.sync = self.card("Synchronisation")

    def schedule(self, ident: str) -> dict[str, Any]:
        """The rhythm kept by the server."""
        return self.dashboard.connections.schedule(self.dashboard.connections.get(ident)).to_dict()

    def frequency(self, name: str, area: Locator | None = None) -> Locator:
        """The choice at the end of the line of a service."""
        return (area or self.sync).get_by_label(f"Fréquence de {name}")

    def choose(self, name: str, label: str) -> None:
        """Choose a frequency on its line, and wait until it is kept."""
        with self.page.expect_response("**/api/schedule"):
            self.frequency(name).select_option(label=label)

    def due_in(self, ident: str, minutes: int) -> bool:
        """Whether a service will be read again within some minutes."""
        moment = datetime.now(self.dashboard.connections.zone()) + timedelta(minutes=minutes)
        return ident in [item.id for item in self.collector.due(moment)]

    def test_a_frequency_is_chosen_on_its_line(self) -> None:
        self.choose("Hacker News", "Toutes les 3 h")
        expect(self.frequency("Hacker News")).to_have_value("180")
        self.assertEqual(self.schedule(self.news)["minutes"], 180)
        self.assertEqual((self.due_in(self.news, 179), self.due_in(self.news, 181)), (False, True))
        self.assertTrue(self.due_in(self.sky, 31))  # the other keeps its own

    def test_the_same_for_all_then_the_one_each_service_advises(self) -> None:
        self.choose("tous les services", "Matin et soir")
        self.see("Chaque jour à 7 h 30 et 18 h 30", self.sync)
        expect(self.frequency("Hacker News")).to_have_value("07:30,18:30")
        expect(self.frequency("Open-Meteo")).to_have_value("07:30,18:30")
        self.assertEqual(self.schedule(self.sky)["hours"], ("07:30", "18:30"))
        self.choose("tous les services", "Conseillée pour chacun")
        expect(self.frequency("Hacker News")).to_have_value("30")
        self.assertEqual(self.dashboard.connections.config()["schedules"], {})

    def test_a_composed_rhythm_says_itself_and_stays(self) -> None:
        self.frequency("Hacker News").select_option(label="Personnalisée…")
        self.field("Toutes les", self.sync).fill("2")
        self.sync.get_by_label("Unité").select_option(label="heures")
        for day in ("samedi", "dimanche"):
            self.sync.get_by_role("button", name=day).click()
        self.sync.get_by_label("Pas avant").fill("08:00")
        self.sync.get_by_label("Pas après").fill("20:00")
        self.sync.get_by_label("Pas après").blur()
        self.see("Toutes les 2 h, du lundi au vendredi, de 8 h à 20 h", self.sync)
        self.press("Enregistrer")
        self.see("Toutes les 2 h, du lundi au vendredi, de 8 h à 20 h", self.sync)
        expect(self.frequency("Hacker News")).to_have_value("composed")
        kept = self.schedule(self.news)
        self.assertEqual((kept["minutes"], kept["days"], kept["start"]), (120, (1, 2, 3, 4, 5), "08:00"))

    def test_chosen_hours_are_added_and_taken_away(self) -> None:
        self.open_line("Hacker News", self.sync)
        self.field("Rythme", self.sync).select_option(label="À heures fixes")
        self.press("Ajouter une heure")
        self.sync.get_by_label("Heure de passage 2").fill("21:15")
        self.press("Ajouter une heure")
        self.sync.get_by_role("button", name="Retirer").first.click()
        self.press("Enregistrer")
        self.see("Chaque jour à 12 h et 21 h 15", self.sync)
        self.assertEqual(self.schedule(self.news)["hours"], ("12:00", "21:15"))

    def test_what_does_not_hold_is_refused_and_can_be_corrected(self) -> None:
        self.expected = [400]
        self.open_line("Hacker News", self.sync)
        self.field("Toutes les", self.sync).fill("2")
        self.press("Enregistrer")
        self.see("Laisse entre 5 minutes et 7 jours", self.sync)
        self.field("Toutes les", self.sync).fill("10")
        self.press("Enregistrer")
        expect(self.frequency("Hacker News")).to_be_visible()
        self.assertEqual(self.schedule(self.news)["minutes"], 10)

    def test_the_field_being_typed_in_stays_the_one_that_is_typed_in(self) -> None:
        self.expected = [400]
        self.page.add_init_script(LATE_REDRAW)
        self.home()
        self.screen("routines")
        self.open_line("Hacker News", self.sync)
        self.field("Toutes les", self.sync).fill("2")
        self.press("Enregistrer")
        self.see("Laisse entre 5 minutes et 7 jours", self.sync)
        self.field("Toutes les", self.sync).select_text()
        self.page.wait_for_timeout(2 * LATE_MS)
        self.page.keyboard.type("10")
        expect(self.field("Toutes les", self.sync)).to_have_value("10")

    def test_only_on_demand_then_synchronised_by_hand(self) -> None:
        self.choose("Hacker News", "À la demande")
        expect(self.frequency("Hacker News")).to_have_value("off")
        self.assertFalse(self.due_in(self.news, 100_000))
        before = self.internet.asked.count("hn.algolia.com")
        self.press("Tout synchroniser")
        expect(self.sync.get_by_role("button", name="Tout synchroniser")).to_be_enabled()
        self.open_line("Hacker News", self.sync)
        self.press("Synchroniser maintenant")
        self.see("C'est fait.", self.sync)
        self.assertEqual(self.internet.asked.count("hn.algolia.com"), before + 2)

    def test_a_reading_that_fails_says_why_on_its_line(self) -> None:
        self.internet.down.add("hn.algolia.com")
        self.press("Tout synchroniser")
        self.see("hn.algolia.com est injoignable", self.sync)
        self.open_line("Hacker News", self.sync)
        self.sync.get_by_text("Derniers passages").click()
        self.see("Échec : hn.algolia.com est injoignable", self.sync)

    def test_a_pause_stops_everything_until_it_ends(self) -> None:
        self.sync.get_by_role("switch", name="Passages automatiques").click()
        self.see("En pause", self.sync)
        self.assertTrue(self.dashboard.connections.config()["paused"])
        with mock.patch.object(self.collector, "refresh_due") as passed:
            self.page.wait_for_timeout(300)
            passed.assert_not_called()
            self.sync.get_by_role("switch", name="Passages automatiques").click()
            expect(self.sync.get_by_text("En pause")).to_have_count(0)
            self.page.wait_for_timeout(300)
            passed.assert_called()

    def test_the_background_reads_at_the_rhythm_chosen(self) -> None:
        """The clock of the schedule is moved: the service is read by itself, and the line says when."""
        self.choose("Hacker News", "Toutes les 5 min")
        expect(self.frequency("Hacker News")).to_have_value("5")
        before = self.internet.asked.count("hn.algolia.com")
        self.page.wait_for_timeout(300)
        self.assertEqual(self.internet.asked.count("hn.algolia.com"), before)
        later = datetime.now(self.dashboard.connections.zone()) + timedelta(minutes=6)
        with mock.patch("kit.collector.datetime", mock.Mock(wraps=datetime, now=lambda zone: later.astimezone(zone))):
            self.page.wait_for_timeout(500)
        self.assertGreater(self.internet.asked.count("hn.algolia.com"), before)


class ElsewhereToo(BrowserTest):
    """The same choice, where the service itself is chosen."""

    def test_while_plugging_in_then_from_its_settings(self) -> None:
        self.install()
        self.parts()
        card = self.card("Actu")
        self.open_line("Hacker News", card)
        self.field("Fréquence de synchronisation", card).select_option(label="Toutes les heures")
        self.press("Enregistrer")
        self.see("À jour", card)
        (connection,) = self.dashboard.connections.all()
        self.assertEqual(self.dashboard.connections.schedule(connection).minutes, 60)
        self.open_line("Hacker News", card)
        expect(self.field("Fréquence de synchronisation", card)).to_have_value("60")

    def test_from_the_menu_of_a_card(self) -> None:
        self.install()
        ident = self.dashboard.save(Draft("news-hackernews"))
        self.home()
        self.screen("actu")
        self.page.locator(".rk-kebab:visible").first.click()
        self.open_line("Régler la fréquence", self.page.locator(".rk-menu.ouvert"))
        sheet = self.page.locator(".rk-fiche")
        with self.page.expect_response("**/api/schedule"):
            sheet.get_by_label("Fréquence de Hacker News").select_option(label="Toutes les 15 min")
        expect(sheet.get_by_label("Fréquence de Hacker News")).to_have_value("15")
        self.assertEqual(self.dashboard.connections.schedule(self.dashboard.connections.get(ident)).minutes, 15)

    def test_in_the_assistant(self) -> None:
        self.claim()
        self.dashboard.save(Draft("news-hackernews"))
        self.page.reload()
        self.press("Continuer")
        for _ in range(len(self.dashboard.state()["capabilities"]) + 1):
            if self.page.get_by_role("heading", name="À quelle fréquence les relire ?").is_visible():
                break
            self.page.locator(".kit-end").get_by_role("button").last.click()
        self.page.get_by_label("Fréquence de Hacker News").select_option(label="Toutes les 6 h")
        expect(self.page.get_by_label("Fréquence de Hacker News")).to_have_value("360")
        self.press("Continuer")
        self.see("C'est prêt")


class OnThePhone(BrowserTest):
    """What opens on a small screen is in sight."""

    size = PHONE

    def test_a_form_opens_under_the_header(self) -> None:
        self.install()
        for provider in ("news-hackernews", "news-google", "news-mastodon", "calendar-holidays"):
            self.dashboard.save(Draft(provider))
        self.screen("routines")
        sync = self.card("Synchronisation")
        self.open_line("Mastodon", sync)
        title = sync.get_by_role("heading", name="Mastodon")
        expect(title).to_be_in_viewport()
        header = self.page.evaluate("() => document.querySelector('.rk-onglets').getBoundingClientRect().bottom")
        box = title.bounding_box()
        assert box is not None
        self.assertGreaterEqual(box["y"], header)


if __name__ == "__main__":
    unittest.main()
