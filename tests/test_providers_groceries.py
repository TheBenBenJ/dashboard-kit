"""The orders of food, read in the mails of the shops."""

import json
import unittest
from datetime import datetime

from kit.contract import Context, ProviderError
from kit.merge import merge
from kit.question import Material
from kit.shapes import to_wire
from tests.support import NOW, ZONE, context, provider
from tests.test_providers_mail_bank import SETTINGS, MailboxTest, mail

UBER = "Uber Eats <noreply@uber.com>"
DRIVE = "Carrefour <no-reply@services.carrefour.fr>"
RECEIPT = ("23 d&eacute;c. 2026 20:05", "Total&nbsp;18,40&nbsp;&euro;")


class Groceries(MailboxTest):
    """`groceries-mail`."""

    module = provider("groceries-mail")

    def serve_orders(self) -> None:
        self.serve(
            {
                "uber.com": [
                    mail("Votre commande Uber Eats", UBER, "Wed, 23 Dec 2026 20:10:00 +0100", RECEIPT),
                    mail("Votre course de mardi", UBER, "Tue, 22 Dec 2026 20:10:00 +0100"),
                ],
                "carrefour": [mail("Confirmation de votre commande", DRIVE, "Sun, 20 Dec 2026 09:00:00 +0100")],
            }
        )

    def test_only_the_mails_that_speak_of_an_order_are_read_whole(self) -> None:
        self.serve_orders()
        found = self.module.collect(context(**SETTINGS)).mails
        subjects = [item.subject for item in found]
        self.assertEqual(subjects, ["Confirmation de votre commande", "Votre commande Uber Eats"])
        self.assertEqual((found[1].sender, found[1].text), (UBER, "23 déc. 2026 20:05 Total 18,40 €"))
        self.assertEqual(datetime.fromisoformat(found[1].received).hour, 20)
        self.assertEqual(self.log.count("BODY.PEEK[]"), 0, "a part is asked between brackets")
        self.assertEqual(sum("BODY.PEEK[])" in str(entry) for entry in self.log), 2)

    def test_the_mailbox_already_connected_is_enough_and_gmail_opens_the_mail(self) -> None:
        self.serve_orders()
        gmail = {**SETTINGS, "host": "imap.gmail.com"}
        found = self.module.collect(Context({"mailbox": "box"}, NOW, ZONE, linked={"box": gmail})).mails
        self.assertTrue(found[0].link.startswith("https://mail.google.com/mail/?authuser=alice%40example.org#search/"))

    def test_the_trial_counts_by_shop_and_says_when_there_is_none(self) -> None:
        self.serve_orders()
        self.assertEqual(self.module.test(context(**SETTINGS)), "2\u00a0mails de commande : Carrefour 1, Uber Eats 1.")
        self.serve({})
        with self.assertRaisesRegex(ProviderError, "aucune commande"):
            self.module.test(context(**SETTINGS))

    def test_two_mailboxes_tell_the_same_order_once_and_an_ai_never_reads_the_mail(self) -> None:
        self.serve_orders()
        data = to_wire(self.module.collect(context(**SETTINGS)))
        both = merge("groceries", [data, data])
        self.assertEqual(both["mails"], data["mails"])
        asked = Material.of({"groceries": both}, NOW, 2).question("Résume.", NOW, quiet=False).data
        self.assertIn("Votre commande Uber Eats", asked)
        self.assertNotIn("18,40", asked)
        self.assertNotIn("18,40", json.dumps(asked))


if __name__ == "__main__":
    unittest.main()
