"""The treatment screen: when to go to the pharmacy, which prescription ends, and what the home page reminds of."""

import unittest
from datetime import timedelta
from typing import Any

from kit.page.french import SPACE
from kit.page.treatment import treatment_blocks, treatment_tiles
from kit.shapes import Medicine, TreatmentData, to_wire
from tests.support import NOW

TODAY = NOW.date()


def day(offset: int) -> str:
    """A day from today."""
    return f"{TODAY + timedelta(offset)}"


def medicine(name: str = "A", left: float | None = 40, **facts: Any) -> Medicine:
    """One a day, counted today."""
    known: dict[str, Any] = {"amount": 1, "left": left, "left_day": "" if left is None else day(0)}
    return Medicine(id=name.lower(), name=name, **{**known, **facts})


def data(*medicines: Medicine, **settings: Any) -> dict[str, Any]:
    """What the collection leaves."""
    found: dict[str, Any] = to_wire(TreatmentData(medicines=list(medicines), **settings))
    return found


def card(*medicines: Medicine, **settings: Any) -> dict[str, Any]:
    """The card of the screen: the last one holds the prescriptions."""
    return treatment_blocks(data(*medicines, **settings), NOW)[-2]


def titles(*medicines: Medicine) -> list[str]:
    """The reminders of the home page."""
    return [tile.title for tile in treatment_tiles(data(*medicines), NOW)]


class Stocks(unittest.TestCase):
    """One line for each medicine, and the day to go to the pharmacy."""

    def test_each_state(self) -> None:
        for found, state, value in (
            (medicine(), "ok", "40 jours"),
            (medicine(left=9), "pharmacie", "9 jours"),
            (medicine(left=2), "urgent", "2 jours"),
            (medicine(left=1), "urgent", "1 jour"),
            (medicine(left=0), "epuise", "Plus rien"),
            (medicine(left=1, left_day=day(-4)), "epuise", "Plus rien"),
            (medicine(left=None), "inconnu", "À compter"),
            (medicine(left=None, amount=None), "inconnu", "Au besoin"),
            (medicine(left=13, amount=None), "inconnu", "13 comprimés"),
            (medicine(left=3, stops=day(3)), "ok", "3 jours"),
            (medicine(left=3, stops=day(8)), "pharmacie", "3 jours"),
            (medicine(left=0, stops=day(-1)), "ok", "Terminé"),
        ):
            with self.subTest(state=state, value=value):
                (line,) = card(found)["meds"]
                self.assertEqual((line["etat"], line["valeur"].replace(SPACE, " ")), (state, value))

    def test_the_first_day_without_a_dose_is_the_deadline(self) -> None:
        found = card(medicine("A", 8), medicine("B", 9), medicine("C"))["tete"]
        self.assertEqual((found["titre"], found["ids"]), ("Avant le 2 janv.", ["a", "b"]))
        self.assertEqual(found["texte"][0], "A : dernière prise le vendredi 1er janvier.")
        self.assertEqual(card(medicine("A", 2), medicine("B", 9))["tete"]["titre"], "Au plus vite")
        self.assertIsNone(card(medicine())["tete"])

    def test_the_day_of_a_weekly_dose_is_not_invented(self) -> None:
        for period, said in ((1, "dernière prise le"), (7, "de quoi tenir jusqu’au")):
            with self.subTest(period=period):
                found = card(medicine(left=1, period=period))
                self.assertIn(said, found["meds"][0]["lignes"][1]["value"])
                self.assertIn(said, found["tete"]["texte"][0])

    def test_the_warning_is_the_one_chosen(self) -> None:
        self.assertIsNotNone(card(medicine(), refill_days=60)["tete"])

    def test_the_sheet_says_only_what_is_known(self) -> None:
        full = medicine("A", 9, usage="Le soir", prescriber="Dr Martin", until=day(400), box=30)
        lines = {line["label"]: line["value"] for line in card(full)["meds"][0]["lignes"]}
        self.assertEqual(lines["Rythme"], "1\u00a0comprimé par jour")
        self.assertEqual(lines["Racheter"], "avant le dimanche 3 janvier")
        self.assertEqual(lines["Ordonnance"], "Dr Martin, valable jusqu'au vendredi 28 janvier 2028")
        bare = card(medicine(left=None, amount=None))["meds"][0]["lignes"]
        self.assertEqual(bare, [{"label": "Rythme", "value": "au besoin"}])

    def test_the_form_starts_from_what_is_left_today(self) -> None:
        (line,) = card(medicine(left=9, left_day=day(-2)))["meds"]
        self.assertEqual((line["saisie"]["left"], line["saisie"]["name"]), (7, "A"))

    def test_a_relative_is_named(self) -> None:
        self.assertEqual(card(medicine(who="Louise"))["meds"][0]["nom"], "A (Louise)")

    def test_a_pharmacy_without_a_number_cannot_be_called(self) -> None:
        self.assertIsNone(card(medicine(), pharmacy="Du Marché")["pharmacie"])
        self.assertEqual(card(medicine(), phone="02")["pharmacie"], {"nom": "la pharmacie", "tel": "02"})


