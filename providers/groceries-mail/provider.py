"""The orders of food read in the mails of the shops: nothing is ordered, and no other mail is opened."""

import email.message
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from kit.contract import Context, ProviderError
from kit.mailbox import (
    WHOLE_MAIL,
    Mailbox,
    chosen_mailbox,
    header,
    imap_day,
    open_mailbox,
    page_of,
    received,
    visible_text,
)
from kit.shapes import GroceriesData, OrderMail
from kit.wording import counted

DEFAULT_DAYS = 90
MAILS_KEPT = 40  # per shop: beyond, the oldest are no use to know the habits
SUBJECT = "BODY.PEEK[HEADER.FIELDS (SUBJECT)]"


@dataclass(frozen=True, slots=True)
class Shop:
    """One that writes: the address its mails come from, and the subjects that speak of an order, not of an offer."""

    name: str
    sender: str
    subjects: re.Pattern[str]


SHOPS = (
    Shop("Carrefour", "services.carrefour.fr", re.compile("confirmation de votre commande", re.I)),
    Shop("HelloFresh", "hellofresh", re.compile("choisir vos recettes|impayée|paiement|facture", re.I)),
    Shop("PrepMyMeal", "prepmymeal", re.compile("confirm", re.I)),
    Shop("Uber Eats", "uber.com", re.compile("uber eats", re.I)),
)


def _orders(mailbox: Mailbox, shop: Shop, since: str) -> list[bytes]:
    """The numbers of the mails of a shop that speak of an order, the latest ones."""
    return [
        number
        for number in mailbox.search(f'(FROM "{shop.sender}" SINCE {since})')
        for message in mailbox.messages([number], SUBJECT)
        if shop.subjects.search(header(message, "Subject"))
    ][-MAILS_KEPT:]


def _order(context: Context, settings: dict[str, Any], message: email.message.Message) -> OrderMail | None:
    moment, ident = received(message, context.timezone), header(message, "Message-ID")
    if not moment:
        return None
    return OrderMail(
        sender=header(message, "From"),
        subject=header(message, "Subject"),
        received=moment.isoformat(),
        id=ident or moment.isoformat(),
        text=visible_text(message),
        link=page_of(settings, ident.strip("<>")),
    )


def _read(context: Context) -> dict[str, list[OrderMail]]:
    """What each shop sent."""
    settings = chosen_mailbox(context)
    since = imap_day(context.now.date() - timedelta(days=context.number("days", DEFAULT_DAYS)))
    with open_mailbox(settings, Mailbox) as mailbox:
        mailbox.open_everything()
        return {
            shop.name: [
                order
                for message in mailbox.messages(_orders(mailbox, shop, since), WHOLE_MAIL)
                if (order := _order(context, settings, message))
            ]
            for shop in SHOPS
        }


def collect(context: Context) -> GroceriesData:
    """The mails of the shops, oldest first."""
    mails = [mail for sent in _read(context).values() for mail in sent]
    return GroceriesData(sorted(mails, key=lambda mail: mail.received))


def test(context: Context) -> str:
    """Count the mails of each shop."""
    found = {name: len(mails) for name, mails in _read(context).items() if mails}
    if not found:
        names = ", ".join(shop.name for shop in SHOPS)
        raise ProviderError(f"la boîte s'ouvre, mais aucune commande n'y est ({names})")
    told = ", ".join(f"{name} {count}" for name, count in found.items())
    return f"{counted(sum(found.values()), 'mail de commande', 'mails de commande')} : {told}."
