"""The page once installed: what it shows at once, what it never loses, and the choices of the settings."""

import re
import unittest
from unittest import mock

from playwright.sync_api import Locator

from e2e.stand_ins import PASSWORD, SUMMARY, install_program
from e2e.support import PHONE, SECRET, BrowserTest, expect, typeset
from kit.connections import Draft
from kit.engine import Engine
from kit.server import SETTINGS

AWAY = """() => {
    Object.defineProperty(document, 'hidden', { value: true, configurable: true });
    document.dispatchEvent(new Event('visibilitychange'));
}"""
SLOW_MS = 2000
# The page reads its data once at the start, then after each change: the answer to the first change is held back.
SLOW_FIRST_REDRAW = (
    f"const SLOW_MS = {SLOW_MS};"
    + """
  const real = window.fetch;
  let reads = 0;
  window.fetch = async (path, options) => {
    const answer = await real(path, options);
    const isSlow = String(path).includes('/brief-data.json') && ++reads === 2;
    if (isSlow) await new Promise((go) => setTimeout(go, SLOW_MS));
    return answer;
  };
"""
)
FRAME = "() => new Promise((seen) => requestAnimationFrame(() => setTimeout(seen)))"
# A device too busy to say at once what left the screen and what came back: it tells both together.
LATE_MS = 400
LATE_SIGHT = (
    f"const LATE_MS = {LATE_MS};"
    + """
  const Real = window.IntersectionObserver;
  window.IntersectionObserver = class extends Real {
    constructor(tell, options) {
      let told = [];
      super((entries) => {
        if (!told.length) setTimeout(() => tell(told.splice(0)), LATE_MS);
        told.push(...entries);
      }, options);
    }
  };
"""
)
REDRAWN_MS = 500  # the page has drawn again what a change left
CALENDAR = Draft("calendar-link", settings={"link": "https://calendar.example/a"})
NEWS = Draft("news-hackernews")
BANK = Draft(
    "bank-bankin", settings={"service": "other", "host": "imap.example", "user": "a@example.org", "password": PASSWORD}
)


class Following(BrowserTest):
    """The page follows what changes, and leaves alone what somebody is doing."""

    def setUp(self) -> None:
        super().setUp()
        self.install()

    def test_what_is_plugged_in_from_the_home_page_is_shown_at_once(self) -> None:
        self.see("Aucun agenda branché")
        self.press("Brancher un agenda")
        self.open_line("Lien d'agenda", self.page.locator(".rk-fiche"))
        self.field("Lien de l'agenda").fill("https://calendar.example/a")
        self.press("Enregistrer")
        expect(self.page.get_by_text("Aucun agenda branché")).to_have_count(0)
        self.see("Déjeuner avec Bob")

    def test_two_changes_in_a_row_are_both_drawn(self) -> None:
        """What the first one reads arrives after the second one is made: the page must read again."""
        self.dashboard.save(NEWS)
        self.dashboard.save(CALENDAR)
        self.page.add_init_script(SLOW_FIRST_REDRAW)
        self.home()
        self.see("Déjeuner avec Bob")
        self.parts()
        for name in ("Actu", "Agenda"):
            self.card(name).get_by_role("switch").first.click()
            self.page.wait_for_timeout(REDRAWN_MS)
        self.page.wait_for_timeout(SLOW_MS)
        self.screen("accueil")
        expect(self.page.get_by_text("Déjeuner avec Bob")).to_have_count(0)

    def test_what_is_typed_survives_new_data_and_an_absence(self) -> None:
        """A person fills a form, leaves for the site of the service, and meanwhile the data of the page changes."""
        self.parts()
        card = self.card("Agenda")
        self.open_line("Compte Google", card)
        self.field("Client ID", card).fill("typed-before-leaving")
        card.get_by_role("heading", name="Compte Google").click()  # the last touch is not in a field
        self.dashboard.save(NEWS)
        with self.page.expect_response("**/status"):
            self.page.evaluate("() => window.rkProbe()")
        with self.page.expect_response("**/brief-data.json"):
            self.page.wait_for_timeout(100)
            self.page.evaluate(AWAY)
        self.page.wait_for_timeout(300)
        expect(self.field("Client ID", card)).to_have_value("typed-before-leaving")
        self.screen("actu")
        self.see("A small tool")

    def test_a_service_changed_elsewhere_is_seen_when_the_screen_comes_back(self) -> None:
        self._change_elsewhere()

    def test_it_is_seen_too_on_a_busy_device(self) -> None:
        self.page.add_init_script(LATE_SIGHT)
        self.home()
        self._change_elsewhere()

    def _change_elsewhere(self) -> None:
        """Plug a service in from another device while its screen is away."""
        self.parts()
        self.page.wait_for_timeout(LATE_MS)
        self.screen("accueil")
        self.page.evaluate(FRAME)  # nobody leaves a screen and comes back before the next image
        self.dashboard.save(NEWS)
        self.parts()
        self.see("À jour", self.card("Actu"))


