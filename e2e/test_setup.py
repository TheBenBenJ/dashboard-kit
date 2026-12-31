"""The first installation, and every service plugged in the way a person does it: choice, form, trial, saving."""

import json
import re
import unittest
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from e2e.stand_ins import PASSWORD, install_program
from e2e.support import BrowserTest, Locator, expect
from kit.capabilities import BY_ID

EXPORT = "Date;Libellé;Montant\n24/12/2026;EPICERIE;-12,50\n23/12/2026;SALAIRE;1500,00\n"
APP_PASSWORD = {"Mot de passe d'application": PASSWORD}
MAILBOX = {"Adresse mail": "alice@example.org", **APP_PASSWORD}
READER = {"Adresse": "https://reader.example/api/greader.php", "Identifiant": "alice"}
IN_USE = {"ai": ["claude"], "notify": ["ntfy"]}  # what a module of the program says it uses
MUSIC_SERVER = {"Adresse du serveur": "https://music.example", "Nom d'utilisateur": "alice", "Mot de passe": PASSWORD}


@dataclass(frozen=True)
class Plug:
    """One service to plug in: the name of its line, what is typed or chosen, and what the trial answers."""

    provider: str
    line: str
    answer: str
    typed: dict[str, str] = field(default_factory=dict)
    chosen: dict[str, str] = field(default_factory=dict)
    file: str = ""
    oauth: bool = False
    saved: str = ""  # what its line says once saved, when it is not the usual words


