#!/usr/bin/env python3
"""Characterization test of the Gmail collector (collectors/gmail.py), replayed on a fake IMAP mailbox.

The mailbox holds ordinary mails (classified by the settings' rules), a mail with an unreadable date, and the four kinds
of Bankin' mail (daily balances, transaction alert, balance alert, overdraft alert). The clock is fixed, the stores are
temporary, nothing touches the network. What the collector prints and writes (mails-direct.json, the extract cache, the
balance history, the movement history and the sliding window) is frozen by hashes taken before the collector's
readability refactoring: the page build reads those files and the refresh journal shows the printed line.

python3 -I tests/test_collector_gmail.py
"""

from __future__ import annotations

import datetime
import email.message
import email.utils
import hashlib
import io
import json
import os
import re
import runpy
import sys
import tempfile
import time
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Never, Self
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
from collectors import gmail  # noqa: E402
from collectors.shared import accounts  # noqa: E402


class FixedDate(datetime.date):
    """`date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> Self:
        return cls(2026, 11, 24)


class FixedDateTime(datetime.datetime):
    """`datetime` whose `now()` returns the frozen test moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> Self:
        return cls(2026, 11, 24, 10, 30, 0)


FAKE_DATETIME = types.SimpleNamespace(date=FixedDate, datetime=FixedDateTime, timedelta=datetime.timedelta)

SETTINGS = {
    "gmail": {
        "jours": 3,
        "maximum": 50,
        "extraits_max": 2,
        "regles": [
            {"contient": ["carrefour", "drive"], "categorie": "courses", "action": "suivre"},
            {"contient": ["spam-promo"], "categorie": "promo"},
        ],
    },
    "banque": {"jours_mouvements": 7, "banques_bankin": ["Crédit Agricole de Normandie", "BoursoBank", "Revolut"]},
    "finances": {"budget": {"suivi": {"depuis": "2026-11-01"}}},
}


def mail(sender: str, subject: str, date: str | None, body: str = "", html: bool = False) -> email.message.EmailMessage:
    """An RFC 822 mail (plain text or HTML), as the IMAP fake returns it."""
    msg = email.message.EmailMessage()
    msg["From"], msg["Subject"] = sender, subject
    if date:
        msg["Date"] = date
    msg.set_content(body or "texte", subtype="html" if html else "plain")
    return msg


def bankin(subject: str, date: str | None, cells_html: str) -> email.message.EmailMessage:
    """A Bankin' alert mail whose body is the given table cells."""
    return mail("Bankin' <noreply@bankin.com>", subject, date, f"<html><body>{cells_html}</body></html>", html=True)


def cells(*items: object) -> str:
    """HTML table cells for the given values."""
    return "".join(f"<td>{item}</td>" for item in items)


MAILBOX = [
    mail(
        "Carrefour Drive <drive@carrefour.fr>",
        "Votre commande drive",
        "Mon, 23 Nov 2026 10:00:00 +0100",
        "Retrait demain 18h",
    ),
    mail("Ami <ami@example.org>", "Salut", "Sun, 22 Nov 2026 09:00:00 +0100", "Un message d'un ami\n" * 3),
    mail("Promo <x@y.fr>", "spam-promo -50%", "garbage date", "achetez"),
    mail("Autre <autre@example.org>", "Sans extrait budget", "Tue, 24 Nov 2026 07:00:00 +0100", "troisieme mail"),
    bankin(
        "Balance quotidienne",
        "Mon, 23 Nov 2026 06:00:00 +0100",
        cells(
            "Balance quotidienne",
            "Crédit Agricole de Normandie Compte Cheques&nbsp;1 243,57&nbsp;€",
            "Livret CAN&nbsp;41,90&nbsp;€",
            "BoursoBank M Dupont&nbsp;43,26&nbsp;€",
            "Crédit immobilier&nbsp;-95 000,10&nbsp;€",
        ),
    ),
    bankin(
        "Notification transactions",
        "Tue, 24 Nov 2026 08:00:00 +0100",
        cells(
            "Alerte de transactions",
            "Carrefour City Lyon...",
            "-45,20 €",
            "Lun. 23 novembre 2026",
            "FR Compte Courant",
            "Alimentation",
            "Boulangerie",
            "12,50 €",
            "Mar. 24 novembre 2026",
            "FR Compte Courant",
            "Alimentation",
        ),
    ),
    bankin(
        "Alerte", "Tue, 24 Nov 2026 08:30:00 +0100", cells("Alerte de balances", "BoursoBank Compte 1", "1 200,00 €")
    ),
    bankin(
        "Bouclier : découvert",
        "Tue, 24 Nov 2026 09:00:00 +0100",
        cells("Votre limite de découvert est presque atteinte : Compte Courant : -120,00 €"),
    ),
]


