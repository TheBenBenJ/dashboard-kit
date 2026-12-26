"""The parts a person fills with their documents: imported, corrected, written by hand, then erased."""

import base64
import json
import unittest
from typing import Any
from unittest import mock

from e2e.stand_ins import PASSWORD
from e2e.support import PHONE, BrowserTest, expect
from kit.connections import Draft
from kit.shapes import Question

STATEMENT = "Livret A : 11 240,00 €. Prêt immobilier : 172 000 €."
BIG_PICTURE = """() => {
    const canvas = document.createElement('canvas');
    [canvas.width, canvas.height] = [3000, 1500];
    return canvas.toDataURL('image/png').split(',')[1];
}"""
READ = {
    "fiches": [
        {
            "type": "account",
            "champs": [{"nom": "name", "valeur": "Livret A"}, {"nom": "value", "valeur": "11240"}],
            "extrait": "Livret A : 11 240,00 €",
        },
        {"type": "account", "champs": [{"nom": "name", "valeur": "Compte joint"}], "extrait": ""},
        {
            "type": "loan",
            "champs": [
                {"nom": "name", "valeur": "Prêt immobilier"},
                {"nom": "amount", "valeur": "172000"},
                {"nom": "rate", "valeur": "2.35"},
                {"nom": "months", "valeur": "240"},
                {"nom": "start", "valeur": "2022-03-05"},
            ],
            "extrait": "",
        },
    ]
}


class Import(BrowserTest):
    """A new dashboard, whose AI answers what the test says."""

    part = "Patrimoine"
    verb = "Importer un document"

    def setUp(self) -> None:
        super().setUp()
        self.install()

    def fill_with(self, answer: Any) -> None:
        """An AI that reads, and the sheet where a document is given to it."""
        self.asked: list[Question] = []
        self.dashboard.save(Draft("ai-anthropic", settings={"key": PASSWORD, "model": "claude-opus-5-6"}))
        module = self.dashboard.connections.providers["ai-anthropic"].module

        def ask(_context: object, question: Question) -> str:
            self.asked.append(question)
            return json.dumps(answer)

        patch = mock.patch.object(module, "ask", ask)
        patch.start()
        self.addCleanup(patch.stop)
        self.screen("services")
        self.press(f"Remplir {self.part}")
        self.see("Il te faut")
        self.press(self.verb)

    def give(self, name: str, content: bytes) -> None:
        """Choose a file of the machine, and have it read."""
        self.field("Documents").set_input_files({"name": name, "mimeType": "", "buffer": content})
        self.field("Ce qu'il faut savoir").fill("Mes comptes")
        self.press("Lire")


class Filling(Import):
    """« Patrimoine », from nothing to its screen."""

    def test_a_document_is_read_checked_then_shown(self) -> None:
        self.fill_with(READ)
        self.give("releve.txt", STATEMENT.encode())
        self.see("3 fiches trouvées, à vérifier")
        self.see("Il manque : solde")
        self.assertIn(STATEMENT, self.asked[0].data)
        self.assertEqual(self.dashboard.parts.lists("wealth"), [], "nothing is written before the person agrees")
        lines = self.page.locator(".rk-fiche .rk-li")
        lines.filter(has_text="Compte joint").get_by_role("button", name="Corriger").click()
        self.field("Solde (€)").fill("1 200,50")
        self.press("Valider")
        lines.filter(has_text="Livret A").get_by_role("switch").click()
        self.press("Ajouter")
        self.see("2 fiches ajoutées.")
        self.page.get_by_role("tab", name="Patrimoine").first.click()  # new in the menu
        balance = self.card("Ton patrimoine")
        self.see("Compte joint", balance)
        expect(balance.get_by_text("Livret A", exact=True)).to_have_count(0)
        self.see("releve.txt", self.card("Tes documents"))
        self.press("Crédits")
        self.see("à rembourser, sur", self.card("Prêt immobilier"))

    def test_a_photo_is_made_smaller_before_it_is_sent(self) -> None:
        self.fill_with({"fiches": []})
        self.give("ticket.png", base64.b64decode(self.page.evaluate(BIG_PICTURE)))
        self.see("Rien trouvé pour cette rubrique.")
        [paper] = self.asked[0].papers
        self.assertEqual((paper.name, paper.kind), ("ticket.jpg", "image/jpeg"))
        self.assertTrue(paper.content.startswith(b"\xff\xd8"))

    def test_without_an_ai_everything_is_written_by_hand(self) -> None:
        self.screen("services")
        self.press("Remplir Patrimoine")
        self.press("Importer un document")
        self.see("Branche une IA dans Services")
        self.press("Écrire une fiche")
        self.open_line("Bien immobilier", self.page.locator(".rk-fiche"))
        self.field("Nom").fill("Appartement")
        self.expected.append(400)
        self.press("Enregistrer")
        self.see("Il manque : valeur estimée")
        self.field("Valeur estimée (€)").fill("214 000 €")
        self.press("Enregistrer")
        self.see("Fiche ajoutée.")
        self.press("Ouvrir Patrimoine")
        self.see("1 fiche")
        self.open_line("Appartement", self.page.locator(".rk-fiche"))
        self.press("Modifier")
        self.field("Ta part (%)").fill("50")
        self.press("Enregistrer")
        self.see("Enregistré.")
        [record] = self.dashboard.collector.data()["wealth"]["records"]
        self.assertEqual(record["values"], {"name": "Appartement", "value": 214_000, "share": 50})
        self.press("Ouvrir Patrimoine")
        self.press("Tout effacer")
        self.see("À remplir")
        self.assertIn("ses fiches et ses documents", self.questions[-1])


