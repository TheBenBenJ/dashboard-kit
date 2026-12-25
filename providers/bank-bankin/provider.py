"""Bank balances and operations read in the mails Bankin' sends: no access to the bank, no AI.

Two mails matter: the daily one gives the balances, the alerts give the operations. Bankin' lays them out as table
cells; the label, the amount, the date, the account and the category of an operation are neighbours.
"""

import email.message
import html
import re
from datetime import timedelta
from typing import Any

from kit.contract import Context, ProviderError
from kit.mailbox import Mailbox, header, imap_day, open_mailbox, received
from kit.shapes import Account, BankData, Transaction
from kit.wording import counted

DEFAULT_DAYS = 35
DAILY_SUBJECT = "Balance quotidienne"
ALERT_TITLE = "Alerte de transactions"
WHOLE_MAIL = "BODY.PEEK[]"
MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
# Used when the person names none: the banks Bankin' users have most often.
COMMON_BANKS = (
    "Crédit Mutuel de Bretagne",
    "Crédit Mutuel",
    "Crédit Agricole",
    "Caisse d'Épargne",
    "Banque Populaire",
    "Société Générale",
    "La Banque Postale",
    "BNP Paribas",
    "BoursoBank",
    "Boursorama",
    "Hello bank!",
    "Fortuneo",
    "Revolut",
    "Monabanq",
    "CIC",
    "LCL",
    "N26",
    "ING",
)
NUMBER = r"-?\d{1,3}(?: \d{3})*,\d{2}"
AMOUNT = re.compile(rf"^({NUMBER}) ?€$")
BALANCE = re.compile(rf"(.*?)\s*({NUMBER}) ?€$")
OPERATION_DAY = re.compile(r"^(?:Lun|Mar|Mer|Jeu|Ven|Sam|Dim)\. (\d{1,2}) (\w+) (\d{4})$")
DAY_LINE = re.compile(r"^(?:Lundi|Mardi|Mercredi|Jeudi|Vendredi|Samedi|Dimanche) \d+ \w+(?: \d{4})?", re.I)
BUTTON = "Consulter ce compte"
SPACES = re.compile("[\\s\u00a0\u202f\u2009]+")
PADDING = re.compile("[\u00ad\u034f\u200b-\u200f\u2060\ufeff]")  # invisible filling of the mail's preview


def cells(message: email.message.Message) -> list[str]:
    """The texts of a mail's HTML, one per table cell or paragraph."""
    for part in message.walk():
        if part.get_content_type() != "text/html":
            continue
        payload = part.get_payload(decode=True)
        raw = payload.decode(part.get_content_charset() or "utf-8", "replace") if isinstance(payload, bytes) else ""
        raw = re.sub(r"<!--.*?-->|<head\b.*?</head>|<(style|script)\b.*?</\1>", " ", raw, flags=re.S | re.I)
        raw = re.sub(r"<(?:td|tr|p|div|table|br|li|h\d)\b[^>]*>", "\x00", raw, flags=re.I)
        text = PADDING.sub("", html.unescape(re.sub(r"<[^>]+>", " ", raw)).replace("\u2212", "-"))
        return [cell for cell in (SPACES.sub(" ", piece).strip() for piece in text.split("\x00")) if cell]
    return []


def _number(text: str) -> float:
    return float(text.replace(" ", "").replace(",", "."))


def _kind(name: str) -> str:
    if re.match(r"(?:Cr[ée]dit|Pr[êe]t)\b", name, re.I):
        return "debt"
    return "savings" if re.search(r"livret|\bpel\b|\bcel\b|ldd|assurance|\bpea\b", name, re.I) else "current"


def _split_bank(label: str, banks: list[str]) -> tuple[str, str]:
    """The bank a label starts with (empty when it names none) and what remains."""
    for bank in banks:
        position = label.lower().find(bank.lower())
        if position >= 0:
            return bank, label[position + len(bank) :].strip(" -")
    return "", label


