#!/usr/bin/env python3
"""Direct reading of Gmail (IMAP, read-only), without AI: classify recent mails by rules and write mails-direct.json.

Credentials in the secrets store (`python3 core/keychain_secrets.py set gmail`). Nothing is modified in the mailbox: no
mail is marked read, nothing is moved. Rules in routine-config.json -> gmail.regles; the fine extraction (amounts,
products) stays with the routine.

Bankin' mails are also read for the bank tab: the daily balances (banque-soldes.json), the transactions and the alerts
(banque-mouvements.json, a sliding window, and banque-historique.json, the accumulated history of the budget tracking).
The JSON keys (`mails`, `objet`, `categorie`, `solde`, `mouvements`...) and the printed line (shown by the refresh
journal) are a French contract and are not renamed.
"""

from __future__ import annotations

import datetime
import email
import email.header
import email.message
import email.utils
import html
import imaplib
import json
import re
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.given.accounts import given_balances, given_mails, given_movements  # noqa: E402
from collectors.shared.accounts import (  # noqa: E402
    ISO_DATE_CHARS,
    AccountBalance,
    BankAlert,
    BankTransaction,
    DirectMail,
    MovementWindow,
    keep_balances,
    keep_mails,
    keep_movements,
    known_balances,
    known_movements,
)
from collectors.shared.incident_log import report_incident  # noqa: E402
from core import gmail_imap  # noqa: E402
from core.given import given  # noqa: E402
from core.keychain_secrets import read_json_secret  # noqa: E402
from core.owner import owner  # noqa: E402
from core.paths import config_path, store_path  # noqa: E402

CONFIG = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
CFG = CONFIG.get("gmail", {})
IMAP_DATE = "%d-%b-%Y"
ALL_MAIL = '"[Gmail]/Tous les messages"'
EXTRACT_LENGTH = 400  # characters kept of a mail's text
DEFAULT_MAX_MAILS = 150
DEFAULT_MAX_EXTRACTS = 80  # extracts read per pass: each one is a full fetch
HISTORY_OVERLAP_DAYS = 3
DEFAULT_MOVEMENT_DAYS = 7
DEFAULT_LOOKBACK_DAYS = 3  # days of mail read when the config sets no `jours`
ACCOUNT_LABEL_MAX_CHARS = 40  # an account label from the mail is cut to this length
OVERDRAFT_SCAN_CHARS = 300  # the start of a mail's text searched for an overdraft warning
DEFAULT_BANKS = list(owner().banks.statements)
BANK_PREFIX = re.compile(rf"^({owner().banks.pattern})\s*")  # a bank at the start of an account name
# What reading a mail can raise: the IMAP protocol, the network, a malformed message or an unexpected shape.
MAIL_ERRORS = (imaplib.IMAP4.error, OSError, ValueError, TypeError, AttributeError, KeyError, IndexError)
DATE_ERRORS = (TypeError, ValueError, AttributeError, OverflowError)  # an unreadable Date header
AMOUNT = re.compile(r"^(-?\d{1,3}(?: \d{3})*,\d{2}) ?€$")
OPERATION_DATE = re.compile(r"^(?:Lun|Mar|Mer|Jeu|Ven|Sam|Dim)\. (\d{1,2}) (\w+) (\d{4})$")
OPERATION_DAY_GROUP, OPERATION_MONTH_GROUP, OPERATION_YEAR_GROUP = 1, 2, 3  # groups of OPERATION_DATE
# Cells of a Bankin' transaction around its amount: the label before it, then date, account and category after it.
LABEL_CELL_OFFSET = -1
DATE_CELL_OFFSET = 1
ACCOUNT_CELL_OFFSET = 2
CATEGORY_CELL_OFFSET = 3
MONTH_NAMES = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


def say(text: str) -> None:
    """Print one line of the collector's summary (the refresh journal shows it)."""
    sys.stdout.write(text + "\n")


