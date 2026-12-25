"""« Dossier santé »: what is shown in a consultation, and what the home page reminds of."""

import unittest
from typing import Any

from kit.page.medical import medical_blocks, medical_tiles
from kit.records import same_as, value_of
from kit.registry import discover
from tests.support import NOW

KINDS = {kind.id: kind for kind in discover()["medical-papers"].manifest.records}


def record(kind: str, name: str, **values: Any) -> dict[str, Any]:
    """A record as the collection leaves it."""
    title = KINDS[kind].title
    return {"id": f"list.{name}{values.get('day', '')}", "kind": kind, "values": {title: name, **values}, "said": {}}


def data(*records: dict[str, Any]) -> dict[str, Any]:
    """What the collection leaves."""
    return {"records": list(records), "about": "", "settings": {}}


def medicine(name: str, **facts: Any) -> dict[str, Any]:
    """A medicine of the « Traitement » screen."""
    return {"id": name, "name": name, "amount": 1, "unit": "gélule", **facts}


VISIT = record("visit", "Dr Martin", day="2026-12-26", time="10:30", role="Généraliste", ask="- Le bilan\n\n- La suite")
OLD = record("visit", "Dr Leroy", day="2026-09-20", reason="Contrôle")


class File(unittest.TestCase):
    """The card."""

    def card(self, *records: dict[str, Any], treatment: dict[str, Any] | None = None) -> dict[str, Any]:
        return medical_blocks(data(*records), treatment, NOW)[1]

    def lines(self, title: str, *records: dict[str, Any], **facts: Any) -> list[str]:
        """What a section says, in words."""
        [found] = [item["points"] for item in self.card(*records, **facts)["sections"] if item["titre"] == title]
        return list(found)

    def test_nothing_is_shown_before_a_first_record(self) -> None:
        self.assertEqual(medical_blocks(data(), {"medicines": [medicine("A")]}, NOW), [])

    def test_the_next_consultation_and_what_to_raise(self) -> None:
        visit = self.card(OLD, record("visit", "Dr Loin", day="2027-03-01"), VISIT)["rdv"]
        self.assertEqual((visit["nom"], visit["heure"], visit["dans"]), ("Dr Martin", "2026-12-26T10:30", 2))
        self.assertEqual([point["texte"] for point in visit["points"]], ["Le bilan", "La suite"])
        self.assertIsNone(self.card(OLD)["rdv"])

    def test_a_long_question_is_cut_on_its_button_only(self) -> None:
        text = "Est-ce que je peux reprendre la piscine le mardi matin avec mon épaule"
        [point] = self.card(record("visit", "Dr A", day="2026-12-24", ask=text))["rdv"]["points"]
        self.assertEqual((point["court"], point["texte"]), ("Est-ce que je peux reprendre la piscine…", text))

    def test_the_last_value_of_a_measure_with_the_one_before(self) -> None:
        old = record("result", "ferritine", value="35 µg/L", day="2025-11-12")
        new = record("result", "Ferritine", value="48 µg/L", day="2026-11-21", range="30 à 300")
        self.assertEqual(
            self.lines("Résultats", old, new),
            ["Ferritine : 48 µg/L (21 nov. 2026, référence 30 à 300, avant 35 µg/L)"],
        )

    def test_allergies_come_first(self) -> None:
        found = self.lines(
            "Antécédents et allergies",
            record("condition", "Appendicite", type="surgery", since="2009"),
            record("condition", "Migraine"),
            record("condition", "Pénicilline", type="allergy"),
            record("condition", "Allergie au pollen", type="allergy"),
        )
        self.assertEqual(
            found, ["Pénicilline (Allergie)", "Allergie au pollen", "Appendicite (Opération, 2009)", "Migraine"]
        )

    def test_the_medicines_of_the_person_only(self) -> None:
        treatment = {
            "medicines": [
                medicine("Oméprazole", usage="Le matin"),
                medicine("Fini", stops="2026-12-01"),
                medicine("De Léa", who="Léa"),
            ]
        }
        self.assertEqual(
            self.lines("Traitement", OLD, treatment=treatment), ["Oméprazole (1\u00a0gélule par jour, Le matin)"]
        )


class Reminders(unittest.TestCase):
    """The home page."""

    def titles(self, *records: dict[str, Any]) -> list[tuple[str, str]]:
        return [(tile.title, tile.reason) for tile in medical_tiles(data(*records), NOW)]

    def test_a_consultation_in_a_few_days(self) -> None:
        self.assertEqual(self.titles(VISIT), [("Dr Martin, samedi 26 décembre", "2\u00a0points à aborder")])
        self.assertEqual(self.titles(record("visit", "Dr A", day="2026-12-30")), [])
        self.assertEqual(medical_tiles(None, NOW), [])

    def test_a_vaccine_that_is_due(self) -> None:
        late, soon = record("vaccine", "DTP", next="2026-10-01"), record("vaccine", "Grippe", next="2027-01-10")
        self.assertEqual(
            self.titles(late, soon, record("vaccine", "Tétanos", next="2036-05-05")),
            [("Rappel de vaccin", "DTP, 1er oct. 2026"), ("Rappel de vaccin", "Grippe, 10 janv. 2027")],
        )


class Kinds(unittest.TestCase):
    """What the records of this part need of `kit/records.py`."""

    def test_two_analyses_are_two_results(self) -> None:
        known = [record("result", "Ferritine", value="35", day="2025-11-12")]
        same = {"name": "FERRITINE", "value": "36", "day": "2025-11-12"}
        self.assertEqual(same_as(KINDS["result"], same, known), known[0]["id"])
        self.assertEqual(same_as(KINDS["result"], {**same, "day": "2026-11-21"}, known), "")

    def test_an_hour_as_it_is_written(self) -> None:
        [time] = [item for item in KINDS["visit"].fields if item.type == "time"]
        for written, kept in (("14h30", "14:30"), ("9 h", "09:00"), ("08:05", "08:05"), ("9", "09:00")):
            self.assertEqual(value_of(time, written), kept)
        for wrong in ("25:00", "9:70", "midi"):
            with self.assertRaisesRegex(Exception, "écris une heure"):
                value_of(time, wrong)


if __name__ == "__main__":
    unittest.main()
