"""The unread mails of an IMAP inbox: headers only, nothing is marked as read. A chore may file those of the inbox."""

import email
import email.message
import hashlib
import json
import urllib.parse
from datetime import timedelta
from pathlib import Path

from kit.attachments import AttachmentMailbox
from kit.contract import Context, Lead
from kit.desktop import mail_accounts
from kit.filing import FilingMailbox
from kit.http import with_query
from kit.mailbox import Mailbox, header, imap_day, open_mailbox, received, sender
from kit.shapes import Attachment, Letter, Mail, MailData
from kit.wording import counted

DEFAULT_DAYS = 7
MAILS_KEPT = 30
HABITS_READ = 300  # mails of each folder, the last ones: they say who writes about what
READ, STARRED = "\\Seen", "\\Flagged"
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
    with open_mailbox(context.settings, Mailbox) as mailbox:
        mailbox.open_inbox()
        unread = mailbox.search(f"(UNSEEN SINCE {imap_day(since)})")
        mails = [_mail(context, message) for message in mailbox.messages(unread[-MAILS_KEPT:], HEADERS)]
    return MailData(len(unread), sorted(mails, key=lambda mail: mail.received, reverse=True))


def _mark(message: email.message.Message) -> str:
    """What tells a mail from the others wherever it is, without saying anything of it."""
    said = header(message, "Message-ID") or "".join(header(message, name) for name in ("Date", "From", "Subject"))
    return hashlib.sha256(said.encode()).hexdigest()[:16]


def inbox(context: Context, days: int) -> list[Letter]:
    """The mails of the inbox received these last days, the oldest first."""
    found = []
    with open_mailbox(context.settings, FilingMailbox) as mailbox:
        for ident, item in mailbox.arrived(context.now.date() - timedelta(days=days), HEADERS):
            message = email.message_from_bytes(item.headers)
            mail = _mail(context, message)
            is_read, is_starred = READ in item.flags, STARRED in item.flags
            found.append(
                Letter(
                    ident, _mark(message), mail.sender, mail.address, mail.subject, mail.received, is_read, is_starred
                )
            )
    return found


def filed_senders(context: Context, folders: list[str]) -> dict[str, str]:
    """The folder where the last mail of each address was put, among those named."""
    latest: dict[str, tuple[str, str]] = {}
    with open_mailbox(context.settings, FilingMailbox) as mailbox:
        for folder in folders:
            for item in mailbox.latest_in(folder, HABITS_READ, HEADERS):
                mail = _mail(context, email.message_from_bytes(item.headers))
                address = mail.address.lower()
                latest[address] = max(latest.get(address, ("", "")), (mail.received, folder))
    return {address: folder for address, (_, folder) in latest.items() if address}


def file_mails(context: Context, folder: str, idents: list[str]) -> None:
    """Move mails of the inbox to a folder, which is created when it is missing."""
    with open_mailbox(context.settings, FilingMailbox) as mailbox:
        mailbox.move(idents, folder)


def attached(context: Context, days: int) -> list[Attachment]:
    """The files attached to the mails received these last days, the oldest first; none of those the person sent."""
    found = []
    with open_mailbox(context.settings, AttachmentMailbox) as mailbox:
        for item in mailbox.attached(context.now.date() - timedelta(days=days), HEADERS):
            message = email.message_from_bytes(item.headers)
            mail = _mail(context, message)
            if mail.address.lower() == context.text("user").lower():
                continue
            for part in item.files:
                ident = json.dumps([item.folder, item.stamp, item.uid, part.number, part.encoding])
                mark = f"{_mark(message)}-{part.number}"
                found.append(
                    Attachment(
                        ident, mark, part.name, part.size, mail.sender, mail.subject, mail.received, part.is_shown
                    )
                )
    return sorted(found, key=lambda one: one.received)


def attachment(context: Context, ident: str) -> bytes:
    """The content of a file attached to a mail; empty when it cannot be read."""
    folder, stamp, uid, number, encoding = json.loads(ident)
    with open_mailbox(context.settings, AttachmentMailbox) as mailbox:
        return mailbox.content((folder, stamp, uid), number, encoding)


def search(home: Path) -> list[Lead]:
    """The mailboxes the mail programs of the machine read."""
    return [Lead({"host": item.host, "user": item.user}, item.source, item.user) for item in mail_accounts(home)]


def test(context: Context) -> str:
    """Open the mailbox and count."""
    return f"Boîte ouverte : {counted(collect(context).unread, 'mail non lu', 'mails non lus')}."