PLUGS = {
    "ai": (
        Plug("ai-anthropic", "Clé API Claude", "Claude répond", {"Clé": PASSWORD}),
        Plug("ai-command", "Programme installé sur cette machine", "L'outil répond"),
        Plug(
            "ai-openai-url",
            "Adresse d'un modèle",
            "Le modèle un-modele répond",
            {"Adresse": "https://models.example/v1"},
            {"Service": "Autre adresse"},
        ),
    ),
    "calendar": (
        Plug("calendar-link", "Lien d'agenda", "1 rendez-vous", {"Lien de l'agenda": "https://calendar.example/a"}),
        Plug(
            "calendar-caldav",
            "iCloud, Nextcloud ou CalDAV",
            "1 rendez-vous dans : Maison",
            {"Identifiant": "alice", **APP_PASSWORD},
        ),
        Plug("calendar-holidays", "Jours fériés et vacances scolaires", "Prochaine date"),
        Plug(
            "calendar-google",
            "Compte Google",
            "1 rendez-vous dans : Perso",
            {"Client ID": "app", "Client secret": "hidden"},
            oauth=True,
        ),
    ),
    "mail": (Plug("mail-imap", "Boîte mail", "1 mail non lu", MAILBOX),),
    "bank": (
        Plug("bank-bankin", "Bankin'", "1 compte, 0 opération", MAILBOX),
        Plug(
            "bank-csv",
            "Fichier de ma banque",
            "2 opérations, du 23/12/2026 au 24/12/2026",
            {"Banque": "Ma banque", "Solde actuel": "1 200,50"},
            file="Fichier OFX ou CSV",
        ),
    ),
    "weather": (
        Plug("weather-open-meteo", "Open-Meteo", "Lyon : 7 °C", {"Ville": "Lyon"}),
        Plug("weather-met-norway", "MET Norway (yr.no)", "Lyon : 6 °C", {"Ville": "Lyon"}),
        Plug("weather-openweather", "OpenWeather", "Lyon : 5 °C", {"Ville": "Lyon", "Clé": PASSWORD}),
    ),
    "news": (
        Plug("news-rss", "Journaux et sites", "articles"),
        Plug("news-google", "Google Actualités", "4 articles"),
        Plug("news-hackernews", "Hacker News", "1 article"),
        Plug("news-mastodon", "Mastodon", "1 article"),
        Plug("news-reader", "FreshRSS ou Miniflux", "1 article", {**READER, "Mot de passe de l'API": PASSWORD}),
    ),
    "music": (
        Plug("music-deezer", "Deezer", "Profil trouvé", {"Ton profil": "123"}),
        Plug(
            "music-lastfm",
            "Last.fm",
            "1 écoute récente",
            {"Nom d'utilisateur": "alice", "Clé (API key)": PASSWORD},
        ),
        Plug("music-listenbrainz", "ListenBrainz", "1 écoute récente", {"Nom d'utilisateur": "alice"}),
        Plug("music-subsonic", "Serveur de musique (Navidrome, Subsonic)", "1 playlist", MUSIC_SERVER),
        Plug("music-spotify", "Spotify", "1 écoute récente, 1 playlist", {"Client ID": "app"}, oauth=True),
    ),
    "health": (
        Plug(
            "health-phone",
            "Montre et téléphone",
            "L'adresse est prête",
            chosen={"Ta montre": "Garmin"},
            saved="Attend le premier envoi",
        ),
        Plug(
            "health-strava",
            "Strava",
            "1 séance en deux mois",
            {"Client ID": "app", "Client Secret": PASSWORD},
            oauth=True,
        ),
        Plug("health-intervals", "Intervals.icu", "1 jour mesuré", {"Clé API": PASSWORD}),
    ),
    "treatment": (Plug("treatment-list", "Liste de médicaments", "Ta liste est prête", saved="Écrit dans l’écran"),),
    "files": (
        Plug(
            "files-folder",
            "iCloud Drive ou dossier de la machine",
            "1 fichier dans 1 dossier",
            {"Chemin du dossier": "~"},
            {"Quel dossier": "Dossier de la machine"},
        ),
        Plug(
            "files-google",
            "Google Drive",
            "1 fichier dans 1 dossier",
            {"Client ID": "app", "Client secret": PASSWORD},
            oauth=True,
        ),
        Plug(
            "files-webdav",
            "Nextcloud, kDrive ou WebDAV",
            "1 dossier et 0 fichier au premier niveau",
            {
                "Adresse WebDAV": "https://cloud.example/remote.php/dav/files/alice/",
                "Identifiant": "alice",
                **APP_PASSWORD,
            },
        ),
        Plug("files-dropbox", "Dropbox", "1 fichier dans 1 dossier", {"App key": "app"}, oauth=True),
    ),
    "notes": (
        Plug("notes-page", "Notes écrites ici", "Tout est prêt", saved="Écrit dans l’écran"),
        Plug(
            "notes-machine",
            "Application ou dossier de la machine",
            "1 note.",
            {"Chemin": "~/.notes"},
            {"Où sont-elles": "Dossier de la machine"},
        ),
        Plug(
            "notes-nextcloud",
            "Nextcloud Notes",
            "1 note.",
            {"Adresse de ton Nextcloud": "https://cloud.example", "Identifiant": "alice", **APP_PASSWORD},
        ),
        Plug(
            "notes-joplin",
            "Joplin",
            "1 note.",
            {"Jeton d'autorisation": PASSWORD, "Adresse": "http://joplin.example:41184"},
        ),
        Plug("notes-notion", "Notion", "1 note.", {"Jeton": PASSWORD}),
    ),
    "notify": (
        Plug("notify-ntfy", "ntfy, sur le téléphone", "regarde ton téléphone", {"Nom du sujet": "alice-dashboard"}),
        Plug("notify-telegram", "Telegram", "Message envoyé", {"Clé du bot": PASSWORD}),
        Plug(
            "notify-webhook",
            "Discord, Slack ou une adresse",
            "regarde s'il est arrivé",
            {"Adresse du webhook": "https://hook.example/1"},
        ),
    ),
}


