"""The mailbox, Bankin' (read in its mails) and the CSV exports of the banks."""

from __future__ import annotations  # `FakeImap` has a method named `list`, as imaplib does

import imaplib
import unittest
from email.message import EmailMessage
from typing import Any
from unittest import mock

from kit.contract import Context, ProviderError
from kit.shapes import Account
from tests.support import NOW, ZONE, KitTest, context, provider

BANKIN = "Bankin' <support@bankin.example>"
SETTINGS = {"host": "imap.example.org", "user": "alice@example.org", "password": "abcd efgh"}


def mail(subject: str, sender: str, day: str = "Thu, 24 Dec 2026 07:00:00 +0100", cells: tuple[str, ...] = ()) -> bytes:
    """A mail as a server gives it; `cells` are the cells of its HTML table."""
    message = EmailMessage()
    message["Subject"], message["From"], message["Date"], message["Message-ID"] = subject, sender, day, f"<{subject}@x>"
    message.set_content("text")
    rows = "".join(f"<tr><td class='cell'>{cell}</td></tr>" for cell in cells)
    message.add_alternative(f"<html><head><style>td {{}}</style></head><table>{rows}</table></html>", subtype="html")
    return message.as_bytes()


class FakeImap:
    """An IMAP server in memory; `found` maps a word of a search to its mails; `log` is what was asked."""

    found: dict[str, list[bytes]] = {}
    log: list[Any] = []
    folders = [b'(\\HasNoChildren) "/" "INBOX"', b'(\\All \\HasNoChildren) "/" "[Gmail]/Tous les messages"']
    refuses = False

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self.log.append(host)
        self.mails: list[bytes] = []

    def login(self, user: str, password: str) -> None:
        if self.refuses:
            raise imaplib.IMAP4.error("no")
        self.log.append((user, password))

    def list(self) -> tuple[str, list[bytes]]:
        return "OK", self.folders

    def select(self, folder: str, readonly: bool) -> tuple[str, list[bytes]]:
        self.log.append((folder, readonly))
        return "OK", [b"1"]

    def search(self, _charset: None, criterion: str) -> tuple[str, list[bytes]]:
        self.log.append(criterion)
        start = len(self.mails)
        self.mails += next((mails for word, mails in self.found.items() if word in criterion), [])
        return "OK", [b" ".join(str(index + 1).encode() for index in range(start, len(self.mails)))]

    def fetch(self, number: str, part: str) -> tuple[str, list[Any]]:
        self.log.append(part)
        return "OK", [(b"1 (BODY", self.mails[int(number) - 1]), b")"]

    def logout(self) -> None:
        self.log.append("logout")

    def shutdown(self) -> None:
        self.log.append("shutdown")


class MailboxTest(KitTest):
    """A test with a mailbox in memory; `log` holds what was asked of it."""

    def serve(self, found: dict[str, list[bytes]], refuses: bool = False) -> None:
        self.log: list[Any] = []
        kind = type("Imap", (FakeImap,), {"found": found, "refuses": refuses, "log": self.log})
        patch = mock.patch("kit.mailbox.imaplib.IMAP4_SSL", kind)
        patch.start()
        self.addCleanup(patch.stop)


class UnreadMails(MailboxTest):
    """`mail-imap`."""

    module = provider("mail-imap")

    def test_the_latest_unread_mails_come_first(self) -> None:
        older = mail("Ancien", "Bob <bob@example.org>", "Wed, 23 Dec 2026 10:00:00 +0000")
        self.serve({"UNSEEN": [older, mail("=?utf-8?q?No=C3=ABl?=", "carol@example.org")]})
        data = self.module.collect(context(**SETTINGS))
        self.assertEqual(data.unread, 2)
        self.assertEqual(
            [(item.sender, item.subject) for item in data.mails], [("carol@example.org", "Noël"), ("Bob", "Ancien")]
        )

    def test_a_mail_opens_in_gmail_only(self) -> None:
        for host, link in (
            ("imap.gmail.com", "https://mail.google.com/mail/?authuser=alice%40example.org#search/rfc822msgid%3AA%40x"),
            ("imap.example.org", ""),
        ):
            with self.subTest(host=host):
                self.serve({"UNSEEN": [mail("A", "Carol <carol@shop.example>")]})
                found = self.module.collect(context(**{**SETTINGS, "host": host})).mails[0]
                self.assertEqual((found.sender, found.address, found.link), ("Carol", "carol@shop.example", link))

    def test_nothing_is_marked_as_read(self) -> None:
        self.serve({"UNSEEN": [mail("A", "a@example.org")]})
        self.module.collect(context(**SETTINGS))
        self.assertIn(("INBOX", True), self.log)
        self.assertIn(("alice@example.org", "abcdefgh"), self.log)
        self.assertTrue(all("PEEK" in entry for entry in self.log if isinstance(entry, str) and "BODY" in entry))
        self.assertEqual(self.log[-1], "logout")

    def test_a_wrong_password_is_explained(self) -> None:
        self.serve({}, refuses=True)
        with self.assertRaisesRegex(ProviderError, "mot de passe d'application"):
            self.module.collect(context(**SETTINGS))