class Prescriptions(unittest.TestCase):
    """The medicines of one prescription end together."""

    def test_they_are_grouped_by_doctor_and_day(self) -> None:
        one, other = {"prescriber": "Dr Martin", "until": day(12)}, {"prescriber": "Dr Petit", "until": day(90)}
        found = card(medicine("A", **one), medicine("B", **one), medicine("C", **other), medicine("D"))
        told = [(item["prescripteur"], item["traitements"], item["a_renouveler"]) for item in found["ordonnances"]]
        self.assertEqual(told, [("Dr Martin", ["A", "B"], True), ("Dr Petit", ["C"], False)])
        self.assertEqual([alert["sous"] for alert in found["alertes"]], ["Dr Martin · fin le 5 janv."])

    def test_one_that_is_over_says_so(self) -> None:
        found = card(medicine(until=day(-1)))
        self.assertTrue(found["ordonnances"][0]["expiree"])
        self.assertEqual((found["alertes"][0]["ton"], found["alertes"][0]["sous"]), ("urgent", "finie le 23 déc."))

    def test_a_finished_treatment_has_no_prescription_to_renew(self) -> None:
        self.assertEqual(card(medicine(until=day(-1), stops=day(-1)))["alertes"], [])


class HomePage(unittest.TestCase):
    """What the home page reminds of, and its summary of the screen."""

    def test_the_reminders(self) -> None:
        self.assertEqual(titles(medicine()), [])
        self.assertEqual(titles(medicine(left=9)), ["Pharmacie avant le 3 janv."])
        self.assertEqual(titles(medicine(left=2, until=day(3))), ["Pharmacie au plus vite", "Ordonnance à renouveler"])
        self.assertEqual(treatment_tiles(None, NOW), [])

    def test_five_boxes_make_one_reminder(self) -> None:
        (tile,) = treatment_tiles(data(*(medicine(name, 9) for name in "ABCDE")), NOW)
        self.assertEqual(tile.reason, f"A · B · C · 2{SPACE}autres")

    def test_the_summary(self) -> None:
        def said(*medicines: Medicine) -> str:
            return str(treatment_blocks(data(*medicines), NOW)[0]["titre"])

        self.assertEqual(said(medicine()), "Rien à racheter avant le 3 févr.")
        self.assertEqual(said(medicine(left=3, stops=day(3))), "Rien à racheter")
        self.assertEqual(said(medicine(left=9)), "Pharmacie avant le 3 janv.")

    def test_an_empty_list_has_its_card_only(self) -> None:
        found, _ = treatment_blocks(data(), NOW)
        self.assertEqual((found["type"], found["meds"], found["tete"]), ("pacing_traitements", [], None))


if __name__ == "__main__":
    unittest.main()
