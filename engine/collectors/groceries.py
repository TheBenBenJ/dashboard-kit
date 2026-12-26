#!/usr/bin/env python3
"""Groceries without AI: reads the Carrefour Drive, PrepMyMeal, HelloFresh and Uber Eats orders in Gmail (IMAP,
read-only), or among the mails the program around this one has read (`core/given.py`).

Completes courses-carrefour.json and courses-suivi.json in the format the routine used to write (no
duplicate, existing entries kept).

Only the mails not yet known are read in full. Started by refresh.py every 30 minutes. Prints one summary line, which
the refresh journal shows; a failure prints `courses : échec ...` and exits 1.
"""

from __future__ import annotations

import datetime
import email
import email.header
import email.message
import email.utils
import hashlib
import html
import imaplib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import gmail_imap  # noqa: E402
from core.given import GROCERIES, given  # noqa: E402
from core.keychain_secrets import read_json_secret  # noqa: E402
from core.paths import store_path  # noqa: E402

ALL_MAIL = '"[Gmail]/Tous les messages"'
SOURCE_ERRORS = (imaplib.IMAP4.error, OSError, ValueError, LookupError, TypeError, AttributeError, RuntimeError)
CARREFOUR_LOOKBACK_DAYS = 21
FOLLOW_UP_LOOKBACK_DAYS = 30
MESSAGE_NUMBER_BYTES = 8  # the size of the identifiers Gmail gives
MAX_REMEMBERED_MAILS = 500  # Uber Eats mails already read, kept in courses-suivi.json
# A mail's month more than this many months away from the reference date is read as the other year's.
MONTHS_AROUND_REFERENCE = 6
ERROR_TEXT_MAX_CHARS = 160  # error text kept in a log line
SOURCE_TAG = "collectors/groceries.py"
MONTHS = {
    "janv": 1,
    "jan": 1,
    "févr": 2,
    "fév": 2,
    "fevr": 2,
    "mars": 3,
    "mar": 3,
    "avr": 4,
    "mai": 5,
    "juin": 6,
    "juil": 7,
    "août": 8,
    "aout": 8,
    "sept": 9,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "déc": 12,
    "dec": 12,
}
SLOT = re.compile(
    r"((?:Retrait|Livraison)[^.]{0,60}?)\s+(Lun|Mar|Mer|Jeu|Ven|Sam|Dim)\.\s+(\d{1,2})\s+([a-zéû]+)\.?\s+"
    r"(\d{1,2})h(\d{2})\s*-\s*(\d{1,2})h(\d{2})"
)
# Groups of SLOT: mode label, weekday, day, month, then the slot's start and end as hour and minute.
SLOT_MODE, SLOT_WEEKDAY, SLOT_DAY, SLOT_MONTH = 1, 2, 3, 4
SLOT_START_HOUR, SLOT_START_MINUTE, SLOT_END_HOUR, SLOT_END_MINUTE = 5, 6, 7, 8
STORE_LINE = re.compile(r"Annuler ma commande\s+(Carrefour .+?)\s+Voir l'itinéraire")
STORE_AND_ADDRESS = re.compile(
    r"(Carrefour .+?)\s+((?:Route|Rue|Avenue|Av\.?|Boulevard|Bd|Chemin|Allée|Place|Quai|Zac|ZAC|Za|ZA|ZI|Zi|Centre"
    r"|Rond[- ]point|Lieu[- ]dit|\d+)\b.*)$"
)
PRODUCT_ROW = re.compile(r"\s*(.{2,140}?) (\d{1,3}) (\d+,\d{2}) ?€ (-?\d+,\d{2}) ?€")
TABLE_FOOTER = re.compile(r"\b(total|sous-total|montant|frais|tva|cagnotte|remise|vignettes)\b", re.I)
UNPAID_SUBJECT = re.compile(r"impayée|paiement .{0,20}a échoué|régler votre facture")
PRODUCT_NAME, PRODUCT_QUANTITY, PRODUCT_UNIT_PRICE = 1, 2, 3  # groups of PRODUCT_ROW
SHORT_MONTH_CHARS, LONG_MONTH_CHARS = 3, 4  # MONTHS knows "oct" and "juil", "sept", "févr"
DOTTED_DAY, DOTTED_MONTH, DOTTED_YEAR = 1, 2, 3  # groups of a PrepMyMeal delivery date, dd.mm.yyyy
# Groups of the moment heading an Uber Eats receipt: "24 oct. 2026 19:05".
RECEIPT_DAY, RECEIPT_MONTH, RECEIPT_HOUR, RECEIPT_MINUTE = 1, 2, 4, 5