class Assistant(BrowserTest):
    """The first opening, up to the page."""

    def test_the_whole_first_installation(self) -> None:
        install_program(self.programs, "claude")
        self.claim()
        self.field("Ton prénom").fill("Alice")
        self.press("Continuer")
        self.see("Que veux-tu voir ?")
        self.page.get_by_role("switch", name="Mails").click()
        self.press("Continuer")
        self.see("Où sont tes rendez-vous ?")
        self.open_line("Lien d'agenda")
        self.field("Lien de l'agenda").fill("https://calendar.example/a")
        self.press("Enregistrer")
        self.see("À jour")
        self.press("Continuer")
        for question in (
            "tes comptes ?",
            "Quels journaux",
            "Où écoutes-tu",
            "tes mesures et tes séances",
            "Où sont tes fichiers ?",
            "Où sont tes notes ?",
            "Quel temps",
        ):
            self.see(question)
            self.press("Plus tard")
        self.see("Quelle IA veux-tu utiliser ?")
        self.press("Brancher")
        self.see("Claude est branché.")
        self.press("Continuer")
        self.see("Où veux-tu recevoir tes messages ?")
        self.press("Plus tard")
        self.see("À quelle fréquence les relire ?")
        self.page.get_by_label(re.compile("Fréquence de")).last.select_option("60")
        self.press("Continuer")
        self.see("Que doit-il faire tout seul ?")
        self.press("Continuer")
        self.see("C'est prêt")
        self.press("Ouvrir mon Dashboard")
        self.see("Déjeuner avec Bob")
        calendar = self.dashboard.connections.all()[0]
        self.assertEqual(self.dashboard.connections.schedule(calendar).minutes, 60)

    def test_a_wrong_code_then_the_password_opens_it_again(self) -> None:
        self.expected = [403]
        self.page.goto(self.address)
        self.page.get_by_label("Code affiché dans le terminal").fill("faux")
        self.page.get_by_label("Choisis un mot de passe").fill("un mot de passe")
        self.press("Commencer")
        self.see("Ce code n'est pas le bon")
        self.page.get_by_label("Code affiché dans le terminal").fill(self.code)
        self.press("Commencer")
        self.see("Bienvenue")
        self.page.context.clear_cookies()
        self.page.goto(self.address)
        self.page.get_by_label("Mot de passe").fill("un mot de passe")
        self.page.keyboard.press("Enter")
        self.see("Bienvenue")


class FromAnotherDevice(BrowserTest):
    """A dashboard on a server, opened by its name: browsers trust plain HTTP less than `localhost`."""

    host = "nas.example"

    def test_it_is_installed_and_an_address_is_copied(self) -> None:
        self.install()
        self.assertFalse(self.page.evaluate("window.isSecureContext"))
        self.parts()
        card = self.card("Musique")
        self.open_line("Spotify", card)
        card.get_by_role("button", name="Copier").first.click()
        self.see("Copié.")
        field = self.field("Client ID", card)
        field.press("Control+V")
        expect(field).to_have_value(f"http://127.0.0.1:{self.port}/oauth/callback")


class ThePhone(BrowserTest):
    """What a phone sends by itself, from the address copied in the form to the page."""

    def test_the_address_of_the_form_receives_the_steps(self) -> None:
        self.install()
        self.parts()
        card = self.card("Santé")
        self.open_line("Montre et téléphone", card)
        address = card.get_by_text(re.compile("/in/.+/health-phone$"))
        self.field("Ton téléphone", card).select_option(label="iPhone")
        self.see("Health Auto Export", card)
        sent_to = address.inner_text()
        self.see("ton téléphone ne la joindra pas", card)
        self.assertTrue(sent_to.startswith(f"http://localhost:{self.port}/in/"), sent_to)
        card.get_by_role("button", name="Enregistrer").click()
        self.see("Attend le premier envoi", card)
        now = datetime.now(ZoneInfo("Europe/Paris"))
        steps = {"date": f"{now:%Y-%m-%d %H:%M:%S %z}", "qty": 4321, "source": "Montre"}
        metric = {"name": "step_count", "units": "count", "data": [steps]}
        phone = self.playwright.request.new_context()
        self.addCleanup(phone.dispose)
        self.assertEqual(phone.post(sent_to, data={"data": {"metrics": [metric]}}).status, 200)
        self.home()
        self.screen("sante")
        self.see("Pas par jour")
        self.parts()
        self.see("Dernier envoi", self.card("Santé"))


