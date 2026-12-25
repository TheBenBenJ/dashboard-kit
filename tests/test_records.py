"""The records of a part: what a form or an AI writes in each field, and what a gesture of the page changes."""

import unittest
from datetime import date
from typing import Any

from kit.contract import ManifestError, ProviderError, read_kind
from kit.loan import Loan
from kit.records import changed, cleaned, in_words, same_as, value_of

LOAN = read_kind(
    {
        "id": "loan",
        "name": "Crédit",
        "many": "Crédits",
        "figure": "amount",
        "fields": [
            {"key": "name", "label": "Nom"},
            {"key": "amount", "label": "Montant", "type": "money", "required": True},
            {"key": "rate", "label": "Taux", "type": "percent"},
            {"key": "months", "label": "Durée", "type": "number", "unit": "mois"},
            {"key": "start", "label": "Début", "type": "day"},
            {
                "key": "type",
                "label": "Type",
                "type": "select",
                "options": [{"value": "home", "label": "Immobilier"}, {"value": "car", "label": "Voiture"}],
            },
        ],
    }
)
FIELDS = {item.key: item for item in LOAN.fields}


class Values(unittest.TestCase):
    """What was typed or read, in the type of its field."""

    def test_a_number_is_read_as_the_french_write_it(self) -> None:
        for written, expected in (
            ("1\u202f234,56 €", 1234.56),
            ("1.234,50", 1234.5),
            ("172000", 172000),
            ("172000.40", 172000.4),
            ("\u221220 €", -20),
            (12.0, 12),
        ):
            with self.subTest(written=written):
                self.assertEqual(value_of(FIELDS["amount"], written), expected)

    def test_a_day_is_read_in_the_usual_writings(self) -> None:
        for written, expected in (
            ("2024-03-05", "2024-03-05"),
            ("05/03/2024", "2024-03-05"),
            ("5.3.2024", "2024-03-05"),
            ("2024-03", "2024-03-01"),
        ):
            with self.subTest(written=written):
                self.assertEqual(value_of(FIELDS["start"], written), expected)

    def test_a_choice_is_known_by_its_value_or_its_label(self) -> None:
        self.assertEqual([value_of(FIELDS["type"], text) for text in ("home", "voiture")], ["home", "car"])

    def test_what_cannot_be_read_names_its_field(self) -> None:
        for key, written, said in (
            ("amount", "beaucoup", "Montant : écris un nombre"),
            ("amount", "9" * 12, "Montant"),
            ("start", "31/02/2024", "Début : écris une date"),
            ("start", "12/05/1492", "Début"),
            ("type", "vélo", "Type : choisis"),
        ):
            with self.subTest(written=written), self.assertRaisesRegex(ProviderError, said):
                value_of(FIELDS[key], written)

    def test_an_empty_field_is_left_out_unless_it_is_needed(self) -> None:
        self.assertEqual(cleaned(LOAN, {"name": " Prêt ", "amount": "5", "rate": ""}), {"name": "Prêt", "amount": 5})
        with self.assertRaisesRegex(ProviderError, "il manque : montant"):
            cleaned(LOAN, {"name": "Prêt"})

    def test_a_record_is_said_under_the_names_of_the_form(self) -> None:
        said = in_words(LOAN, {"name": "Prêt", "amount": 5, "months": 12, "type": "car"})
        self.assertEqual(said, {"Nom": "Prêt", "Montant": "5 €", "Durée": "12 mois", "Type": "Voiture"})

    def test_a_kind_shows_only_its_own_fields(self) -> None:
        with self.assertRaises(ManifestError):
            read_kind({"id": "a", "name": "A", "many": "A", "figure": "b", "fields": [{"key": "a", "label": "A"}]})


class Changes(unittest.TestCase):
    """What is kept after each gesture."""

    def save(self, kept: dict[str, Any], **facts: Any) -> dict[str, Any]:
        found = changed((LOAN,), kept, {"action": "save", **facts})
        assert found is not None
        return found

    def test_a_record_is_added_corrected_then_removed(self) -> None:
        kept = self.save({}, kind="loan", values={"name": "Prêt", "amount": "100", "rate": "2"}, paper="a.pdf")
        [record] = kept["records"]
        kept = self.save(kept, id=record["id"], values={"amount": "90"})
        self.assertEqual(kept["records"][0]["values"], {"name": "Prêt", "amount": 90, "rate": 2})
        self.assertEqual(kept["records"][0]["paper"], "a.pdf")
        kept = self.save(kept, id=record["id"], values={"rate": ""})
        self.assertNotIn("rate", kept["records"][0]["values"])
        self.assertEqual(changed((LOAN,), kept, {"action": "remove", "id": record["id"]}), {"records": []})

    def test_a_record_of_another_list_is_not_touched(self) -> None:
        self.assertIsNone(changed((LOAN,), {"records": []}, {"action": "remove", "id": "gone"}))

    def test_an_unknown_kind_or_gesture_is_refused(self) -> None:
        for change in ({"action": "save", "kind": "boat", "values": {}}, {"action": "sell"}):
            with self.subTest(change=change), self.assertRaises(ProviderError):
                changed((LOAN,), {}, change)

    def test_a_new_paper_finds_the_record_of_the_same_name(self) -> None:
        records = [{"id": "x", "kind": "loan", "values": {"name": "Prêt Maison"}}]
        self.assertEqual(same_as(LOAN, {"name": "prêt maison"}, records), "x")
        self.assertEqual(same_as(LOAN, {"name": "Prêt auto"}, records), "")


class Loans(unittest.TestCase):
    """The schedule of a loan, checked against what a bank prints."""

    def test_a_constant_payment_repays_everything(self) -> None:
        loan = Loan(200_000, 3.6, 240, date(2024, 1, 5))
        self.assertEqual((loan.payments[0].paid, loan.payments[0].interest), (1170.22, 600.0))
        self.assertEqual(loan.payments[-1].left, 0)
        self.assertAlmostEqual(sum(item.principal for item in loan.payments), 200_000, places=2)

    def test_a_loan_without_interest_and_one_that_starts_later(self) -> None:
        self.assertEqual({item.paid for item in Loan(1200, 0, 12, date(2024, 1, 5)).payments}, {100})
        deferred = Loan(10_000, 6, 24, date(2024, 1, 5), deferred=12).payments
        self.assertEqual({item.paid for item in deferred[:12]}, {50})
        self.assertEqual((deferred[11].left, deferred[-1].left), (10_000, 0))

    def test_a_big_last_payment_is_due_with_the_last_month(self) -> None:
        loan = Loan(20_000, 5, 36, date(2024, 1, 5), last=8_000)
        self.assertAlmostEqual(loan.payments[-1].paid - loan.payments[0].paid, 8_000, delta=1)
        self.assertEqual(loan.payments[-1].left, 0)

    def test_what_is_left_on_a_day(self) -> None:
        loan = Loan(1200, 0, 12, date(2024, 1, 31))
        for day, paid, left in (
            (date(2023, 12, 31), 0, 1200),
            (date(2024, 1, 30), 0, 1200),
            (date(2024, 1, 31), 1, 1100),
            (date(2024, 2, 29), 2, 1000),
            (date(2030, 1, 1), 12, 0),
        ):
            with self.subTest(day=day):
                self.assertEqual((loan.paid_on(day), loan.left_on(day)), (paid, left))


if __name__ == "__main__":
    unittest.main()