class FakeIMAP:
    """In-memory IMAP connection serving the canned mailbox."""

    def __init__(self) -> None:
        self.messages = {str(i + 1).encode(): msg for i, msg in enumerate(MAILBOX)}
        self.logged_out = False

    def select(self, name: str, readonly: bool = False) -> tuple[str, list[bytes]]:
        """Select the mailbox: always one message."""
        return "OK", [b"1"]

    def search(self, _charset: str | None, criterion: str) -> tuple[str, list[bytes]]:
        """Message ids matching the IMAP search: the daily balances, the Bankin' mails or every mail."""
        ids = list(self.messages)
        if "Balance quotidienne" in criterion:
            ids = [i for i, m in self.messages.items() if m["Subject"] == "Balance quotidienne"]
        elif '"bankin"' in criterion:
            ids = [i for i, m in self.messages.items() if "bankin" in m["From"].lower()]
        return "OK", [b" ".join(ids)]

    def fetch(self, ident: bytes, spec: str) -> tuple[str, list[tuple[bytes, bytes] | bytes]]:
        """The headers or the whole message, with Gmail thread and message ids."""
        msg = self.messages[ident]
        meta = f"{ident.decode()} (X-GM-THRID {1000 + int(ident)} X-GM-MSGID {5000 + int(ident)} "
        if "HEADER.FIELDS" in spec:
            header = msg.as_bytes().split(b"\n\n", 1)[0] + b"\n\n"
            return "OK", [(meta.encode() + b"BODY[HEADER.FIELDS (FROM SUBJECT DATE)] {1}", header), b")"]
        return "OK", [(meta.encode() + b"BODY[] {1}", msg.as_bytes()), b")"]

    def logout(self) -> None:
        self.logged_out = True