class EveryService(BrowserTest):
    """Each provider, from the screen of the services: chosen, filled, tried, saved, read, then unplugged."""

    def setUp(self) -> None:
        super().setUp()
        install_program(self.programs, "claude")
        (self.home_folder / "Papiers").mkdir()
        (self.home_folder / "Papiers" / "Bail.pdf").write_bytes(b"%PDF-1.4")
        (self.home_folder / ".notes").mkdir()
        (self.home_folder / ".notes" / "Menu.md").write_text("Soupe", encoding="utf-8")
        self.install()

    def check(self, capability: str) -> None:
        """Plug in, read and unplug each service of a capability, one at a time."""
        known = self.dashboard.connections.providers.values()
        expected = {item.manifest.id for item in known if item.manifest.capability == capability}
        self.assertEqual({plug.provider for plug in PLUGS[capability]}, expected)
        for plug in PLUGS[capability]:
            with self.subTest(provider=plug.provider):
                self.plug(capability, plug)
                self.unplug(capability, plug)
        self.assertEqual(self.dashboard.connections.all(), [])

    def test_ai(self) -> None:
        self.check("ai")

    def test_calendar(self) -> None:
        self.check("calendar")

    def test_mail(self) -> None:
        self.check("mail")

    def test_bank(self) -> None:
        self.check("bank")

    def test_weather(self) -> None:
        self.check("weather")

    def test_news(self) -> None:
        self.check("news")

    def test_music(self) -> None:
        self.check("music")

    def test_health(self) -> None:
        self.check("health")

    def test_files(self) -> None:
        self.check("files")

    def test_notes(self) -> None:
        self.check("notes")

    def test_notify(self) -> None:
        self.check("notify")

    def sources(self, capability: str) -> Locator:
        """The card of a capability, on the screen of the services."""
        self.home()
        self.parts()
        return self.card(BY_ID[capability].label)

    def plug(self, capability: str, plug: Plug) -> None:
        """Fill the form, try it, save it, and wait for what the service gives."""
        card = self.sources(capability)
        self.open_line(plug.line, card)
        for label, value in plug.chosen.items():
            self.field(label, card).select_option(label=value)
        for label, value in plug.typed.items():
            self.field(label, card).fill(value)
        if plug.file:
            export = {"name": "export.csv", "mimeType": "text/csv", "buffer": EXPORT.encode("cp1252")}
            self.field(plug.file, card).set_input_files(files=[export])
        if plug.oauth:
            self.grant(card)
        card.get_by_role("button", name="Tester").click()
        self.see(plug.answer, card)
        expect(card.locator(".kit-failed:visible")).to_have_count(0)
        card.get_by_role("button", name="Enregistrer").click()
        self.see(plug.saved or ("À jour" if BY_ID[capability].shape else "Branché"), card)

    def grant(self, card: Locator) -> None:
        """Save the application, accept the access on the site of the service, then open the settings again."""
        card.get_by_role("button", name="Enregistrer").click()
        with self.page.context.expect_page() as opened:
            card.get_by_role("button", name="Autoriser").click()
        expect(opened.value.get_by_text("Accès accordé")).to_be_visible()
        opened.value.close()
        self.see("À jour", card)
        (connection,) = self.dashboard.connections.all()
        self.open_line(connection.name, card)

    def unplug(self, capability: str, plug: Plug) -> None:
        """Open the service again and take it away."""
        (connection,) = self.dashboard.connections.all()
        self.assertEqual(connection.provider, plug.provider)
        self.assertFalse(self.collector.entry(connection.id).get("error"))
        card = self.sources(capability)
        self.open_line(connection.name, card)
        card.get_by_role("button", name="Débrancher").click()
        self.see("Débranché.")
        self.assertIn(connection.name, self.questions.pop())


