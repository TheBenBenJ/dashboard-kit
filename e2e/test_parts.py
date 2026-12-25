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


class Filling(BrowserTest):
    """« Patrimoine », from nothing to its screen."""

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
        self.press("Remplir Patrimoine")
        self.see("Il te faut")
        self.press("Importer un document")

    def give(self, name: str, content: bytes) -> None:
        """Choose a file of the machine, and have it read."""
        self.field("Documents").set_input_files({"name": name, "mimeType": "", "buffer": content})
        self.field("Ce qu'il faut savoir").fill("Mes comptes")
        self.press("Lire")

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


class OnAPhone(Filling):
    """The same on a phone, held in one hand."""

    size = PHONE

    def test_a_document_is_read_checked_then_shown(self) -> None:
        """The menu is at the bottom there: the screen is reached from it."""
        self.skipTest("the menu of the wide screen")


if __name__ == "__main__":
    unittest.main()