class CollectorTests(unittest.TestCase):
    """Whole passes of the Gmail collector on a fake mailbox."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        old_tz = os.environ.get("TZ")
        os.environ["TZ"] = "Europe/Paris"
        time.tzset()
        self.addCleanup(self.restore, old_tz)

    @staticmethod
    def restore(old_tz: str | None) -> None:
        """Put the TZ variable back as it was before the test."""
        if old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old_tz
        time.tzset()

    def replay(self, secret: dict[str, str] | None = None) -> tuple[int, str, dict[str, str], FakeIMAP]:
        """Run the collector on the fake mailbox; return the exit code, the printed text, the files and the mailbox."""
        imap = FakeIMAP()
        out = io.StringIO()
        with (
            mock.patch.object(gmail, "CONFIG", SETTINGS),
            mock.patch.object(gmail, "CFG", SETTINGS["gmail"]),
            mock.patch.object(gmail, "datetime", FAKE_DATETIME),
            mock.patch.object(gmail, "store_path", lambda name, ensure=False: self.folder / name),
            mock.patch.object(accounts, "store_path", lambda name, ensure=False: self.folder / name),
            mock.patch.object(
                gmail, "read_json_secret", lambda name: secret if secret is not None else {"adresse": "a@b.c"}
            ),
            mock.patch.object(gmail.gmail_imap, "connect", lambda ident: imap),
            redirect_stdout(out),
        ):
            code = gmail.main()
        files = {p.name: p.read_text(encoding="utf-8") for p in sorted(self.folder.iterdir())}
        return code, out.getvalue(), files, imap

    def test_without_credentials_it_says_so(self) -> None:
        out = io.StringIO()
        with mock.patch.object(gmail, "read_json_secret", lambda name: None), redirect_stdout(out):
            self.assertEqual(gmail.main(), 0)
        self.assertIn("gmail non configuré", out.getvalue())

    def test_the_whole_pass(self) -> None:
        code, printed, files, imap = self.replay()
        self.assertEqual(code, 0)
        self.assertTrue(imap.logged_out)
        self.assertEqual(
            sorted(files),
            [
                "banque-historique.json",
                "banque-mouvements.json",
                "banque-soldes.json",
                "mails-direct.json",
                "mails-extraits.json",
            ],
        )
        mails = {m["objet"]: m for m in json.loads(files["mails-direct.json"])["mails"]}
        self.assertEqual(
            (mails["Votre commande drive"]["categorie"], mails["Votre commande drive"]["action"]), ("courses", "suivre")
        )
        self.assertEqual(mails["spam-promo -50%"]["quand"], "")
        self.assertEqual(mails["Sans extrait budget"]["extrait"], "")  # the third extract is over the limit of two
        self.assertEqual(json.loads(files["banque-soldes.json"])["jours"]["2026-11-23"][0]["compte"], "Compte Cheques")
        kinds = {c["compte"]: c["genre"] for c in json.loads(files["banque-soldes.json"])["jours"]["2026-11-23"]}
        self.assertEqual(
            kinds,
            {"Compte Cheques": "courant", "Livret CAN": "epargne", "M Dupont": "courant", "Crédit immobilier": "dette"},
        )
        moves = json.loads(files["banque-mouvements.json"])
        self.assertEqual((len(moves["mouvements"]), [a["type"] for a in moves["alertes"]]), (2, ["solde", "decouvert"]))
        self.assertEqual(moves["mouvements"][0]["libelle"], "Carrefour City Lyon…")
        self.assertIn("soldes Bankin' : 1 nouveau(x), 1 jours d'historique", printed)
        self.assertIn("mouvements Bankin' : 2, alertes : 2", printed)
        payload = printed + "".join(files[k] for k in sorted(files))
        self.assertEqual(hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16], "af1962e100c11809")

    def test_written_entries_keep_the_wire_key_order(self) -> None:
        _, _, files, _ = self.replay()
        mail_keys = list(json.loads(files["mails-direct.json"])["mails"][0])
        self.assertEqual(mail_keys, ["de", "adresse", "objet", "quand", "categorie", "action", "extrait", "lien"])
        moves = json.loads(files["banque-mouvements.json"])
        self.assertEqual(
            list(moves["mouvements"][0]),
            ["id", "recu", "date", "libelle", "montant", "compte", "banque", "categorie", "lien"],
        )
        self.assertEqual(list(moves["alertes"][0]), ["recu", "type", "compte", "banque", "solde", "lien"])
        balance = json.loads(files["banque-soldes.json"])["jours"]["2026-11-23"][0]
        self.assertEqual(list(balance), ["banque", "compte", "solde", "genre"])

    def test_a_second_pass_reads_two_more_extracts_and_keeps_the_histories(self) -> None:
        self.replay()
        code, printed, files, _ = self.replay()
        self.assertEqual(code, 0)
        self.assertIn("2 extrait(s) lu(s)", printed)  # two more mails get their extract
        self.assertEqual(len(json.loads(files["banque-historique.json"])["mouvements"]), 2)
        self.assertEqual(
            hashlib.sha256((printed + files["mails-extraits.json"]).encode("utf-8")).hexdigest()[:16],
            "5162ccae6622eb6b",
        )

    def test_a_failing_extract_fetch_gives_nothing_and_leaves_an_incident(self) -> None:
        class BrokenIMAP(FakeIMAP):
            """Mailbox whose message fetch fails."""

            def fetch(self, ident: bytes, spec: str) -> Never:
                raise OSError("connection reset")

        cache: dict[str, str] = {}
        extracted = [0]
        with mock.patch("collectors.shared.incident_log.record_incident") as record_incident:
            self.assertIsNone(gmail._mail_extract(BrokenIMAP(), b"1", "k", cache, extracted))
        self.assertEqual((cache, extracted), ({}, [0]))
        record_incident.assert_called_once_with("gmail", "mail text fetch : OSError connection reset")

    def test_decoding_classification_and_text(self) -> None:
        """Header decoding, mail classification and the text extracted from an HTML mail."""
        self.assertEqual(gmail.decode("=?utf-8?q?Caf=C3=A9?= au lait"), "Café  au lait")
        self.assertEqual(gmail.decode(None), "")
        with mock.patch.object(gmail, "CFG", SETTINGS["gmail"]):
            self.assertEqual(gmail.classify("Drive Carrefour", "x")["categorie"], "courses")
            self.assertIsNone(gmail.classify("Nobody", "nothing"))
        html = mail(
            "a",
            "b",
            None,
            "<html><head><title>t</title></head><body><style>x{}</style>Bonjour&nbsp;42,00&nbsp;€</body></html>",
            True,
        )
        self.assertEqual(gmail.mail_text(html), "Bonjour¦42,00¦€")
        self.assertEqual(re.sub(r"\s", "", gmail.mail_text(mail("a", "b", None, "  a   b  "))), "ab")


class LastLineOfDefenceTests(unittest.TestCase):
    def test_an_unexpected_failure_prints_one_journal_line_and_exits_1(self) -> None:
        out = io.StringIO()
        with (
            mock.patch("core.keychain_secrets.read_json_secret", side_effect=RuntimeError("keychain locked")),
            redirect_stdout(out),
            self.assertRaises(SystemExit) as raised,
        ):
            runpy.run_path(str(ROOT / "collectors" / "gmail.py"), run_name="__main__")
        self.assertEqual((raised.exception.code, out.getvalue()), (1, "gmail : échec RuntimeError keychain locked\n"))


if __name__ == "__main__":
    unittest.main()
