#!/usr/bin/env python3
"""Characterization test of collectors/groceries.py: Carrefour Drive, PrepMyMeal, HelloFresh and Uber Eats from Gmail.

The collector is started as a script (like refresh.py does) over a fake IMAP session and a frozen clock, with the
two output files in a temporary data directory: no network, no secret.

python3 -I tests/test_collector_groceries.py
"""

from __future__ import annotations

import datetime
import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_admin_tiles as harness  # noqa: E402

NOW = datetime.datetime(2026, 11, 24, 12, 0)
CARREFOUR = harness.DATA / "stores" / "courses-carrefour.json"
FOLLOW_UP = harness.DATA / "stores" / "courses-suivi.json"
SECRET = {"adresse": "me@example.com", "mot_de_passe": "x"}
CARREFOUR_BODY = (
    "<html><style>p{color:red}</style><body><p>Confirmation de votre commande n° 123456789 </p>"
    "<p>Retrait Drive Mer. 26 nov. 18h00 - 18h30</p>"
    "<p>Annuler ma commande Carrefour Villeurbanne Zac des Peupliers Voir l'itinéraire</p>"
    "<p>Produits commandés Qté PU Payé Lait demi-écrémé 6 1,05 € 6,30 € Pain&nbsp;complet 1 1,20 € 1,20 € "
    "Total 1 7,50 € 7,50 €</p><p>Montant payé 7,50 €</p></body></html>"
)


def carrefour_mail(
    number: str = "123456789", message_id: int = 255, subject: str = "Confirmation de votre commande"
) -> dict[str, Any]:
    """A Carrefour Drive confirmation mail with the given order number, id and subject."""
    body = CARREFOUR_BODY.replace("123456789", number)
    return harness.build_mail(
        sender="Carrefour <noreply@services.carrefour.fr>",
        subject=subject,
        date="Tue, 24 Nov 2026 09:30:00 +0100",
        html=body,
        message_ids=(77, message_id),
    )


def mails() -> list[dict]:
    """The canned mailbox of the first-pass scenarios (Carrefour, PrepMyMeal, HelloFresh, Uber Eats)."""
    return [
        carrefour_mail(),
        carrefour_mail("987654321", 256, "Autre sujet Confirmation"),
        harness.build_mail(
            sender="PrepMyMeal <hello@prepmymeal.fr>",
            subject="Commande #C197085 confirmée",
            date="Mon, 23 Nov 2026 20:00:00 +0100",
            html="<p>Livraison prévue le 28.11.2026</p><p>Total €42,50</p>",
            message_ids=(88, 300),
        ),
        harness.build_mail(
            sender="HelloFresh <a@hellofresh.fr>",
            subject="N'oubliez pas de choisir vos recettes",
            date="Sat, 21 Nov 2026 08:00:00 +0100",
            text="rappel",
            message_ids=(1, 401),
        ),
        harness.build_mail(
            sender="HelloFresh <a@hellofresh.fr>",
            subject="Facture impayée",
            date="Sun, 22 Nov 2026 08:00:00 +0100",
            html="<p>Régler 54,99 € maintenant</p>",
            message_ids=(2, 402),
        ),
        harness.build_mail(
            sender="Uber Eats <uber@uber.com>",
            subject="Votre commande Uber Eats",
            date="Fri, 20 Nov 2026 19:00:00 +0100",
            html="<p>20 nov. 2026 19:45 Voici votre facture pour Carrefour City By Uber. Total 12,34 €</p>",
            message_ids=(3, 500),
        ),
        harness.build_mail(
            sender="Uber Eats <uber@uber.com>",
            subject="Remboursement Uber Eats",
            date="Sat, 21 Nov 2026 19:00:00 +0100",
            html=(
                "<p>20 nov. 2026 19:45 votre facture pour Carrefour City By Uber. "
                "Total 12,34 € Nouveau total 10,00 €</p>"
            ),
            message_ids=(4, 501),
        ),
    ]


def run(imap_mails: list[dict], secret: dict | None = SECRET, *, fail_on: tuple[str, ...] = ()) -> dict:
    """Run the groceries collector against the fake IMAP mailbox and return what it wrote and printed."""
    fake = harness.FakeImap(imap_mails, search_failures=fail_on)
    with (
        mock.patch("core.gmail_imap.connect", lambda _credentials: fake),
        mock.patch("core.keychain_secrets.read_json_secret", lambda _name: secret),
    ):
        ran = harness.run_script(harness.collector_file("groceries"), now=NOW)
    files = {
        path.name: json.loads(path.read_text(encoding="utf-8")) for path in (CARREFOUR, FOLLOW_UP) if path.exists()
    }
    return {**ran, "files": files, "imap": fake}


