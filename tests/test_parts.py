"""The parts made of records: what an AI reads in a document, what is accepted, and what is kept of it."""

import base64
import json
import unittest
from typing import Any
from unittest import mock

from kit.connections import Draft
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.intake import Import, Reader, propose
from kit.registry import discover
from kit.shapes import CarData, Paper, Question
from tests.support import KitTest

STATEMENT = "Livret A : 11 240,00 €. Compte courant : 1 862,40 €"
KINDS = discover()["wealth-papers"].manifest.records


def line(kind: str, quote: str = "", **values: str) -> dict[str, Any]:
    """A record as an AI writes it."""
    return {
        "type": kind,
        "champs": [{"nom": key.rstrip("_"), "valeur": value} for key, value in values.items()],
        "extrait": quote,
    }


def answered(*lines: dict[str, Any]) -> str:
    """The whole answer of an AI."""
    return json.dumps({"fiches": list(lines)})


def brought(*papers: Paper, about: str = "") -> Import:
    """What a person imports in « Patrimoine »."""
    return Import("Patrimoine", KINDS, papers, about)


class Reading(unittest.TestCase):
    """What is asked of the AI, and what is made of its answer."""

    asked: Question

    def reader(self, answer: str, *sees: str) -> Reader:
        def ask(question: Question) -> str:
            self.asked = question
            return answer

        return Reader(ask, frozenset(sees))

    def test_the_records_of_a_document(self) -> None:
        answer = answered(line("account", "Livret  A : 11 240,00 €", name="Livret A", value="11240.00"))
        known = [{"id": "x", "kind": "account", "values": {"name": "livret a"}}]
        paper = Paper("releve.txt", "", STATEMENT.encode())
        [found] = propose(brought(paper, about="Mes comptes"), self.reader(answer), known)
        self.assertEqual((found.values, found.same), ({"name": "Livret A", "value": 11240}, "x"))
        self.assertEqual(found.says, "Livret A : 11 240,00 €")
        self.assertIn("rubrique « Patrimoine »", self.asked.instruction)
        self.assertIn("- loan : Crédit.", self.asked.instruction)
        self.assertTrue(self.asked.data.startswith("--- Ce que la personne en dit ---\nMes comptes"))
        self.assertIn(STATEMENT, self.asked.data)
        self.assertNotIn(STATEMENT, self.asked.instruction)

    def test_a_value_that_cannot_be_read_is_left_out_and_said(self) -> None:
        answer = answered(line("loan", name="Prêt", amount="172000", start="bientôt", unknown="x"), line("account"))
        [found] = propose(brought(about="Un prêt"), self.reader(answer), [])
        self.assertEqual((found.values, found.lost), ({"name": "Prêt", "amount": 172000}, ["Première échéance"]))

    def test_a_photo_goes_to_an_ai_that_can_see_only(self) -> None:
        photo = Paper("ticket.jpg", "image/jpeg", b"\xff\xd8\xff")
        self.assertEqual(propose(brought(photo), self.reader(answered(), "image/jpeg"), []), [])
        self.assertEqual(self.asked.papers, (photo,))
        with self.assertRaisesRegex(ProviderError, "cette IA ne lit que du texte"):
            propose(brought(photo), self.reader(answered()), [])

    def test_an_answer_out_of_form_is_said(self) -> None:
        for answer in ("Voici vos comptes.", "{}", '{"fiches": [3]}', answered(line("boat", name="x"))):
            with self.subTest(answer=answer), self.assertRaises(ProviderError):
                propose(brought(about="x"), self.reader(answer), [])