DAILY = (
    "Balance quotidienne",
    "Jeudi 24 d&eacute;cembre",
    "Banque Populaire",
    "Compte Cheques&nbsp;1&nbsp;243,57&nbsp;&euro;",
    "Consulter ce compte",
    "Livret A 5&nbsp;000,00 &euro;",
    "BoursoBank Compte joint -12,30 &euro;",
    "Pr&ecirc;t maison",
    "-85 000,00 &euro;",
)
ALERT = (
    "Alerte de transactions",
    "Boulangerie...",
    "-45,20&nbsp;&euro;",
    "Mer. 23 décembre 2026",
    "Compte Cheques",
    "Alimentation",
    "Salaire",
    "2&nbsp;450,00&nbsp;&euro;",
    "Mar. 1 décembre 2026",
    "Compte Cheques",
    "Revenus",
)


class Bankin(MailboxTest):
    """`bank-bankin`: the daily mail and the alerts."""

    module = provider("bank-bankin")

    def serve_mails(self, daily: list[bytes], alerts: list[bytes]) -> None:
        self.serve({'SUBJECT "Balance quotidienne" SINCE': daily, "NOT SUBJECT": alerts})

    def test_balances_and_operations_are_read(self) -> None:
        self.serve_mails(
            [mail("Balance quotidienne", BANKIN, cells=DAILY)],
            [mail("Alerte", BANKIN, cells=ALERT)],
        )
        data = self.module.collect(context(**SETTINGS))
        self.assertEqual(
            data.accounts,
            [
                Account("Banque Populaire", "Compte Cheques", 1243.57, "current"),
                Account("Banque Populaire", "Livret A", 5000.0, "savings"),
                Account("BoursoBank", "Compte joint", -12.3, "current"),
                Account("BoursoBank", "Prêt maison", -85000.0, "debt"),
            ],
        )
        operations = [(item.day, item.label, item.amount, item.category) for item in data.transactions]
        expected = [("2026-12-23", "Boulangerie…", -45.2, "Alimentation"), ("2026-12-01", "Salaire", 2450.0, "Revenus")]
        self.assertEqual(operations, expected)
        self.assertEqual(data.balances_day, "2026-12-24")

    def test_it_reads_the_mailbox_already_connected(self) -> None:
        self.serve_mails([mail("Balance quotidienne", BANKIN, cells=DAILY)], [])
        linked = Context({"mailbox": "box"}, NOW, ZONE, linked={"box": SETTINGS})
        self.assertEqual(len(self.module.collect(linked).accounts), 4)
        with self.assertRaisesRegex(ProviderError, "n'est plus branchée"):
            self.module.collect(Context({"mailbox": "gone"}, NOW, ZONE))

    def test_no_mail_yet_says_what_to_do(self) -> None:
        self.serve_mails([], [])
        with self.assertRaisesRegex(ProviderError, "active les mails"):
            self.module.collect(context(**SETTINGS))