def read_balances(texts: list[str], banks: list[str]) -> list[Account]:
    """The accounts of a daily mail. A bank is written once, before its accounts."""
    known = sorted(banks, key=len, reverse=True)  # « Crédit Mutuel de Bretagne » before « Crédit Mutuel »
    accounts: list[Account] = []
    bank, waiting = "", ""
    for text in texts:
        text = DAY_LINE.sub("", text.replace(BUTTON, "").replace(DAILY_SUBJECT, "")).strip()
        amount = BALANCE.match(text)
        named, label = _split_bank(amount.group(1) if amount else text, known)
        if named:
            bank, waiting = named, ""
        if not amount:
            waiting = label or waiting
            continue
        name = (label or waiting).strip(" -")
        if name or bank:
            accounts.append(Account(bank, name or bank, _number(amount.group(2)), _kind(name)))
        waiting = ""
    return accounts


def read_transactions(texts: list[str], mail_id: str) -> list[Transaction]:
    """The operations of an alert."""
    found = []
    for index in range(1, len(texts) - 3):
        amount, day = AMOUNT.match(texts[index]), OPERATION_DAY.match(texts[index + 1])
        if not amount or not day or day.group(2).lower() not in MONTHS:
            continue
        month = MONTHS.index(day.group(2).lower()) + 1
        found.append(
            Transaction(
                id=f"{mail_id}-{index}",
                day=f"{day.group(3)}-{month:02d}-{int(day.group(1)):02d}",
                label=texts[index - 1].replace("...", "…"),
                amount=_number(amount.group(1)),
                account=texts[index + 2],
                category=texts[index + 3],
            )
        )
    return found


def _settings(context: Context) -> dict[str, Any]:
    """The mailbox to read: one already connected, else the one described here."""
    chosen = context.text("mailbox")
    if not chosen:
        return context.settings
    if chosen not in context.linked:
        raise ProviderError("la boîte mail choisie n'est plus branchée")
    return context.linked[chosen]


def _balances(context: Context, mailbox: Mailbox) -> tuple[list[Account], str]:
    """The accounts of the latest daily mail, and its day."""
    # The machine may have been off, or a mail unreadable: the most recent that can be read wins.
    since = imap_day(context.now.date() - timedelta(days=context.number("days", DEFAULT_DAYS)))
    numbers = mailbox.search(f'(FROM "bankin" SUBJECT "{DAILY_SUBJECT}" SINCE {since})')
    banks = [line.strip() for line in context.text("banks").splitlines() if line.strip()] or list(COMMON_BANKS)
    for message in mailbox.messages(numbers[::-1], WHOLE_MAIL):
        accounts, moment = read_balances(cells(message), banks), received(message, context.timezone)
        if accounts and moment:
            return accounts, moment.date().isoformat()
    return [], ""


def _transactions(context: Context, mailbox: Mailbox) -> list[Transaction]:
    since = imap_day(context.now.date() - timedelta(days=context.number("days", DEFAULT_DAYS)))
    numbers = mailbox.search(f'(FROM "bankin" SINCE {since} NOT SUBJECT "{DAILY_SUBJECT}")')
    found: list[Transaction] = []
    for message in mailbox.messages(numbers, WHOLE_MAIL):
        texts = cells(message)
        if ALERT_TITLE in " ".join(texts):
            found += read_transactions(texts, header(message, "Message-ID") or header(message, "Date"))
    return sorted(found, key=lambda operation: operation.day, reverse=True)


def collect(context: Context) -> BankData:
    """The latest balances and the operations of the period."""
    with open_mailbox(_settings(context), Mailbox) as mailbox:
        mailbox.open_everything()
        accounts, day = _balances(context, mailbox)
        transactions = _transactions(context, mailbox)
    if not accounts and not transactions:
        raise ProviderError("aucun mail de Bankin' trouvé : active les mails, puis attends le prochain")
    return BankData(accounts, transactions, day)


def test(context: Context) -> str:
    """Count what the mails gave."""
    data = collect(context)
    accounts = counted(len(data.accounts), "compte", "comptes")
    return f"Lu dans tes mails : {accounts}, {counted(len(data.transactions), 'opération', 'opérations')}."