class Display(BrowserTest):
    """The choices of the screen « Affichage »."""

    def setUp(self) -> None:
        super().setUp()
        self.install()

    def test_a_part_of_the_home_page_is_hidden_then_shown(self) -> None:
        tasks = self.page.get_by_placeholder("Nouvelle tâche")
        expect(tasks).to_be_visible()
        self.screen("affichage")
        self.page.get_by_role("switch", name="Tâches").click()
        self.screen("accueil")
        expect(tasks).to_have_count(0)
        self.screen("affichage")
        self.page.get_by_role("switch", name="Tâches").click()
        self.screen("accueil")
        expect(tasks).to_be_visible()

    def test_the_first_name_is_that_of_the_page(self) -> None:
        self.screen("affichage")
        self.field("Prénom").fill("Bob")
        self.field("Prénom").blur()
        self.see("de Bob")
        self.page.reload()
        self.see("de Bob")

    def test_the_password_changes_and_the_session_closes(self) -> None:
        self.screen("affichage")
        self.field("Mot de passe actuel").fill(SECRET)
        self.field("Nouveau mot de passe").fill("un autre mot de passe")
        self.press("Changer le mot de passe")
        self.see("Mot de passe changé.")
        self.press("Se déconnecter")
        expect(self.page.get_by_role("button", name="Ouvrir")).to_be_visible()
        self.page.get_by_label("Mot de passe").fill("un autre mot de passe")
        self.page.keyboard.press("Enter")
        expect(self.page.locator("html.rk-pret")).to_be_visible()

    def test_without_logos_nothing_is_asked_outside(self) -> None:
        self.screen("affichage")
        self.page.get_by_role("switch", name="Logos des marques").click()
        self.page.get_by_role("switch", name="Logos des marques", checked=False).wait_for()
        outside: list[str] = []
        self.page.on("request", lambda request: "localhost" in request.url or outside.append(request.url))
        self.home()
        self.parts()
        self.see("Hacker News")
        self.assertEqual(outside, [])

    def test_a_message_can_be_read_in_both_looks(self) -> None:
        """Its text once took the colour of the glass, which can be seen through: grey on black, then white on white."""
        drawn = "it => { const style = getComputedStyle(it); return [style.color, style.backgroundColor] }"
        light, dark = ["rgb(255, 255, 255)", "rgb(23, 23, 23)"], ["rgb(10, 10, 10)", "rgb(250, 250, 250)"]
        for look, colours in (("light", light), ("dark", dark)):
            with self.subTest(look=look):
                self.page.emulate_media(color_scheme=look)
                self.home()
                self.assertEqual(self.page.locator("#notice").evaluate(drawn), colours)


class Tasks(BrowserTest):
    """The only part of the page that needs no service."""

    def test_a_task_is_written_ticked_and_kept(self) -> None:
        self.install()
        self.page.get_by_placeholder("Nouvelle tâche").fill("Acheter du pain")
        self.page.keyboard.press("Enter")
        self.see("Acheter du pain")
        self.page.reload()
        self.see("Acheter du pain")