def decode(text: str | None) -> str:
    """A header value with its RFC 2047 words decoded."""
    parts = []
    for chunk, charset in email.header.decode_header(text or ""):
        parts.append(chunk.decode(charset or "utf-8", "replace") if isinstance(chunk, bytes) else chunk)
    return " ".join(parts).strip()


def classify(sender: str, subject: str) -> dict[str, Any] | None:
    """The first rule of the settings whose keywords appear in the sender or the subject, else None."""
    text = (sender + " " + subject).lower()
    for rule in CFG.get("regles", []):
        if any(word.lower() in text for word in rule.get("contient", [])):
            return rule
    return None


def mail_text(msg: email.message.Message) -> str:
    """The readable text of a mail (HTML preferred), tags and invisible padding removed, spaces non-breaking -> ¦."""
    raw = None
    for part in msg.walk():
        if part.get_content_type() in ("text/html", "text/plain"):
            payload = part.get_payload(decode=True)
            if isinstance(payload, bytes) and payload:
                raw = payload.decode(part.get_content_charset() or "utf-8", "replace")
                if part.get_content_type() == "text/html":
                    break
    if not raw:
        return ""
    raw = re.sub(r"<!--.*?-->|<head\b.*?</head>", " ", raw, flags=re.S | re.I)  # Outlook comments, duplicate title
    raw = re.sub(r"<(style|script).*?</\1>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = re.sub(r"&nbsp;|&#160;", "¦", raw)  # Bankin' separates the label from the amount by a non-breaking space
    raw = re.sub("[­͏​-‏⁠﻿]", "", html.unescape(raw))  # invisible padding (preheader)
    return re.sub(r"\s+", " ", raw.replace("\xa0", "¦")).strip()


def _amount(text: str) -> float:
    return float(text.replace(" ", "").replace(",", "."))


def parse_balances(text: str, banks: list[str]) -> list[dict[str, Any]]:
    """ "Banque Compte Chèques 1 243,57 € Livret 41,90 € ..." -> [{banque, compte, ...}]."""
    accounts, bank = [], ""
    text = text.split("Balance quotidienne", 1)[-1]
    text = text.replace(" ", " ")
    for found in re.finditer(r"(.+?)¦\s*(-?\d{1,3}(?: \d{3})*,\d{2})\s*¦?\s*€", text):
        label = found.group(1)
        for name in banks:
            i = label.find(name)
            if i >= 0:
                bank, label = name, label[i + len(name) :]
        label = re.sub(
            r"(Consulter ce compte|^\s*(Lundi|Mardi|Mercredi|Jeudi|Vendredi|Samedi|Dimanche) \d+ \w+)", " ", label
        ).strip(" -¦")
        label = re.sub(r"\s+", " ", label).strip()
        if not label or not bank:
            continue
        if re.match(r"(Cr[ée]dit|Pr[eê]t)", label, re.I):
            kind = "dette"
        elif re.search(r"livret|pel|ldd|assurance", label, re.I):
            kind = "epargne"
        else:
            kind = "courant"
        accounts.append(
            AccountBalance(
                bank=bank, account=label[:ACCOUNT_LABEL_MAX_CHARS], balance=_amount(found.group(2)), kind=kind
            ).to_dict()
        )
    return accounts


def _mail_day(msg: email.message.Message) -> str | None:
    """The local ISO day of a mail's Date header, None when unreadable."""
    try:
        return email.utils.parsedate_to_datetime(msg.get("Date", "")).astimezone().date().isoformat()
    except DATE_ERRORS:
        return None


def read_balance_history(m: imaplib.IMAP4_SSL) -> tuple[int, int]:
    """History of Bankin's daily balances: whole import the first time, then the last days -> banque-soldes.json."""
    known = known_balances()
    banks = CONFIG.get("banque", {}).get("banques_bankin", DEFAULT_BANKS)
    criterion = '(FROM "bankin" SUBJECT "Balance quotidienne")'
    if known:
        since = datetime.date.fromisoformat(max(known)) - datetime.timedelta(days=HISTORY_OVERLAP_DAYS)
        criterion = f'(FROM "bankin" SUBJECT "Balance quotidienne" SINCE "{since.strftime(IMAP_DATE)}")'
    _, data = m.search(None, criterion)
    read: dict[str, list[dict[str, Any]]] = {}
    for ident in data[0].split():
        status, fetched = m.fetch(ident, "(BODY.PEEK[])")
        if status != "OK" or not fetched or not isinstance(fetched[0], tuple):
            continue
        msg = email.message_from_bytes(fetched[0][1])
        day = _mail_day(msg)
        accounts = parse_balances(mail_text(msg), banks) if day else []
        if day and accounts:
            read[day] = accounts
    return keep_balances(read, datetime.datetime.now())


def html_cells(msg: email.message.Message) -> list[str]:
    """The mail's HTML cut into cells (one per td, tr, p, div, br): Bankin' puts label, amount, date, account and
    category in neighbouring boxes."""
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            payload = part.get_payload(decode=True)
            raw = (payload if isinstance(payload, bytes) else b"").decode(
                part.get_content_charset() or "utf-8", "replace"
            )
            raw = re.sub(r"<!--.*?-->|<head\b.*?</head>", " ", raw, flags=re.S | re.I)
            raw = re.sub(r"<(style|script).*?</\1>", " ", raw, flags=re.S | re.I)
            raw = re.sub(r"<(td|tr|p|div|table|br|li|h\d)\b[^>]*>", "§", raw, flags=re.I)
            raw = re.sub(r"<[^>]+>", " ", raw)
            raw = html.unescape(raw).replace("\xa0", " ").replace(" ", " ")
            return [c for c in (re.sub(r"\s+", " ", x).strip() for x in raw.split("§")) if c and c != "¦"]
    return []


class _BankLookup(dict):
    """Account -> bank: "Compte Courant" in an alert, "FR Compte Courant" in the balance statement."""

    def __init__(self, accounts: dict[str, str]) -> None:
        super().__init__()
        self.accounts = accounts

    def get(  # type: ignore[override]  # narrower than dict.get on purpose
        self, name: str, default: str | None = None
    ) -> str | None:
        """Return the bank of an account, matching a suffix or a substring of the known names."""
        return self.accounts.get(name) or next(
            (b for c, b in self.accounts.items() if name and (c.endswith(name) or name in c)), default
        )


def _known_accounts() -> dict[str, str]:
    """{account: bank} from the latest balance statement saved, {} when there is none."""
    try:
        days = known_balances()
        return {c["compte"]: c["banque"] for c in days[max(days)]} if days else {}
    except (OSError, ValueError):
        return {}


def _window_start(history: dict[str, Any], tracked_since: str | None, days: int) -> datetime.date:
    """First day to read: the sliding window, extended back to the last archived mail (3 days of margin) or to the
    start of the tracking, so a Mac switched off for a week leaves no gap."""
    start = datetime.date.today() - datetime.timedelta(days=days)
    if not tracked_since:
        return start
    last = max((x["recu"][:ISO_DATE_CHARS] for x in history["mouvements"].values()), default=None)
    one_day_before = datetime.date.fromisoformat(tracked_since) - datetime.timedelta(days=1)
    resume = (
        datetime.date.fromisoformat(last) - datetime.timedelta(days=HISTORY_OVERLAP_DAYS) if last else one_day_before
    )
    return min(start, max(resume, one_day_before))


def _transactions(cells: list[str], context: dict[str, Any]) -> list[dict[str, Any]]:
    """The operations of a "transactions" alert: label, amount, date, account, category in neighbouring cells."""
    found = []
    for k, cell in enumerate(cells):
        amount = AMOUNT.match(cell)
        if not amount or k == 0 or k + CATEGORY_CELL_OFFSET >= len(cells):
            continue
        date = OPERATION_DATE.match(cells[k + DATE_CELL_OFFSET])
        if not date or date.group(OPERATION_MONTH_GROUP).lower() not in MONTH_NAMES:
            continue
        account = cells[k + ACCOUNT_CELL_OFFSET]
        month = MONTH_NAMES.index(date.group(OPERATION_MONTH_GROUP).lower()) + 1
        found.append(
            BankTransaction(
                movement_id=f"{context['message_id']}-{k}",
                received=context["received"],
                date=f"{date.group(OPERATION_YEAR_GROUP)}-{month:02d}-{int(date.group(OPERATION_DAY_GROUP)):02d}",
                label=cells[k + LABEL_CELL_OFFSET].replace("...", "…"),
                amount=_amount(amount.group(1)),
                account=account,
                bank=context["banks"].get(account),
                category=cells[k + CATEGORY_CELL_OFFSET],
                link=context["link"],
            ).to_dict()
        )
    return found


def _balance_alerts(cells: list[str], context: dict[str, Any]) -> list[dict[str, Any]]:
    """The balance lines of an "Alerte de balances" mail."""
    found = []
    for k, cell in enumerate(cells):
        amount = AMOUNT.match(cell)
        if amount and k:
            account = BANK_PREFIX.sub("", cells[k - 1]).strip()
            found.append(
                BankAlert(
                    received=context["received"],
                    kind="solde",
                    account=account,
                    bank=context["banks"].get(account),
                    balance=_amount(amount.group(1)),
                    link=context["link"],
                ).to_dict()
            )
    return found


def _overdraft_alert(text: str, context: dict[str, Any]) -> list[dict[str, Any]]:
    """The overdraft warning of a "Bouclier" mail, [] when the sentence is not found."""
    found = re.search(r"presque atteinte\W*(.+?) : (-?\d{1,3}(?: \d{3})*,\d{2}) ?€", text)
    if not found:
        return []
    account = found.group(1).strip()
    return [
        BankAlert(
            received=context["received"],
            kind="decouvert",
            account=account,
            bank=context["banks"].get(account),
            balance=_amount(found.group(2)),
            link=context["link"],
        ).to_dict()
    ]


def _bankin_events(
    m: imaplib.IMAP4_SSL, since: datetime.date, banks: _BankLookup
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The transactions and the alerts of the Bankin' mails since `since`."""
    movements, alerts = [], []
    _, data = m.search(None, f'(FROM "bankin" SINCE "{since.strftime(IMAP_DATE)}")')
    for ident in data[0].split():
        status, fetched = m.fetch(ident, "(X-GM-THRID X-GM-MSGID BODY.PEEK[])")
        if status != "OK" or not fetched or not isinstance(fetched[0], tuple):
            continue
        meta = fetched[0][0].decode("utf-8", "replace")
        thread, message_id = re.search(r"X-GM-THRID (\d+)", meta), re.search(r"X-GM-MSGID (\d+)", meta)
        msg = email.message_from_bytes(fetched[0][1])
        subject = decode(msg.get("Subject", ""))
        try:
            received = email.utils.parsedate_to_datetime(msg.get("Date", "")).astimezone().isoformat(timespec="minutes")
        except DATE_ERRORS:
            continue
        context = {
            "received": received,
            "message_id": message_id.group(1) if message_id else ident.decode(),
            "link": f"https://mail.google.com/mail/u/0/#all/{int(thread.group(1)):x}" if thread else None,
            "banks": banks,
        }
        cells = html_cells(msg)
        text = " ".join(cells)
        if "Alerte de transactions" in text:
            movements += _transactions(cells, context)
        elif "Alerte de balances" in text:
            alerts += _balance_alerts(cells, context)
        elif re.search(r"d[ée]couvert", subject + " " + text[:OVERDRAFT_SCAN_CHARS], re.I):
            alerts += _overdraft_alert(text, context)
    return movements, alerts


def read_bankin_movements(m: imaplib.IMAP4_SSL) -> tuple[int, int]:
    """Operations and alerts sent by Bankin' ("Notification transactions", "Bouclier" overdraft) over
    `banque.jours_mouvements` days, read without AI in the HTML's cells -> banque-mouvements.json (sliding window, for
    the day's alerts), and accumulated since finances.budget.suivi.depuis in banque-historique.json (budget tracking:
    nothing is ever removed from it)."""
    window = _movement_window()
    history = known_movements()
    since = _window_start(history, window.tracked_since, window.days)
    movements, alerts = _bankin_events(m, since, _BankLookup(_known_accounts()))
    return keep_movements(movements, alerts, history, window)


def _movement_window() -> MovementWindow:
    """What the settings keep of the operations; without a first day, nothing goes to the history."""
    tracked_since = CONFIG.get("finances", {}).get("budget", {}).get("suivi", {}).get("depuis")
    return MovementWindow(
        days=CONFIG.get("banque", {}).get("jours_mouvements", DEFAULT_MOVEMENT_DAYS),
        tracked_since=tracked_since or None,
        now=datetime.datetime.now(),
    )


def _open_mailbox(identity: dict[str, Any]) -> imaplib.IMAP4_SSL:
    """Connect and select "All Mail" (the inbox when that folder cannot be selected), read-only."""
    m = gmail_imap.connect(identity)
    if m.select(ALL_MAIL, readonly=True)[0] != "OK":
        m.select("INBOX", readonly=True)
    return m


def _mail_extract(
    m: imaplib.IMAP4_SSL, ident: bytes, key: str, cache: dict[str, str], extracted: list[int]
) -> str | None:
    """The first EXTRACT_LENGTH characters of a mail's text, read once and kept in the cache (full fetch)."""
    try:
        status, body = m.fetch(ident, "(BODY.PEEK[])")  # type: ignore[arg-type]  # typeshed says str; imaplib accepts the bytes id it listed
        if status == "OK" and body and isinstance(body[0], tuple):
            extract = re.sub(r"\s+", " ", mail_text(email.message_from_bytes(body[0][1])).replace("¦", " ")).strip()
            cache[key] = extract[:EXTRACT_LENGTH]
            extracted[0] += 1
            return cache[key]
    except MAIL_ERRORS as error:
        report_incident("gmail", "mail text fetch", error)
        return None
    return None


def _mail_entry(
    m: imaplib.IMAP4_SSL, ident: bytes, cache: dict[str, str], seen: set[str], extracted: list[int]
) -> dict[str, Any] | None:
    """One mail of mails-direct.json from its headers (None when the fetch gives nothing)."""
    status, fetched = m.fetch(
        ident,  # type: ignore[arg-type]  # typeshed says str; imaplib accepts the bytes id it listed
        "(X-GM-THRID X-GM-MSGID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])",
    )
    if status != "OK" or not fetched or not fetched[0]:
        return None
    header = fetched[0][1] if isinstance(fetched[0], tuple) else b""
    meta = fetched[0][0].decode("utf-8", "replace") if isinstance(fetched[0], tuple) else ""
    thread = re.search(r"X-GM-THRID (\d+)", meta)
    msg = email.message_from_bytes(header)
    name, address = email.utils.parseaddr(decode(msg.get("From", "")))
    try:
        when = email.utils.parsedate_to_datetime(msg.get("Date", "")).astimezone().isoformat(timespec="minutes")
    except DATE_ERRORS:
        when = ""
    subject = decode(msg.get("Subject", ""))
    rule = classify(f"{name} {address}", subject)
    message_id = re.search(r"X-GM-MSGID (\d+)", meta)
    key = message_id.group(1) if message_id else None
    extract = cache.get(key) if key else None
    if key:
        seen.add(key)
    if key and extract is None and extracted[0] < CFG.get("extraits_max", DEFAULT_MAX_EXTRACTS):
        extract = _mail_extract(m, ident, key, cache, extracted)
    return DirectMail(
        sender=name or address,
        address=address,
        subject=subject,
        when=when,
        category=rule["categorie"] if rule else None,
        action=rule.get("action") if rule else None,
        extract=extract or "",
        link=f"https://mail.google.com/mail/u/0/#all/{int(thread.group(1)):x}" if thread else None,
    ).to_dict()


def _bankin_summary(m: imaplib.IMAP4_SSL) -> str:
    """Read the Bankin' balances and movements; what each did (or why it failed) as a fragment of the printed line."""
    try:
        added, days = read_balance_history(m)
        summary = f", soldes Bankin' : {added} nouveau(x), {days} jours d'historique"
    except MAIL_ERRORS as error:
        summary = f", soldes Bankin' : échec {type(error).__name__} {error}"
    try:
        moved, alerted = read_bankin_movements(m)
        summary += f", mouvements Bankin' : {moved}, alertes : {alerted}"
    except MAIL_ERRORS as error:
        summary += f", mouvements Bankin' : échec {type(error).__name__} {error}"
    return summary


def _keep_given_bank(data: dict[str, Any]) -> str:
    """The balances and operations another program read; all of them count, however far the bank goes back."""
    window = _movement_window()
    keep_balances(given_balances(data, window.now.date()), window.now)
    since_ever = replace(window, tracked_since=window.tracked_since or "")
    moved, _ = keep_movements(given_movements(data), [], known_movements(), since_ever)
    return f"banque : {len(data.get('accounts', []))} compte(s), {moved} mouvement(s) récent(s)"


def _keep_given_mails(data: dict[str, Any]) -> str:
    """The mails another program read, sorted by the same rules."""
    mails = given_mails(data, classify)
    keep_mails(mails, CFG.get("jours", DEFAULT_LOOKBACK_DAYS), datetime.datetime.now(), is_given=True)
    return f"mails : {len(mails)} reçu(s) d'un service branché, {sum(1 for x in mails if x['categorie'])} classés"


def main() -> int:
    """One pass: what a plugged service gives, else the Gmail account."""
    bank, mails = given("bank"), given("mail")
    if bank is not None:
        say(_keep_given_bank(bank))
    if mails is not None:
        say(_keep_given_mails(mails))
        return 0
    return read_gmail(has_bank=bank is not None)


def read_gmail(*, has_bank: bool) -> int:
    """Classify the recent mails, keep their extracts, read Bankin' (unless `has_bank`), write mails-direct.json."""
    identity = read_json_secret("gmail")
    if not identity:
        say("gmail non configuré (python3 secrets_trousseau.py set gmail)")
        return 0
    days = CFG.get("jours", DEFAULT_LOOKBACK_DAYS)
    since = (datetime.date.today() - datetime.timedelta(days=days)).strftime(IMAP_DATE)
    m = _open_mailbox(identity)
    _, data = m.search(None, f'(SINCE "{since}")')
    ids = data[0].split()[-CFG.get("maximum", DEFAULT_MAX_MAILS) :]
    # Extract of each mail's text, read once (cache by Gmail id): the routine judges on this local reading.
    cache_path = store_path("mails-extraits.json", ensure=True)
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    seen: set[str] = set()
    extracted = [0]
    mails: list[dict[str, Any]] = []
    for ident in ids:
        entry = _mail_entry(m, ident, cache, seen, extracted)
        if entry is not None:
            mails.append(entry)
    bankin = "" if has_bank else _bankin_summary(m)
    m.logout()
    cache_path.write_text(
        json.dumps({k: v for k, v in cache.items() if k in seen}, ensure_ascii=False), encoding="utf-8"
    )
    keep_mails(mails, days, datetime.datetime.now())
    classified = sum(1 for x in mails if x["categorie"])
    say(
        f"gmail : {len(mails)} mail(s) sur {days} jours, {classified} classés, {extracted[0]} extrait(s) lu(s)" + bankin
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # noqa: BLE001  # the script's last line of defence: one line for the journal, exit 1
        say(f"gmail : échec {type(error).__name__} {error}")
        sys.exit(1)
