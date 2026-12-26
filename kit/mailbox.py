"""An IMAP mailbox opened for reading only, shared by the providers of mails, of a bank and of groceries.

`kit/filing.py` moves mails.
"""

from __future__ import annotations

import email
import email.header
import email.message
import email.utils
import html
import imaplib
import re
import urllib.parse
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import date, datetime
from typing import Any, TypeVar
from zoneinfo import ZoneInfo

from kit.contract import Context, ProviderError

IMAP_PORT = 993
TIMEOUT_SECONDS = 30
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WHOLE_MAIL = "BODY.PEEK[]"
GMAIL, GMAIL_PAGE = "imap.gmail.com", "https://mail.google.com/mail/"
ALL_MAIL_FOLDER = re.compile(r'\\All\b[^)]*\) (?:"[^"]*"|NIL) (.+)$')


def imap_day(day: date) -> str:
    """A day as IMAP writes it, whatever the language of the machine."""
    return f"{day.day:02d}-{MONTHS[day.month - 1]}-{day.year}"


class Mailbox:
    """The few reading commands the providers need. Nothing is ever marked as read."""

    def __init__(self, connection: imaplib.IMAP4) -> None:
        self._connection = connection

    def open_inbox(self) -> None:
        """Select the inbox."""
        self._select("INBOX")

    def open_everything(self) -> None:
        """Select the folder that holds every mail (Gmail names it in the account's language), else the inbox."""
        _, folders = self._connection.list()
        for folder in folders or []:
            name = ALL_MAIL_FOLDER.search(folder.decode("ascii", "replace")) if isinstance(folder, bytes) else None
            if name:
                self._select(name.group(1).strip())
                return
        self.open_inbox()

    def _select(self, folder: str) -> None:
        status, _ = self._connection.select(folder, readonly=True)
        if status != "OK":
            raise ProviderError("la boîte mail s'ouvre, mais pas son dossier de réception")

    def search(self, criterion: str) -> list[bytes]:
        """The numbers of the mails that match, oldest first."""
        status, found = self._connection.search(None, criterion)
        return found[0].split() if status == "OK" and found and found[0] else []

    def messages(self, numbers: list[bytes], part: str) -> Iterator[email.message.Message]:
        """The mails with these numbers; `part` is what to download, as IMAP writes it."""
        for number in numbers:
            status, fetched = self._connection.fetch(number.decode(), f"({part})")
            for piece in fetched if status == "OK" else []:
                if isinstance(piece, tuple):
                    yield email.message_from_bytes(piece[1])


def _sign_in(connection: imaplib.IMAP4, host: str, settings: dict[str, Any]) -> None:
    # Google shows its app passwords in groups of four letters; the spaces are not part of them.
    password = re.sub(r"\s", "", str(settings.get("password") or ""))
    user = str(settings.get("user") or "").strip()
    try:
        connection.login(user, password)
    except (imaplib.IMAP4.error, UnicodeEncodeError) as error:
        connection.shutdown()
        raise ProviderError(f"{host} refuse l'adresse ou le mot de passe (mot de passe d'application ?)") from error


Kind = TypeVar("Kind", bound=Mailbox)


@contextmanager
def open_mailbox(settings: dict[str, Any], kind: type[Kind]) -> Iterator[Kind]:
    """A signed-in mailbox from `host`, `user` and `password`, closed at the end; `kind` says what it can do."""
    host = str(settings.get("host") or "").strip()
    if not host:
        raise ProviderError("il manque l'adresse du serveur de mails")
    try:
        connection = imaplib.IMAP4_SSL(host, IMAP_PORT, timeout=TIMEOUT_SECONDS)
    except (OSError, imaplib.IMAP4.error) as error:
        raise ProviderError(f"{host} est injoignable") from error
    _sign_in(connection, host, settings)
    try:
        yield kind(connection)
    except (OSError, imaplib.IMAP4.error) as error:
        raise ProviderError(f"{host} a coupé la lecture") from error
    finally:
        with suppress(OSError, imaplib.IMAP4.error):
            connection.logout()


def chosen_mailbox(context: Context) -> dict[str, Any]:
    """The mailbox a provider reads: one already connected, else the one described in its own fields."""
    chosen = context.text("mailbox")
    if not chosen:
        return context.settings
    if chosen not in context.linked:
        raise ProviderError("la boîte mail choisie n'est plus branchée")
    return context.linked[chosen]


def page_of(settings: dict[str, Any], ident: str) -> str:
    """The page of one mail, from its `Message-ID`. Only Gmail opens one from it."""
    if str(settings.get("host") or "").strip() != GMAIL or not ident:
        return ""
    account = urllib.parse.urlencode({"authuser": str(settings.get("user") or "").strip()})
    return f"{GMAIL_PAGE}?{account}#search/{urllib.parse.quote(f'rfc822msgid:{ident}', safe='')}"


def visible_text(message: email.message.Message) -> str:
    """What one reads of a mail, on one line: its HTML without the tags, else its plain text."""
    kinds = {part.get_content_type(): part for part in reversed(list(message.walk()))}
    part = kinds.get("text/html") or kinds.get("text/plain")
    payload = part.get_payload(decode=True) if part else None
    if not part or not isinstance(payload, bytes):
        return ""
    raw = payload.decode(part.get_content_charset() or "utf-8", "replace")
    raw = re.sub(r"<(style|script).*?</\1>", " ", raw, flags=re.DOTALL | re.IGNORECASE)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def header(message: email.message.Message, name: str) -> str:
    """A header with its encoded words decoded, on one line."""
    return plain(str(message.get(name) or ""))


def plain(text: str) -> str:
    """A text whose encoded words are decoded, on one line."""
    parts = []
    for chunk, charset in email.header.decode_header(text):
        if isinstance(chunk, str):
            parts.append(chunk)
            continue
        try:
            parts.append(chunk.decode(charset or "utf-8", "replace"))
        except LookupError:  # a charset Python does not know
            parts.append(chunk.decode("latin-1"))
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def sender(message: email.message.Message) -> tuple[str, str]:
    """The sender's name, else the address, and the address."""
    name, address = email.utils.parseaddr(header(message, "From"))
    return name or address, address


def received(message: email.message.Message, zone: ZoneInfo) -> datetime | None:
    """When the mail was sent, None when its date is unreadable."""
    try:
        moment = email.utils.parsedate_to_datetime(str(message.get("Date") or ""))
    except (TypeError, ValueError):
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=ZoneInfo("UTC"))).astimezone(zone)