class Routines(BrowserTest):
    """What the AI writes, from its first trial to the home page."""

    def setUp(self) -> None:
        super().setUp()
        self.install()

    def test_a_routine_is_tried_saved_run_and_deleted(self) -> None:
        install_program(self.programs, "claude")
        self.dashboard.save(Draft("ai-command"))
        self.dashboard.save(CALENDAR)
        self.home()
        self.screen("routines")
        card, sheet = self.card("Tes routines"), self.page.locator(".rk-fiche")
        self.open_line("Une routine à toi", self.card("À installer"))
        self.field("Nom", sheet).fill("Ma journée")
        self.field("Consigne", sheet).fill("Dis-moi ce qui compte aujourd'hui.")
        sheet.get_by_role("switch", name="Agenda").click()
        self.press("Essayer")
        expect(sheet.get_by_role("status").get_by_text(SUMMARY)).to_be_visible()
        self.press("Enregistrer")
        self.see("Ma journée", card)
        card.locator("li").filter(has_text="Ma journée").get_by_role("button", name="Lancer").click()
        expect(card.locator("li").filter(has_text="Ma journée").get_by_text("Dernier")).to_be_visible()
        self.page.wait_for_timeout(REDRAWN_MS)
        self.screen("accueil")  # drawn again while another screen was open
        expect(self.card("Ma journée").get_by_text(SUMMARY)).to_be_visible()
        self.screen("routines")
        self.open_line("Ma journée", card)
        self.press("Supprimer")
        expect(card.get_by_text("Ma journée")).to_have_count(0)

    def test_only_the_ai_that_is_chosen_reads_the_day_by_itself(self) -> None:
        """The choice only shows with the program that writes the page, and nobody is chosen for the person."""
        ident = self.dashboard.save(Draft("ai-command", name="Mon IA"))
        self.screen("routines")
        self.see("Résumé du jour")
        expect(self.page.get_by_label("IA qui trie les mails")).to_have_count(0)
        self.dashboard.has_program = True
        self.parts()
        self.page.wait_for_timeout(LATE_MS)
        self.screen("routines")
        chosen = self.page.get_by_label("IA qui trie les mails et résume la journée")
        expect(chosen).to_have_value("")
        with self.page.expect_response("**/api/preferences"):
            chosen.select_option(label="Mon IA")
        self.assertEqual(self.dashboard.connections.config()["writer"], ident)

    def test_without_an_ai_it_waits_for_one(self) -> None:
        self.screen("routines")
        card = self.card("Tes routines")
        self.see("Attend une IA.", card)
        expect(card.get_by_role("button", name="Lancer")).to_have_count(0)


class Medicines(BrowserTest):
    """The list written in the page: its service puts the screen in the menu, then each gesture is drawn at once."""

    def sheet(self) -> Locator:
        """The sheet on screen."""
        return self.page.locator(".rk-fiche")

    def fill(self, **values: str) -> None:
        """Write in the form, by the names of its fields."""
        for key, value in values.items():
            self.page.locator(f"#medicine-{key}").fill(value)

    def save(self) -> None:
        self.sheet().get_by_role("button", name="Enregistrer").click()
        expect(self.sheet()).to_have_count(0)

    def test_a_medicine_from_its_box_to_its_end(self) -> None:
        self.expected = [400]  # the form without a name
        self.install()
        self.screen("services")
        self.press("Remplir Traitement")
        self.press("Ajouter un médicament")
        self.press("Enregistrer")
        self.see("Écris d'abord le nom du médicament.", self.sheet().last)
        self.fill(name="Vitamine C", amount="0,5", left="2", box="20")
        self.save()
        self.press("Ouvrir Traitement")
        self.field("Ta pharmacie", self.sheet()).fill("Pharmacie du Marché")
        self.field("Son téléphone", self.sheet()).fill("02 00 00 00 00")
        self.press("Enregistrer")
        self.see("Enregistré.", self.sheet())
        self.page.keyboard.press("Escape")

        self.page.get_by_role("tab", name="Traitement").first.click()  # new in the menu
        self.page.get_by_role("button", name="Options de Pharmacie").click()
        card = self.card("Pharmacie")
        self.see("Choisir les sources", card)
        expect(card.get_by_text("Régler la fréquence")).to_have_count(0)  # nothing is read
        self.page.keyboard.press("Escape")
        self.see("4 jours", card)
        self.see("Avant le", card)
        stock = card.locator(".tr-stock")
        self.assertEqual(card.get_by_role("link", name="Appeler").get_attribute("href"), "tel:0200000000")

        self.open_line("Vitamine C", stock)
        self.see("0,5 comprimé par jour", self.sheet())
        self.press("Ajouter une boîte (20)")
        self.see("44 jours", card)
        self.open_line("Vitamine C", stock)
        self.fill(left="10")
        self.save()
        self.see("20 jours", card)

        self.open_line("Vitamine C", stock)
        self.press("Modifier")
        self.page.get_by_label("Rythme").select_option(label="au besoin")
        expect(self.page.locator("#medicine-amount")).to_be_hidden()
        self.save()
        self.see("10 comprimés", card)
        self.open_line("Vitamine C", stock)
        self.press("Modifier")
        self.press("Supprimer")
        self.see("Aucun traitement")