@dataclass(slots=True)
class MailHeader:
    """What the header fetch tells about a mail; `number` is what its mailbox needs to read its body."""

    number: bytes
    subject: str
    when: datetime.datetime
    thread_id: str | None
    message_id: str | None


class OrdersMailbox(Protocol):
    """Where the mails of the shops are read."""

    def headers(self, sender: str, days: int, *, subject: str = "") -> list[MailHeader]:
        """The mails of a sender from the last `days` days."""

    def body(self, header: MailHeader) -> str:
        """The visible text of a mail."""

    def link(self, header: MailHeader, *, message: bool = False) -> str:
        """What opens its thread, or that `message` alone; empty when nothing does."""

    def close(self) -> None:
        """Leave the mailbox."""


@dataclass(slots=True)
class Product:
    """One line of a grocery order: name, quantity and unit price (None when the mail has none)."""

    name: str
    quantity: int
    unit_price: float | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys read by the front."""
        return {"nom": self.name, "qte": self.quantity, "pu": self.unit_price}


@dataclass(slots=True)
class CarrefourOrder:
    """A Drive order confirmation; `to_dict` writes the wire keys of courses-carrefour.json."""

    number: str
    ordered_at: str
    pickup_date: str | None
    displayed_day: str | None
    slot: str | None
    store: str | None
    mode: str | None
    mode_label: str | None
    address: str | None
    total: float | None
    link: str
    message_id: str | None
    products: list[Product]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys read by the front."""
        return {
            "numero": self.number,
            "commande_le": self.ordered_at,
            "retrait": self.pickup_date,
            "jour_affiche": self.displayed_day,
            "creneau": self.slot,
            "magasin": self.store,
            "mode": self.mode,
            "mode_libelle": self.mode_label,
            "adresse": self.address,
            "total": self.total,
            "lien": self.link,
            "message_id": self.message_id,
            "produits": [product.to_dict() for product in self.products],
            "source": SOURCE_TAG,
        }


@dataclass(slots=True)
class PrepMyMealOrder:
    """A PrepMyMeal order confirmation."""

    number: str
    ordered_at: str
    delivery: str | None
    total: float | None
    link: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "numero": self.number,
            "commande_le": self.ordered_at,
            "livraison": self.delivery,
            "total": self.total,
            "lien": self.link,
        }


@dataclass(slots=True)
class UnpaidReminder:
    """A HelloFresh unpaid-invoice reminder."""

    date: str
    amount: float | None
    link: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "date": self.date,
            "montant": self.amount,
            "lien": self.link,
        }


@dataclass(slots=True)
class FollowUpCounts:
    """New entries found per source in one pass; they feed the summary line."""

    prepmymeal: int = 0
    hellofresh: int = 0
    ubereats: int = 0

    def any(self) -> bool:
        """Whether any source brought items."""
        return bool(self.prepmymeal or self.hellofresh or self.ubereats)


def emit(line: str) -> None:
    """Write the summary line that refresh.py shows in the journal."""
    sys.stdout.write(line + "\n")


def decode_header(raw: str | None) -> str:
    """A possibly RFC 2047 encoded header as plain text."""
    parts = []
    for chunk, charset in email.header.decode_header(raw or ""):
        parts.append(chunk.decode(charset or "utf-8", "replace") if isinstance(chunk, bytes) else chunk)
    return " ".join(parts).strip()


def mail_text(message: email.message.Message) -> str:
    """The visible text of a mail: its HTML part when there is one (else the plain part), tags and blanks removed."""
    raw = None
    for part in message.walk():
        if part.get_content_type() in ("text/html", "text/plain"):
            payload = part.get_payload(decode=True)
            if isinstance(payload, bytes) and payload:
                raw = payload.decode(part.get_content_charset() or "utf-8", "replace")
                if part.get_content_type() == "text/html":
                    break
    if not raw:
        return ""
    raw = re.sub(r"<(style|script).*?</\1>", " ", raw, flags=re.S | re.I)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw).replace("\xa0", " ")).strip()


def parse_amount(text: str | None) -> float | None:
    """`1 234,56` -> 1234.56; None for no text."""
    return float(text.replace(" ", "").replace(",", ".")) if text else None