class GroceriesTests(unittest.TestCase):
    """Passes of the groceries collector over the Carrefour, PrepMyMeal, HelloFresh and Uber Eats mails."""

    def setUp(self) -> None:
        harness.reset(harness.DATA)

    def test_first_pass_collects_every_source(self) -> None:
        got = run(mails())
        self.check_first_pass_summary(got)
        self.check_first_pass_carrefour(got)
        self.check_first_pass_follow_up(got)

    def check_first_pass_summary(self, got: dict) -> None:
        """The first pass exits cleanly, prints one summary line and queries the expected IMAP folder."""
        self.assertEqual(got["code"], 0)
        self.assertEqual(
            got["stdout"],
            "courses : Drive 1 nouvelle(s) commande(s), PrepMyMeal 1, HelloFresh 2, Uber Eats 2"
            " (mails déjà connus ignorés)\n",
        )
        self.assertTrue(got["imap"].logged_out)
        self.assertEqual(got["imap"].selected, ['"[Gmail]/Tous les messages"'])
        self.assertIn('(FROM "services.carrefour.fr" SUBJECT "Confirmation" SINCE "03-Nov-2026")', got["imap"].criteria)

    def check_first_pass_carrefour(self, got: dict) -> None:
        """Drive Carrefour orders are written with their products and Gmail link."""
        carrefour = got["files"]["courses-carrefour.json"]
        self.assertEqual(carrefour["releve_le"], "2026-11-24")
        self.assertEqual(carrefour["source"], "Gmail, confirmations de commande Drive Carrefour (collecte-courses.py)")
        self.assertEqual(
            carrefour["commandes"],
            [
                {
                    "numero": "123456789",
                    "commande_le": "2026-11-24T08:30:00Z",
                    "retrait": "2026-11-26",
                    "jour_affiche": "Mer. 26 nov.",
                    "creneau": "18h00-18h30",
                    "magasin": "Carrefour Villeurbanne",
                    "mode": "drive",
                    "mode_libelle": "Retrait Drive",
                    "adresse": "Zac des Peupliers Voir l'itinéraire".removesuffix(" Voir l'itinéraire"),
                    "total": 7.5,
                    "lien": "https://mail.google.com/mail/?authuser=me@example.com#all/thread-f:77|msg-f:255",
                    "message_id": "ff",
                    "produits": [
                        {"nom": "Lait demi-écrémé", "qte": 6, "pu": 1.05},
                        {"nom": "Pain complet", "qte": 1, "pu": 1.2},
                    ],
                    "source": "collectors/groceries.py",
                }
            ],
        )

    def check_first_pass_follow_up(self, got: dict) -> None:
        """PrepMyMeal, HelloFresh and Uber Eats follow-ups are written with the mails already read."""
        follow_up = got["files"]["courses-suivi.json"]
        self.assertEqual(follow_up["releve_le"], "2026-11-24")
        self.assertEqual(
            follow_up["prepmymeal"],
            [
                {
                    "numero": "C197085",
                    "commande_le": "2026-11-23",
                    "livraison": "2026-11-28",
                    "total": 42.5,
                    "lien": "https://mail.google.com/mail/?authuser=me@example.com#all/thread-f:88",
                }
            ],
        )
        self.assertEqual(
            follow_up["hellofresh"],
            {
                "rappels_recettes": ["2026-11-21"],
                "impayes": [
                    {
                        "date": "2026-11-22",
                        "montant": 54.99,
                        "lien": "https://mail.google.com/mail/?authuser=me@example.com#all/thread-f:2|msg-f:402",
                    }
                ],
            },
        )
        self.assertEqual(
            follow_up["ubereats"],
            [
                {
                    "date": "2026-11-20",
                    "heure": "19:45",
                    "enseigne": "Carrefour City",
                    "total": 10.0,
                    "lien": "https://mail.google.com/mail/?authuser=me@example.com#all/thread-f:3",
                    "courses": True,
                    "rembourse": True,
                }
            ],
        )
        self.assertEqual(follow_up["_mails_lus"], ["500", "501"])
        self.assertTrue(follow_up["_lisezmoi"].startswith("Tenu par collecte-courses.py"))

    def test_second_pass_adds_nothing_and_keeps_files_untouched(self) -> None:
        run(mails())
        before = {path: path.read_text(encoding="utf-8") for path in (CARREFOUR, FOLLOW_UP)}
        got = run(mails())
        self.assertEqual(
            got["stdout"],
            "courses : Drive 0 nouvelle(s) commande(s), PrepMyMeal 0, HelloFresh 0, Uber Eats 0"
            " (mails déjà connus ignorés)\n",
        )
        self.assertEqual({path: path.read_text(encoding="utf-8") for path in before}, before)

    def test_not_configured_exits_1_with_the_failure_line(self) -> None:
        got = run([], secret=None)
        self.assertEqual(got, {**got, "code": "gmail non configuré", "stdout": ""})

    def test_imap_failure_is_reported(self) -> None:
        got = run(mails(), fail_on=("prepmymeal",))
        self.assertEqual(got["code"], 1)
        self.assertEqual(got["stdout"], "courses : échec error recherche refusée\n")
        self.assertTrue(got["imap"].logged_out)


if __name__ == "__main__":
    unittest.main()