class Files(BrowserTest):
    """iCloud Drive on a Mac: found by itself, plugged in at one touch, and its files opened from the page."""

    def write(self, path: str, content: bytes) -> None:
        """A file of the person."""
        file = self.home_folder / "Library/Mobile Documents/com~apple~CloudDocs" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)

    def test_from_the_folder_of_the_mac_to_a_file_on_screen(self) -> None:
        self.write("Papiers/Été/Mot du voisin.txt", "Merci pour les clés".encode())
        self.write("Photos/Jardin.jpg", b"jpg")
        self.install()
        self.parts()
        card = self.card("Fichiers")
        self.see("Dossier de cette machine", card)
        card.get_by_role("button", name="Brancher").first.click()
        self.see("iCloud Drive est branché.")

        self.screen("fichiers")
        area = self.page.locator(".scene .diapo.active").first
        search = area.get_by_role("searchbox")
        self.assertEqual(typeset("Chercher parmi 2 fichiers"), search.get_attribute("placeholder"))
        search.fill("ete")
        self.see("1 résultat", area)
        search.fill("")
        expect(area.get_by_role("button", name="Options de Tes dossiers")).to_have_count(1)
        area.get_by_role("button", name=re.compile("^Papiers")).click()
        sheet = self.page.locator(".rk-fiche")
        with self.page.context.expect_page() as opened:
            sheet.get_by_text("Mot du voisin.txt").click()
        expect(opened.value.get_by_text("Merci pour les clés")).to_be_visible()


class Notes(BrowserTest):
    """The notes written in the page: a list to tick, and a code that waits for a touch."""

    def write(self, title: str, text: str) -> None:
        """Add a note from the bar of the screen."""
        self.press("Nouvelle note")
        self.field("Titre").fill(title)
        self.field("Texte").fill(text)
        self.press("Enregistrer")
        self.see("Note ajoutée.")
        expect(self.page.locator(".rk-fiche")).to_have_count(0)

    def boxes(self) -> list[bool]:
        """What is kept of the boxes of the list."""
        notes = self.dashboard.collector.data()["notes"]["notes"]
        return [item["done"] for note in notes if note["title"] == "Courses" for item in note["items"]]

    def test_a_list_and_a_code(self) -> None:
        self.install()
        self.parts()
        card = self.card("Notes")
        self.open_line("Notes écrites ici", card)
        card.get_by_role("button", name="Enregistrer").click()
        self.see("Écrit dans l’écran", card)
        self.screen("notes")
        self.see("Tu n’as pas encore de note.")
        wall, sheet = self.page.locator("#scene .diapo.active").first, self.page.locator(".rk-fiche")

        self.write("Courses", "- Pain\n- Lait")
        self.see("Lait", wall)
        wall.get_by_text("Courses").click()
        sheet.get_by_role("checkbox", name="Lait").click()
        expect(sheet.get_by_role("checkbox", name="Lait")).to_be_checked()
        sheet.get_by_role("button", name="Épingler").click()
        self.see("Épinglées", wall)
        self.see("1 élément terminé", wall)
        self.assertEqual(self.boxes(), [False, True])

        self.write("Portail", "digicode 4821")
        expect(wall.get_by_text("Portail")).to_have_count(0)
        wall.get_by_text(re.compile("Coffre-fort")).click()
        expect(wall.get_by_text("digicode 4821")).to_have_count(0)
        wall.get_by_role("button", name="Afficher", exact=True).click()
        self.see("digicode 4821", wall)
        wall.get_by_text("Portail").click()
        sheet.get_by_role("button", name="Modifier").click()
        self.press("Supprimer")
        self.see("Supprimée.")
        expect(wall.get_by_text("Portail")).to_have_count(0)