class Csv(unittest.TestCase):
    """`bank-csv`: the shapes of export met at several banks."""

    module = provider("bank-csv")

    def read(self, text: str) -> list[tuple[str, str, float]]:
        return [(item.day, item.label, item.amount) for item in self.module.read_operations(text, "Compte")]

    def test_the_usual_shapes(self) -> None:
        expected = [("2026-12-24", "PAIEMENT CB MARCHE", -1234.5), ("2026-12-23", "VIREMENT", 10.0)]
        cases = {
            "semicolon": "Date;Libellé;Montant\n24/12/2026;PAIEMENT CB  MARCHE;-1 234,50\n23/12/2026;VIREMENT;10,00\n",
            "debit and credit": "Date;Libellé;Débit euros;Crédit euros\n24/12/2026;PAIEMENT CB MARCHE;1.234,50;\n"
            "23/12/2026;VIREMENT;;10,00\n",
            "english": 'Date,Description,Amount\n2026-12-24,PAIEMENT CB MARCHE,"-1,234.50"\n2026-12-23,VIREMENT,10\n',
            "details first": "\ufeffCompte n°;1\nSolde;12,00\n\nDate opération;Date valeur;Libellé;Montant (€)\n"
            "24/12/2026;24/12/2026;PAIEMENT CB MARCHE;-1234,50\n23/12/2026;23/12/2026;VIREMENT;+10,00\nTotal;;;\n",
            "label on two lines": 'Date;Libellé;Montant\n24/12/2026;"PAIEMENT CB\nMARCHE";-1234,50\n'
            "23/12/2026;VIREMENT;10\n",
        }
        for name, text in cases.items():
            with self.subTest(shape=name):
                self.assertEqual(self.read(text), expected)

    def test_a_foreign_file_is_refused(self) -> None:
        with self.assertRaisesRegex(ProviderError, "colonnes"):
            self.read("nom;age\nBob;12\n")

    def test_numbers(self) -> None:
        cases = {"1\u202f234,56 €": 1234.56, "\u22125,00": -5.0, "1,234.5": 1234.5, "": None, "abc": None, "12": 12.0}
        for text, value in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.module.read_number(text), value)

    def test_an_operation_keeps_its_identifier_in_the_next_export(self) -> None:
        coffee = "24/12/2026;CAFE;-2,00\n"
        first = self.module.read_operations(f"Date;Libellé;Montant\n{coffee}{coffee}", "Compte")
        later = self.module.read_operations(f"Date;Libellé;Montant\n25/12/2026;PAIN;-1,00\n{coffee}{coffee}", "Compte")
        self.assertEqual(len({item.id for item in first}), 2)
        self.assertLess({item.id for item in first}, {item.id for item in later})


OFX_SGML = """OFXHEADER:100
DATA:OFXSGML

<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>EUR
<BANKACCTFROM><BANKID>30002<ACCTID>00012345678</BANKACCTFROM>
<BANKTRANLIST><DTSTART>20261201<DTEND>20261224
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261223<TRNAMT>-45,20<FITID>A1<NAME>CB MARCHE<MEMO>CB MARCHE &amp; FILS
</STMTTRN>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261224120000[+1:CET]<TRNAMT>+2450.00<FITID>A2<NAME>VIREMENT<MEMO>SALAIRE
</STMTTRN>
<STMTTRN><DTPOSTED>bad<TRNAMT>1<FITID>A3</STMTTRN>
</BANKTRANLIST><LEDGERBAL><BALAMT>1243.57<DTASOF>20261224</LEDGERBAL>
<AVAILBAL><BALAMT>9.99<DTASOF>20261224</AVAILBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""
OFX_XML = """<?xml version="1.0"?><OFX>
<STMTRS><BANKACCTFROM><ACCTID>1111</ACCTID></BANKACCTFROM><BANKTRANLIST><STMTTRN><DTPOSTED>20261220</DTPOSTED>
<TRNAMT>-5.00</TRNAMT><FITID>1</FITID><NAME>PAIN</NAME></STMTTRN></BANKTRANLIST>
<LEDGERBAL><BALAMT>10.00</BALAMT><DTASOF>20261224</DTASOF></LEDGERBAL></STMTRS>
<CCSTMTRS><CCACCTFROM><ACCTID>2222</ACCTID></CCACCTFROM><BANKTRANLIST><STMTTRN><DTPOSTED>20261221</DTPOSTED>
<TRNAMT>-7.00</TRNAMT><FITID>1</FITID><NAME>TRAIN</NAME></STMTTRN></BANKTRANLIST></CCSTMTRS></OFX>"""


class Ofx(unittest.TestCase):
    """`bank-csv` with the file accounting programs read."""

    module = provider("bank-csv")

    def test_the_old_form_has_no_closing_tags(self) -> None:
        data = self.module.collect(context(file=OFX_SGML, bank="Ma banque", account="Courant"))
        found = [(item.day, item.label, item.amount, item.account) for item in data.transactions]
        expected = [
            ("2026-12-24", "VIREMENT SALAIRE", 2450.0, "Courant"),
            ("2026-12-23", "CB MARCHE & FILS", -45.2, "Courant"),
        ]
        self.assertEqual(found, expected)
        self.assertEqual(data.accounts, [Account("Ma banque", "Courant", 1243.57)])
        self.assertEqual(data.balances_day, "2026-12-24")

    def test_several_accounts_keep_the_end_of_their_number(self) -> None:
        data = self.module.collect(context(file=OFX_XML, bank="Ma banque"))
        self.assertEqual([item.account for item in data.transactions], ["Compte 2222", "Compte 1111"])
        self.assertEqual(data.accounts, [Account("Ma banque", "Compte 1111", 10.0)])
        self.assertEqual(len({item.id for item in data.transactions}), 2)


if __name__ == "__main__":
    unittest.main()
