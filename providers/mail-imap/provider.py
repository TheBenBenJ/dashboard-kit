"""The unread mails of an IMAP inbox: headers only, and nothing is marked as read."""

from datetime import timedelta
from pathlib import Path

from kit.contract import Context, Lead
from kit.desktop import mail_accounts
from kit.mailbox import header, imap_day, open_mailbox, received, sender_name
from kit.shapes import Mail, MailData

DEFAULT_DAYS = 7
MAILS_KEPT = 30
HEADERS = "BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)]"


def collect(context: Context) -> MailData:
    """How many mails are unread, and the latest of them."""
    since = context.now.date() - timedelta(days=context.number("days", DEFAULT_DAYS))
    mails = []
    with open_mailbox(context.settings) as mailbox:
        mailbox.open_inbox()
        unread = mailbox.search(f"(UNSEEN SINCE {imap_day(since)})")
        for message in mailbox.messages(unread[-MAILS_KEPT:], HEADERS):
            moment = received(message, context.timezone)
            subject = header(message, "Subject") or "Sans objet"
            mails.append(Mail(sender_name(message), subject, moment.isoformat() if moment else ""))
    return MailData(len(unread), sorted(mails, key=lambda mail: mail.received, reverse=True))


def search(home: Path) -> list[Lead]:
    """The mailboxes the mail programs of the machine read."""
    return [Lead({"host": item.host, "user": item.user}, item.source, item.user) for item in mail_accounts(home)]


def test(context: Context) -> str:
    """Open the mailbox and count."""
    return f"Boîte ouverte : {collect(context).unread} mails non lus."
