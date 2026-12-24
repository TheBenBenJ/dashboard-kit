"""The unread mails of an IMAP inbox: headers only, and nothing is marked as read."""

import email.message
import urllib.parse
from datetime import timedelta
from pathlib import Path

from kit.contract import Context, Lead
from kit.desktop import mail_accounts
from kit.http import with_query
from kit.mailbox import header, imap_day, open_mailbox, received, sender
from kit.shapes import Mail, MailData
from kit.wording import counted

DEFAULT_DAYS = 7
MAILS_KEPT = 30
HEADERS = "BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)]"
GMAIL, GMAIL_PAGE = "imap.gmail.com", "https://mail.google.com/mail/"


def _link(context: Context, ident: str) -> str:
    """The page of one mail. Only Gmail opens one from its identifier."""
    if context.text("host") != GMAIL or not ident:
        return ""
    page = with_query(GMAIL_PAGE, authuser=context.text("user"))
    return f"{page}#search/{urllib.parse.quote(f'rfc822msgid:{ident}', safe='')}"


def _mail(context: Context, message: email.message.Message) -> Mail:
    name, address = sender(message)
    moment = received(message, context.timezone)
    return Mail(
        sender=name,
        subject=header(message, "Subject") or "Sans objet",
        received=moment.isoformat() if moment else "",
        address=address,
        link=_link(context, header(message, "Message-ID").strip("<>")),
    )


def collect(context: Context) -> MailData:
    """How many mails are unread, and the latest of them."""
    since = context.now.date() - timedelta(days=context.number("days", DEFAULT_DAYS))
    with open_mailbox(context.settings) as mailbox:
        mailbox.open_inbox()
        unread = mailbox.search(f"(UNSEEN SINCE {imap_day(since)})")
        mails = [_mail(context, message) for message in mailbox.messages(unread[-MAILS_KEPT:], HEADERS)]
    return MailData(len(unread), sorted(mails, key=lambda mail: mail.received, reverse=True))


def search(home: Path) -> list[Lead]:
    """The mailboxes the mail programs of the machine read."""
    return [Lead({"host": item.host, "user": item.user}, item.source, item.user) for item in mail_accounts(home)]


def test(context: Context) -> str:
    """Open the mailbox and count."""
    return f"Boîte ouverte : {counted(collect(context).unread, 'mail non lu', 'mails non lus')}."