class Gallery(BrowserTest):
    """The services as squares: a brand, and all its account brings."""

    def setUp(self) -> None:
        super().setUp()
        install_program(self.programs, "claude")
        self.install()
        self.screen("services")

    def sheet(self, brand: str, *, plugged: bool = False) -> Locator:
        """Touch the square of a brand."""
        self.page.get_by_role("button", name=f"{'Ouvrir' if plugged else 'Brancher'} {brand}", exact=True).click()
        sheet = self.page.get_by_role("dialog", name=brand)
        expect(sheet).to_be_visible()
        return sheet

    def test_one_access_opens_the_mails_then_the_agenda_of_the_same_account(self) -> None:
        sheet = self.sheet("iCloud")
        self.open_line("Mails", sheet)
        self.field("Adresse mail", sheet).fill("alice")
        self.field("Mot de passe d'application", sheet).fill(PASSWORD)
        sheet.get_by_role("button", name="Enregistrer").click()
        self.see("À jour", sheet)
        self.see("Avec l'accès que tu as déjà donné", sheet)
        sheet.get_by_role("button", name="Ajouter", exact=True).click()
        self.see("iCloud est branché.")
        self.page.get_by_role("button", name="Fermer").click()
        self.see("Mails, Agenda", self.card("Branchés"))
        kept = [self.dashboard.connections.context(item) for item in self.dashboard.connections.all()]
        self.assertEqual([(item.text("user"), item.text("password")) for item in kept], [("alice", PASSWORD)] * 2)

    def test_what_the_machine_has_is_plugged_in_at_one_touch(self) -> None:
        self.see("Claude", self.card("Déjà sur cette machine"))
        sheet = self.sheet("Claude")
        sheet.get_by_role("button", name="Brancher", exact=True).click()
        self.see("Claude est branché.")
        self.page.get_by_role("button", name="Fermer").click()
        self.see("Claude", self.card("Branchés"))

    def test_a_service_a_module_uses_is_active_and_can_still_be_plugged_in(self) -> None:
        """The program works with it by itself, so it is not offered as new; a routine of the kit may still need it."""
        data = self.dashboard.store.folder / "engine" / "data"
        for name, text in {"stores/jour.json": "{}", "output/services.json": json.dumps(IN_USE)}.items():
            (data / name).parent.mkdir(parents=True)
            (data / name).write_text(text, encoding="utf-8")
        self.dashboard.has_program = True
        self.home()
        self.screen("services")
        active = self.card("Actifs dans le moteur")
        self.see("ntfy", active)
        self.see("Claude", active)
        for title in ("Branchés", "Déjà sur cette machine"):
            expect(self.page.get_by_text(title, exact=True)).to_have_count(0)
        expect(self.page.get_by_role("button", name="Brancher ntfy", exact=True)).to_have_count(0)

        active.get_by_role("button", name="Voir ntfy", exact=True).click()
        sheet = self.page.get_by_role("dialog", name="ntfy")
        self.see("Actif dans le moteur", sheet)
        self.see("Pour tes routines", sheet)
        self.open_line("Notifications", sheet.locator(".rk-liste").nth(1))
        expect(self.field("Nom du sujet", sheet)).to_be_visible()
        self.page.get_by_role("button", name="Fermer").click()
        active.get_by_role("button", name="Voir Claude", exact=True).click()
        sheet = self.page.get_by_role("dialog", name="Claude")
        self.see("Actif dans le moteur", sheet)
        expect(sheet.get_by_role("button", name="Brancher", exact=True)).to_be_visible()  # found on the machine
        self.page.get_by_role("button", name="Fermer").click()

        self.press("Par rubrique")
        card = self.card("Notifications")
        self.see("ntfy", card)
        self.see("Actif dans le moteur", card)
        self.see("Brancher autre chose", card)

    def test_a_brand_is_found_by_its_name_or_by_what_it_brings(self) -> None:
        card = self.card("À brancher")
        squares = card.locator(".kit-carre")
        search = card.get_by_role("searchbox", name="Chercher un service")
        search.fill("spot")
        expect(squares).to_have_count(1)
        search.fill("meteo")
        self.see("Open-Meteo", card)
        expect(card.get_by_text("Spotify", exact=True)).to_have_count(0)
        search.fill("introuvable")
        self.see("Aucun service à ce nom.", card)

    def test_a_brand_that_does_one_thing_opens_on_its_form(self) -> None:
        sheet = self.sheet("Open-Meteo")
        self.field("Ville", sheet).fill("Lyon")
        sheet.get_by_role("button", name="Enregistrer").click()
        self.see("À jour", sheet)
        self.page.get_by_role("button", name="Fermer").click()
        sheet = self.sheet("Open-Meteo", plugged=True)
        self.open_line("Météo", sheet.locator(".rk-liste"))
        sheet.get_by_role("button", name="Débrancher").click()
        self.see("Débranché.")
        self.page.get_by_role("button", name="Fermer").click()
        expect(self.page.get_by_role("button", name="Brancher Open-Meteo", exact=True)).to_be_visible()