def gmail_link(address: str, thread_id: str | None, message_id: str | None = None) -> str:
    """Link opening a thread (or one message of it) in Gmail for the account `address`."""
    return f"https://mail.google.com/mail/?authuser={address}#all/thread-f:{thread_id}" + (
        f"|msg-f:{message_id}" if message_id else ""
    )


def date_in_year(day: str, month_text: str, reference: datetime.date) -> datetime.date | None:
    """`24 oct.` of a mail of the same day -> 2026-10-24; a January date read in December is next year's."""
    month = MONTHS.get(month_text.lower().rstrip(".")[:LONG_MONTH_CHARS]) or MONTHS.get(
        month_text.lower().rstrip(".")[:SHORT_MONTH_CHARS]
    )
    if not month:
        return None
    year = (
        reference.year
        + (1 if month < reference.month - MONTHS_AROUND_REFERENCE else 0)
        - (1 if month > reference.month + MONTHS_AROUND_REFERENCE else 0)
    )
    return datetime.date(year, month, int(day))


class Mailbox:
    """A read-only Gmail IMAP session over "All Mail"; it never marks, moves or deletes anything."""

    def __init__(self) -> None:
        credentials = read_json_secret("gmail")
        if not credentials:
            raise SystemExit("gmail non configuré")
        self.address = credentials["adresse"]
        self.imap = gmail_imap.connect(credentials)
        self.imap.select(ALL_MAIL, readonly=True)

    def headers(self, sender: str, days: int, *, subject: str = "") -> list[MailHeader]:
        """Headers of the mails of `sender` from the last `days` days, with `subject` in theirs when it is told.

        Mails without a valid date are skipped.
        """
        criterion = f'FROM "{sender}"' + (f' SUBJECT "{subject}"' if subject else "")
        since = (datetime.date.today() - datetime.timedelta(days=days)).strftime("%d-%b-%Y")
        _status, data = self.imap.search(None, f'({criterion} SINCE "{since}")')
        found = []
        for number in data[0].split():
            status, raw = self.imap.fetch(number, "(X-GM-THRID X-GM-MSGID BODY.PEEK[HEADER.FIELDS (SUBJECT DATE)])")
            if status != "OK" or not raw or not isinstance(raw[0], tuple):
                continue
            meta = raw[0][0].decode("utf-8", "replace")
            fields = email.message_from_bytes(raw[0][1])
            try:
                when = email.utils.parsedate_to_datetime(fields.get("Date", ""))
            except (TypeError, ValueError):
                continue
            thread_id = re.search(r"X-GM-THRID (\d+)", meta)
            message_id = re.search(r"X-GM-MSGID (\d+)", meta)
            found.append(
                MailHeader(
                    number,
                    decode_header(fields.get("Subject", "")),
                    when,
                    thread_id.group(1) if thread_id else None,
                    message_id.group(1) if message_id else None,
                )
            )
        return found

    def body(self, header: MailHeader) -> str:
        """The visible text of the whole mail (without marking it read)."""
        status, raw = self.imap.fetch(header.number, "(BODY.PEEK[])")  # type: ignore[arg-type]  # typeshed says str; imaplib accepts the bytes id it listed
        # typeshed types the answer as a loose union; a good FETCH answer starts with an (envelope, payload) tuple
        return mail_text(email.message_from_bytes(raw[0][1])) if status == "OK" else ""  # type: ignore[index, arg-type]

    def link(self, header: MailHeader, *, message: bool = False) -> str:
        """The page of Gmail that opens its thread, or that message of it."""
        return gmail_link(self.address, header.thread_id, header.message_id if message else None)

    def close(self) -> None:
        """Log out; a session already dropped by the server is not an error."""
        try:
            self.imap.logout()
        except (imaplib.IMAP4.error, OSError):
            return