class EveryScreen(BrowserTest):
    """Every screen opens with its data, without an error, and never wider than the window."""

    def screens(self) -> list[str]:
        """The screens the page has at this moment."""
        (self.home_folder / "Une photo au nom vraiment très long, prise un matin.jpg").write_bytes(b"jpg")
        self.dashboard.save(CALENDAR)
        self.dashboard.save(NEWS)
        self.dashboard.save(BANK)
        self.dashboard.save(Draft("weather-open-meteo", settings={"city": "Lyon"}))
        self.dashboard.save(Draft("music-deezer", settings={"profile": "123"}))
        self.dashboard.save(Draft("health-intervals", settings={"key": PASSWORD}))
        self.dashboard.save(Draft("files-folder", settings={"service": "folder", "path": "~"}))
        self.dashboard.save(Draft("treatment-list"))
        self.dashboard.edit("treatment", {"action": "save", "medicine": {"name": "Vitamine D", "until": "2026-12-31"}})
        visit = {"who": "Dr Martin", "day": "2099-12-24", "time": "10:30", "ask": "Une question " + "très longue " * 9}
        self.dashboard.parts.accept({"capability": "medical", "records": [{"kind": "visit", "values": visit}]})
        self.dashboard.save(Draft("notes-page"))
        self.dashboard.edit("notes", {"action": "save", "note": {"title": "Courses", "text": "- Pain\n" + "x" * 90}})
        self.home()
        fed = [
            "accueil",
            "a-traiter",
            "actu",
            "budget",
            "sante",
            "traitement",
            "dossier",
            "notes",
            "fichiers",
            "musique",
        ]
        return [*fed, "services", "routines", "affichage"]

    def check(self) -> None:
        self.install()
        width = self.size["width"]
        for name in self.screens():
            with self.subTest(screen=name):
                self.screen(name)
                expect(self.page.locator(".scene .diapo.active > :visible").first).to_be_visible()
                self.assertLessEqual(self.page.evaluate("() => document.documentElement.scrollWidth"), width)
                expect(self.page.get_by_text(re.compile("Bloc illisible"))).to_have_count(0)


class Wide(EveryScreen):
    """On a computer."""

    def test_every_screen(self) -> None:
        self.check()


class Small(EveryScreen):
    """On a phone."""

    size = PHONE

    def test_every_screen(self) -> None:
        self.check()


class Beside(BrowserTest):
    """The settings alone, when a whole program shows the day."""

    engine = mock.Mock(spec=Engine, has_page=True)

    @property
    def address(self) -> str:
        """The screens of the kit, beside the page of the program."""
        return f"{super().address}{SETTINGS.strip('/')}/"

    def check(self, way_back: str) -> None:
        self.install()
        self.page.wait_for_load_state("networkidle")  # the services of this machine were looked for
        self.assertEqual(self.page.evaluate("() => window.scrollY"), 0)
        ways = self.page.get_by_role("button", name=re.compile("^(Retour|Revenir au Dashboard)$"))
        expect(ways.filter(visible=True)).to_have_text([way_back])
        expect(self.page.get_by_text("Lecture", exact=True).filter(visible=True)).to_have_count(0)


class BesideOnAComputer(Beside):
    """The menu is there."""

    def test_they_open_at_their_top_with_one_way_back(self) -> None:
        self.check("Revenir au Dashboard")


class BesideOnAPhone(Beside):
    """The menu is folded: the header has the way back."""

    size = PHONE

    def test_they_open_at_their_top_with_one_way_back(self) -> None:
        self.check("Retour")


if __name__ == "__main__":
    unittest.main()