class Mishaps(BrowserTest):
    """What goes wrong while a service is plugged in is said where the person looks, and nothing typed is lost."""

    def setUp(self) -> None:
        super().setUp()
        self.install()
        self.parts()

    def fill(self, card: Locator, values: dict[str, str]) -> None:
        for label, value in values.items():
            self.field(label, card).fill(value)

    def save(self, card: Locator) -> None:
        card.get_by_role("button", name="Enregistrer").click()
        self.see("À jour", card)

    def test_a_wrong_password_is_said_and_the_form_stays(self) -> None:
        self.expected = [400]
        card = self.card("Mails")
        self.open_line("Boîte mail", card)
        self.fill(card, {**MAILBOX, "Mot de passe d'application": "wrong"})
        card.get_by_role("button", name="Tester").click()
        self.see("refuse l'adresse ou le mot de passe", card)
        expect(self.field("Adresse mail", card)).to_have_value("alice@example.org")
        self.fill(card, APP_PASSWORD)
        self.save(card)

    def test_a_missing_answer_is_named(self) -> None:
        self.expected = [400]
        card = self.card("Météo")
        self.open_line("Open-Meteo", card)
        card.get_by_role("button", name="Enregistrer").click()
        self.see("Il manque : Ville", card)
        self.assertEqual(self.dashboard.connections.all(), [])

    def test_a_service_saved_while_it_is_down_says_why_then_recovers(self) -> None:
        self.internet.down.add("hn.algolia.com")
        card = self.card("Actu")
        self.open_line("Hacker News", card)
        card.get_by_role("button", name="Enregistrer").click()
        self.see("hn.algolia.com", card)
        self.internet.down.clear()
        self.screen("routines")
        self.press("Tout synchroniser")
        self.parts()
        self.see("À jour", self.card("Actu"))

    def test_the_mailbox_already_plugged_serves_the_bank(self) -> None:
        mails, bank = self.card("Mails"), self.card("Banque")
        self.open_line("Boîte mail", mails)
        self.fill(mails, MAILBOX)
        self.save(mails)
        self.open_line("Bankin'", bank)
        expect(self.field("Mot de passe d'application", bank)).to_have_count(0)
        self.save(bank)

    def test_two_calendars_keep_their_names_and_one_is_left_out(self) -> None:
        card = self.card("Agenda")
        for name in ("Famille", "Travail"):
            if self.dashboard.connections.all():
                card.get_by_role("button", name="Ajouter une source").click()
            self.open_line("Lien d'agenda", card)
            self.fill(card, {"Lien de l'agenda": "https://calendar.example/a", "Nom de cette connexion": name})
            self.save(card)
            self.see(name, card)
        card.get_by_role("switch", name="Travail").click()
        self.see("Coupé", card)
        self.screen("accueil")
        self.see("Déjeuner avec Bob")

    def test_another_weather_replaces_the_former_one(self) -> None:
        card = self.card("Météo")
        self.open_line("Open-Meteo", card)
        self.fill(card, {"Ville": "Lyon"})
        self.save(card)
        card.get_by_role("button", name="Changer de source").click()
        self.open_line("MET Norway (yr.no)", card)
        self.fill(card, {"Ville": "Lyon"})
        self.save(card)
        self.assertEqual([item.provider for item in self.dashboard.connections.all()], ["weather-met-norway"])


if __name__ == "__main__":
    unittest.main()