class GivenMailbox:
    """The mails of the shops the program around this one has read, whatever the mailbox (`given.md`)."""

    def __init__(self, mails: list[dict[str, str]]) -> None:
        self.mails = mails

    def headers(self, sender: str, days: int, *, subject: str = "") -> list[MailHeader]:
        """The mails of a sender. How far back they go was chosen where they are read, not by `days`."""
        found = []
        for position, mail in enumerate(self.mails):
            if sender.lower() not in mail["sender"].lower() or subject.lower() not in mail["subject"].lower():
                continue
            when = datetime.datetime.fromisoformat(mail["received"])
            found.append(MailHeader(str(position).encode(), mail["subject"], when, None, _numbered(mail["id"])))
        return found

    def _mail(self, header: MailHeader) -> dict[str, str]:
        return self.mails[int(header.number)]

    def body(self, header: MailHeader) -> str:
        """Its text, already read."""
        return self._mail(header)["text"]

    def link(self, header: MailHeader, *, message: bool = False) -> str:
        """The page of the mailbox that opens it, when it has one."""
        return self._mail(header)["link"]

    def close(self) -> None:
        """Nothing was opened."""


def _numbered(ident: str) -> str:
    """The `Message-ID` of any mailbox as a number, like the identifiers of Gmail the stores hold."""
    return str(int.from_bytes(hashlib.sha256(ident.encode()).digest()[:MESSAGE_NUMBER_BYTES]))


def read_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    """Read a JSON file, or return `default` when it does not exist."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_json(path: Path, document: dict[str, Any]) -> None:
    """Write a JSON document (parent folder created)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")


def parse_products(text: str) -> list[Product]:
    """The rows `name qty unit-price€ paid€` of the order table, one after the other until the totals."""
    rest = (
        re.sub(r"^.*?Produits commandés\s+Qté\s+PU\s+Payé", "", text, count=1, flags=re.S)
        if "Produits commandés" in text
        else ""
    )
    products: list[Product] = []
    while True:
        row = PRODUCT_ROW.match(rest)
        if not row or TABLE_FOOTER.search(row.group(PRODUCT_NAME)):
            return products
        products.append(
            Product(
                row.group(PRODUCT_NAME).strip(),
                int(row.group(PRODUCT_QUANTITY)),
                parse_amount(row.group(PRODUCT_UNIT_PRICE)),
            )
        )
        rest = rest[row.end() :]