class Kept(KitTest):
    """From the import to the screen."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        self.parts = self.dashboard.parts

    def accept(self, *records: dict[str, Any], paper: str = "", **facts: Any) -> str:
        given = {"name": "C:\\papiers\\relevé.txt", "content": base64.b64encode(paper.encode()).decode()}
        body = {"capability": "wealth", "records": list(records), "paper": given if paper else None, **facts}
        return self.parts.accept(body)

    def shown(self) -> dict[str, Any]:
        """The list, as the page receives it."""
        [found] = [item for item in self.dashboard.state()["connections"] if item["capability"] == "wealth"]
        return dict(found)

    def test_the_first_record_brings_the_part_in_the_menu(self) -> None:
        self.assertNotIn("wealth", self.dashboard.state()["preferences"]["tabs"])
        ident = self.accept({"kind": "account", "values": {"name": "Livret A", "value": "11 240,00"}}, paper=STATEMENT)
        state = self.dashboard.state()
        self.assertIn("wealth", state["preferences"]["tabs"])
        self.assertEqual(state["data"]["wealth"]["records"][0]["said"]["Solde"], "11240 €")
        [record], [paper] = self.shown()["records"], self.shown()["papers"]
        self.assertEqual((paper["name"], record["paper"]), ("relevé.txt", paper["id"]))
        name, download = self.parts.open(ident, paper["id"])
        with download.content as content:
            self.assertEqual((name, content.read().decode()), ("relevé.txt", STATEMENT))
        kept = self.folder / "papers" / ident / paper["id"]
        self.assertEqual(kept.stat().st_mode & 0o777, 0o600)

    def test_nothing_is_kept_when_a_record_is_refused(self) -> None:
        good = {"kind": "account", "values": {"name": "Livret A", "value": "5"}}
        with self.assertRaisesRegex(ProviderError, "il manque : solde"):
            self.accept(good, {"kind": "account", "values": {"name": "Autre"}}, paper=STATEMENT)
        self.assertFalse([item for item in self.dashboard.state()["connections"] if item["capability"] == "wealth"])
        self.assertFalse((self.folder / "papers").exists())

    def test_a_document_goes_and_its_records_stay_until_the_part_is_erased(self) -> None:
        ident = self.accept({"kind": "account", "values": {"name": "A", "value": 5}}, paper=STATEMENT)
        [paper] = self.shown()["papers"]
        self.parts.change({"action": "forget", "capability": "wealth", "paper": paper["id"]})
        self.assertEqual((self.shown()["papers"], self.shown()["records"][0]["paper"]), ([], ""))
        with self.assertRaises(ProviderError):
            self.parts.open(ident, paper["id"])
        self.accept({"kind": "account", "values": {"name": "B", "value": 5}}, paper=STATEMENT)
        self.dashboard.connections.delete(ident)
        self.assertFalse((self.folder / "papers" / ident).exists())

    def test_a_record_written_by_hand_then_corrected_by_an_import(self) -> None:
        change = {"capability": "wealth", "action": "save", "kind": "account"}
        self.parts.change({**change, "values": {"name": "Livret A", "value": "5", "bank": "Banque"}})
        self.parts.change({"capability": "wealth", "action": "about", "about": " Deux comptes "})
        [record] = self.shown()["records"]
        self.accept({"kind": "account", "id": record["id"], "values": {"value": 9}}, paper=STATEMENT)
        found = self.shown()
        self.assertEqual(found["records"][0]["values"], {"name": "Livret A", "bank": "Banque", "value": 9})
        self.assertEqual(found["about"], "Deux comptes")
        self.parts.change({"capability": "wealth", "action": "remove", "id": record["id"]})
        self.assertEqual(self.shown()["records"], [])

    def test_only_the_ai_chosen_reads_the_document(self) -> None:
        body = {"capability": "wealth", "about": "Livret A : 5 €", "ai": "nobody"}
        with self.assertRaisesRegex(ProviderError, "choisis l'IA"):
            self.parts.read(body)
        with self.assertRaisesRegex(ProviderError, "choisis un document"):
            self.parts.read({**body, "about": " "})
        with self.assertRaisesRegex(ProviderError, "ne se remplit pas"):
            self.parts.read({**body, "capability": "weather"})
        answer = answered(line("account", name="Livret A", value="5"))
        reader = Reader(lambda _: answer)
        with mock.patch.object(self.parts, "_reader", return_value=reader):
            [found] = self.parts.read(body)
        self.assertEqual(found["values"], {"name": "Livret A", "value": 5})
        self.assertFalse(self.dashboard.state()["connections"], "a proposal is never written by itself")


class Prescription(KitTest):
    """The same for a list that has gestures of its own: the medicines (`treatment-list`)."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        self.parts = self.dashboard.parts

    def accept(self, *records: dict[str, Any], **facts: Any) -> str:
        given = {"name": "ordonnance.txt", "content": base64.b64encode(b"Dr Martin").decode()}
        wanted = [{"kind": "medicine", **record} for record in records]
        return self.parts.accept({"capability": "treatment", "records": wanted, "paper": given, **facts})

    def medicines(self) -> list[dict[str, Any]]:
        """The medicines, as the screen reads them."""
        return list(self.dashboard.state()["data"]["treatment"]["medicines"])

    def test_the_fields_asked_of_the_ai_only_make_those_of_the_form(self) -> None:
        provider = discover()["treatment-list"]
        said = line("medicine", name="Amoxicilline 1 g", written="2026-12-24", lasts="6 jours", amount="2", period="1")
        kinds, settle = provider.manifest.records, provider.module.settle
        reader = Reader(lambda _: answered(said))
        [found] = propose(Import("Traitement", kinds, (), "Mon ordonnance", settle), reader, [])
        self.assertEqual(found.values["until"], "2026-12-30")
        self.assertEqual(set(found.values), {"name", "amount", "period", "until", "stops"})

    def test_a_prescription_makes_the_list_then_updates_it(self) -> None:
        ident = self.accept({"values": {"name": "Vitamine D", "amount": 1, "period": "30"}})
        [medicine] = self.medicines()
        self.assertEqual((medicine["period"], medicine["amount"]), (30, 1))
        [shown] = [item for item in self.dashboard.state()["connections"] if item["id"] == ident]
        self.assertEqual(shown["records"][0]["paper"], shown["papers"][0]["id"])
        self.accept({"id": medicine["id"], "values": {"until": "2027-06-24"}})
        self.assertEqual([(item["name"], item["until"]) for item in self.medicines()], [("Vitamine D", "2027-06-24")])
        self.dashboard.edit("treatment", {"action": "count", "id": medicine["id"], "left": "3"})
        [shown] = [item for item in self.dashboard.state()["connections"] if item["id"] == ident]
        self.assertEqual(len(shown["papers"]), 2)  # a gesture of the list keeps its documents

    def test_a_record_of_another_list_is_a_new_one_here(self) -> None:
        self.accept({"values": {"name": "Vitamine D"}})
        [medicine] = self.medicines()
        other = self.dashboard.connections.save(Draft("treatment-list", name="Léa", settings={"who": "Léa"}))
        self.accept({"id": medicine["id"], "values": {"name": "Vitamine D"}}, list=other.id)
        self.assertEqual([item["who"] for item in self.medicines()], ["", "Léa"])


class Car(KitTest):
    """The same beside services that read something else: the papers of a car (`car-papers`)."""

    def test_the_papers_of_a_car_are_shown_with_what_a_service_reads(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        reading = CarData(name="Zoé", battery=64)
        module = dashboard.connections.provider("car-home-assistant").module
        with mock.patch.object(module, "collect", return_value=reading):
            dashboard.save(Draft("car-home-assistant", settings={"token": "t"}))
        dashboard.parts.accept({"capability": "car", "records": [{"kind": "car", "values": {"name": "Zoé"}}]})
        car = dashboard.state()["data"]["car"]
        self.assertEqual([item["battery"] for item in car["read"]], [64])
        self.assertEqual([item["values"] for item in car["records"]], [{"name": "Zoé"}])


if __name__ == "__main__":
    unittest.main()
