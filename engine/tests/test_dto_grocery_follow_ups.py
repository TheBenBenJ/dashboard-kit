#!/usr/bin/env python3
"""Freeze the PrepMyMeal orders and the HelloFresh unpaid reminders.

python3 -I tests/test_dto_grocery_follow_ups.py
"""

from __future__ import annotations

import datetime
import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collectors import groceries  # noqa: E402

NOON = datetime.datetime(2026, 11, 20, 12, 0, tzinfo=datetime.UTC)
ADDRESS = "someone@example.test"


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class FakeMailbox:
    """A mailbox that serves prepared (subject, day offset, body) mails, without any connection."""

    def __init__(self, *mails: tuple[str, int, str]) -> None:
        self.mails = mails

    def headers(self, _sender: str, _days: int, *, subject: str = "") -> list[groceries.MailHeader]:
        """One header per prepared mail."""
        return [
            groceries.MailHeader(str(index).encode(), subject, NOON + datetime.timedelta(days=offset), "11", "22")
            for index, (subject, offset, _body) in enumerate(self.mails)
        ]

    def body(self, header: groceries.MailHeader) -> str:
        """The prepared body of this header."""
        return self.mails[int(header.number)][2]

    def link(self, header: groceries.MailHeader, *, message: bool = False) -> str:
        """The page of Gmail, as the real mailbox gives it."""
        return groceries.gmail_link(ADDRESS, header.thread_id, header.message_id if message else None)

    def close(self) -> None:
        """Nothing was opened."""


class GroceryFollowUpsTest(unittest.TestCase):
    """The lists mix dicts read from the file and new ones: all stay dicts."""

    def test_prepmymeal(self) -> None:
        """A complete order, then one without delivery nor total (written as null)."""
        orders: list[dict[str, Any]] = [{"numero": "C10000", "commande_le": "2026-10-01"}]
        box: Any = FakeMailbox(
            ("Commande #C20000 confirmée", 0, "Livraison prévue le 25.11.2026 Total € 59,90"),
            ("Commande #C20001 confirmée", 1, "Merci"),
        )
        self.assertEqual(groceries.collect_prepmymeal(box, orders), 2)
        link = groceries.gmail_link(ADDRESS, "11")
        complete = {
            "numero": "C20000",
            "commande_le": "2026-11-20",
            "livraison": "2026-11-25",
            "total": 59.9,
            "lien": link,
        }
        bare = {"numero": "C20001", "commande_le": "2026-11-21", "livraison": None, "total": None, "lien": link}
        self.assertEqual(_wire(orders), _wire([{"numero": "C10000", "commande_le": "2026-10-01"}, complete, bare]))

    def test_hellofresh_unpaid(self) -> None:
        """A reminder without an amount takes the previous one."""
        box: Any = FakeMailbox(("Impayé", 0, "Il reste 45,99 € à régler"), ("Impayé", 1, "Rappel"))
        document: dict[str, Any] = {}
        with mock.patch.object(groceries, "UNPAID_SUBJECT", groceries.re.compile("impayé")):
            self.assertEqual(groceries.collect_hellofresh(box, document), 2)
        link = groceries.gmail_link(ADDRESS, "11", "22")
        self.assertEqual(
            _wire(document["impayes"]),
            _wire(
                [
                    {"date": "2026-11-20", "montant": 45.99, "lien": link},
                    {"date": "2026-11-21", "montant": 45.99, "lien": link},
                ]
            ),
        )


if __name__ == "__main__":
    unittest.main()