def read(kind: str, **values: str) -> dict[str, Any]:
    """One record, as an AI writes it."""
    return {
        "type": kind,
        "champs": [{"nom": key, "valeur": value} for key, value in values.items()],
        "extrait": "",
    }


class Prescription(Import):
    """« Traitement »: the medicines of a prescription, then the document kept with each of them."""

    part = "Traitement"
    verb = "Importer une ordonnance"

    def test_the_medicines_of_a_prescription(self) -> None:
        said = read("medicine", name="Vitamine D", amount="4", period="1", unit="goutte", written="2099-01-31")
        said["champs"] += [{"nom": "lasts", "valeur": "3 mois"}, {"nom": "renewals", "valeur": "1"}]
        self.fill_with({"fiches": [said]})
        self.give("ordonnance.txt", b"Vitamine D, 4 gouttes par jour, 3 mois, a renouveler une fois")
        self.press("Corriger")
        expect(self.field("Ordonnance valable jusqu'au")).to_have_value("2099-07-31")
        expect(self.field("Durée prescrite")).to_have_count(0)  # asked of the AI only
        self.press("Valider")
        self.press("Ajouter")
        self.see("1 fiche ajoutée.")
        self.page.get_by_role("tab", name="Traitement").first.click()
        self.see("ordonnance.txt", self.card("Tes ordonnances"))
        self.open_line("Vitamine D", self.card("Pharmacie"))
        sheet = self.page.locator(".rk-fiche")
        self.see("4 gouttes par jour", sheet)
        self.see("ordonnance.txt", sheet)

    def test_a_second_person_has_a_list_of_their_own(self) -> None:
        self.fill_with({"fiches": [read("medicine", name="Fluor")]})
        self.give("premiere.txt", b"Fluor")
        self.press("Ajouter")
        self.see("1 fiche ajoutée.")
        self.press("Ouvrir Traitement")
        self.open_line("Suivre une autre personne")
        self.field("Son prénom").fill("Louise")
        self.press("Ajouter")
        self.see("Ajouté. Choisis sa liste")
        self.press("Importer une ordonnance")
        self.field("Dans la liste").select_option(label="Louise")
        self.give("seconde.txt", b"Fluor")
        with self.page.expect_response("**/api/records/accept"):  # the page may still say what the first one added
            self.press("Ajouter")
        medicines = self.dashboard.collector.data()["treatment"]["medicines"]
        self.assertEqual([(item["name"], item["who"]) for item in medicines], [("Fluor", ""), ("Fluor", "Louise")])


class MedicalFile(Import):
    """« Dossier santé »: from a letter to what is shown to the doctor."""

    part = "Dossier santé"

    def test_what_is_shown_in_a_consultation(self) -> None:
        visit = read("visit", who="Dr Martin", day="2099-01-14", time="9h45", ask="Le bilan\nLe vaccin")
        allergy = read("condition", name="Pénicilline", type="allergy")
        self.fill_with({"fiches": [visit, allergy]})
        self.give("lettre.txt", b"Rendez-vous le 14 janvier 2099")
        self.press("Ajouter")
        self.see("2 fiches ajoutées.")
        self.page.get_by_role("tab", name="Dossier santé").first.click()
        card = self.card("À montrer en consultation")
        self.see("Dr Martin", card)
        self.press("Dossier complet")
        sheet = self.page.locator(".rk-fiche")
        for text in ("Le vaccin", "Pénicilline (Allergie)"):
            self.see(text, sheet)
        self.page.keyboard.press("Escape")
        self.open_line("Consultations", card)
        self.open_line("Dr Martin", sheet)
        self.press("Modifier")
        expect(self.field("Heure")).to_have_value("09:45")


class OnAPhone(Filling):
    """The same on a phone, held in one hand."""

    size = PHONE

    def test_a_document_is_read_checked_then_shown(self) -> None:
        """The menu is at the bottom there: the screen is reached from it."""
        self.skipTest("the menu of the wide screen")


if __name__ == "__main__":
    unittest.main()