def parse_carrefour_order(text: str, header: MailHeader, number: str, link: str) -> CarrefourOrder:
    """An order from the confirmation text: slot, store, products, total (each part None when not found)."""
    slot = SLOT.search(text)
    pickup = date_in_year(slot.group(SLOT_DAY), slot.group(SLOT_MONTH), header.when.date()) if slot else None
    store_line = STORE_LINE.search(text)
    store = STORE_AND_ADDRESS.match(store_line.group(1)) if store_line else None
    total = re.search(r"Montant payé (\d+,\d{2}) ?€", text)
    mode = None
    if slot:
        mode = "drive" if "drive" in slot.group(SLOT_MODE).lower() else "livraison"
    return CarrefourOrder(
        number=number,
        ordered_at=header.when.astimezone(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        pickup_date=pickup.isoformat() if pickup else None,
        displayed_day=(
            f"{slot.group(SLOT_WEEKDAY)}. {int(slot.group(SLOT_DAY)):02d} {slot.group(SLOT_MONTH)}." if slot else None
        ),
        slot=(
            f"{slot.group(SLOT_START_HOUR)}h{slot.group(SLOT_START_MINUTE)}"
            f"-{slot.group(SLOT_END_HOUR)}h{slot.group(SLOT_END_MINUTE)}"
            if slot
            else None
        ),
        store=store.group(1) if store else None,
        mode=mode,
        mode_label=slot.group(SLOT_MODE).strip() if slot else None,
        address=store.group(2).strip() if store else None,
        total=parse_amount(total.group(1)) if total else None,
        link=link,
        message_id=format(int(header.message_id), "x") if header.message_id else None,
        products=parse_products(text),
    )


def collect_carrefour(box: OrdersMailbox, path: Path) -> int:
    """Add the Drive confirmations not yet in courses-carrefour.json; returns how many were added."""
    document = read_json(path, {"commandes": []})
    known = {order.get("numero") for order in document["commandes"]} | {
        order.get("message_id") for order in document["commandes"] if order.get("message_id")
    }
    added = 0
    for header in box.headers("services.carrefour.fr", CARREFOUR_LOOKBACK_DAYS, subject="Confirmation"):
        if "confirmation de votre commande" not in header.subject.lower() or (
            header.message_id and format(int(header.message_id), "x") in known
        ):
            continue
        text = box.body(header)
        number = re.search(r"commande n° ?(\d{6,})", text)
        if not number or number.group(1) in known:
            continue
        link = box.link(header, message=True)
        document["commandes"].append(parse_carrefour_order(text, header, number.group(1), link).to_dict())
        known.add(number.group(1))
        added += 1
    document["commandes"].sort(key=lambda order: order.get("commande_le") or "")
    if added:
        document.update(
            {
                "releve_le": datetime.date.today().isoformat(),
                "source": "Gmail, confirmations de commande Drive Carrefour (collecte-courses.py)",
            }
        )
        write_json(path, document)
    return added


def collect_prepmymeal(box: OrdersMailbox, orders: list[dict[str, Any]]) -> int:
    """PrepMyMeal « Commande #C197085 confirmée » -> number, planned delivery, total; returns how many were added."""
    known = {order.get("numero") for order in orders}
    added = 0
    for header in box.headers("prepmymeal", FOLLOW_UP_LOOKBACK_DAYS):
        number = re.search(r"#?(C\d{5,})", header.subject)
        if "confirm" not in header.subject.lower() or not number or number.group(1) in known:
            continue
        text = box.body(header)
        delivery = re.search(r"Livraison prévue le (\d{2})\.(\d{2})\.(\d{4})", text)
        total = re.search(r"Total €\s?(\d+,\d{2})", text)
        orders.append(
            PrepMyMealOrder(
                number=number.group(1),
                ordered_at=header.when.astimezone().date().isoformat(),
                delivery=(
                    f"{delivery.group(DOTTED_YEAR)}-{delivery.group(DOTTED_MONTH)}-{delivery.group(DOTTED_DAY)}"
                    if delivery
                    else None
                ),
                total=parse_amount(total.group(1)) if total else None,
                link=box.link(header),
            ).to_dict()
        )
        known.add(number.group(1))
        added += 1
    orders.sort(key=lambda order: order.get("commande_le") or "")
    return added


def previous_unpaid_amount(unpaid: list[dict[str, Any]]) -> float | None:
    """The amount of the latest unpaid reminder that had one."""
    for reminder in sorted(unpaid, key=lambda item: item.get("date") or "", reverse=True):
        if reminder.get("montant"):
            return reminder.get("montant")
    return None


def collect_hellofresh(box: OrdersMailbox, hellofresh: dict[str, Any]) -> int:
    """HelloFresh Saturday reminders (recipe choice) and unpaid-invoice reminders; returns how many were added."""
    reminders = hellofresh.setdefault("rappels_recettes", [])
    unpaid = hellofresh.setdefault("impayes", [])
    unpaid_days = {item.get("date") for item in unpaid}
    added = 0
    for header in box.headers("hellofresh", FOLLOW_UP_LOOKBACK_DAYS):
        subject, day = header.subject.lower(), header.when.astimezone().date().isoformat()
        if "choisir vos recettes" in subject and day not in reminders:
            reminders.append(day)
            added += 1
        elif UNPAID_SUBJECT.search(subject) and day not in unpaid_days:
            amount = re.search(r"(\d+,\d{2}) ?€", box.body(header))
            found = parse_amount(amount.group(1)) if amount else None
            unpaid.append(
                UnpaidReminder(
                    date=day,
                    amount=found or previous_unpaid_amount(unpaid),
                    link=box.link(header, message=True),
                ).to_dict()
            )
            unpaid_days.add(day)
            added += 1
    reminders.sort()
    unpaid.sort(key=lambda item: item.get("date") or "")
    return added


def parse_uber_receipt(text: str, header: MailHeader, link: str) -> tuple[dict[str, Any], bool] | None:
    """(receipt entry, is a refund) from an Uber Eats mail; None when it has no date or no total."""
    moment = re.search(r"^(\d{1,2}) ([a-zéû]+)\.? (\d{4}) (\d{1,2}):(\d{2})", text)
    shop = re.search(r"(?:votre facture pour|passée auprès de) (.+?)\. Total", text)
    total = re.search(r"Nouveau total (\d+,\d{2}) ?€", text) or re.search(r"Total (\d+,\d{2}) ?€", text)
    if not (moment and total):
        return None
    day = date_in_year(moment.group(RECEIPT_DAY), moment.group(RECEIPT_MONTH), header.when.date())
    shop_name = re.split(r" By | - |, ", shop.group(1))[0].strip() if shop else "Uber Eats"
    entry: dict[str, Any] = {
        "date": day.isoformat() if day else None,
        "heure": f"{int(moment.group(RECEIPT_HOUR)):02d}:{moment.group(RECEIPT_MINUTE)}",
        "enseigne": shop_name,
        "total": parse_amount(total.group(1)),
        "lien": link,
    }
    if "carrefour" in shop_name.lower():
        entry["courses"] = True
    return entry, bool(re.search(r"Nouveau total|Remboursement", text))


def merge_uber_receipt(receipts: list[dict[str, Any]], entry: dict[str, Any], *, refunded: bool) -> int:
    """Insert the receipt or update the one of the same minute (a refund replaces the total); returns changes (0/1)."""
    existing = next((r for r in receipts if r.get("date") == entry["date"] and r.get("heure") == entry["heure"]), None)
    if existing is None:
        receipts.append({**entry, **({"rembourse": True} if refunded else {})})
        return 1
    if refunded:
        if existing.get("total") == entry["total"]:
            return 0
        existing.update({"total": entry["total"], "rembourse": True})
        return 1
    if not existing.get("rembourse") and existing.get("total") != entry["total"]:
        existing["total"] = entry["total"]
        return 1
    return 0


def collect_ubereats(box: OrdersMailbox, receipts: list[dict[str, Any]], read_ids: set[str]) -> int:
    """Uber Eats receipts and refunds, each mail read once (its id is remembered in `read_ids`)."""
    changes = 0
    for header in box.headers("uber.com", FOLLOW_UP_LOOKBACK_DAYS, subject="Uber Eats"):
        if not header.message_id or header.message_id in read_ids:
            continue
        text = box.body(header)
        read_ids.add(header.message_id)
        if not text:
            continue
        parsed = parse_uber_receipt(text, header, box.link(header))
        if parsed:
            changes += merge_uber_receipt(receipts, parsed[0], refunded=parsed[1])
    receipts.sort(key=lambda receipt: (receipt.get("date") or "", receipt.get("heure") or ""))
    return changes


def collect_follow_up(box: OrdersMailbox, path: Path) -> FollowUpCounts:
    """Update courses-suivi.json (PrepMyMeal, HelloFresh, Uber Eats) and write it when something changed."""
    document = read_json(path, {})
    prepmymeal = document.setdefault("prepmymeal", [])
    hellofresh = document.setdefault("hellofresh", {})
    ubereats = document.setdefault("ubereats", [])
    counts = FollowUpCounts()
    counts.prepmymeal = collect_prepmymeal(box, prepmymeal)
    counts.hellofresh = collect_hellofresh(box, hellofresh)
    read_ids = set(document.get("_mails_lus", []))
    counts.ubereats = collect_ubereats(box, ubereats, read_ids)
    document["_mails_lus"] = sorted(read_ids)[-MAX_REMEMBERED_MAILS:]
    if counts.any() or document.get("_mails_lus") != sorted(set(document.get("_mails_lus", []))):
        document["releve_le"] = datetime.date.today().isoformat()
        document["_lisezmoi"] = (
            "Tenu par collecte-courses.py depuis Gmail (IMAP, lecture seule) : commandes PrepMyMeal, "
            "rappels et impayés HelloFresh, reçus Uber Eats."
        )
        write_json(path, document)
    return counts


def open_mailbox() -> OrdersMailbox:
    """The mails given by the program around this one, else the Gmail account."""
    read = given(GROCERIES)
    return Mailbox() if read is None else GivenMailbox(read.get("mails", []))


def main() -> int:
    """Collect the orders, print the summary line."""
    box = open_mailbox()
    try:
        drive = collect_carrefour(box, store_path("courses-carrefour.json", ensure=True))
        counts = collect_follow_up(box, store_path("courses-suivi.json", ensure=True))
    finally:
        box.close()
    emit(
        f"courses : Drive {drive} nouvelle(s) commande(s), PrepMyMeal {counts.prepmymeal}, "
        f"HelloFresh {counts.hellofresh}, Uber Eats {counts.ubereats} (mails déjà connus ignorés)"
    )
    return 0


def run() -> int:
    """`main` with the last-resort report: the printed failure line and exit code 1 are what refresh.py reads."""
    try:
        return main()
    except SOURCE_ERRORS as error:
        emit(f"courses : échec {type(error).__name__} {str(error)[:ERROR_TEXT_MAX_CHARS]}")
        return 1


if __name__ == "__main__":
    sys.exit(run())
