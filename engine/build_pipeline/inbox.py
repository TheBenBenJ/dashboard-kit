"""Inbox ("À traiter") stage: direct Gmail merge, handled/ignored filtering, sender domains, action tiles."""

from __future__ import annotations

import datetime
import json
import re
from typing import Any

from build.context import CONFIG, DAY_DATA, INCIDENTS, date_fr
from build.formatters import ISO_DATE_LENGTH, plural
from build.mail_reading import mail_handled, mute_in_reading, sender_of
from build.store_incidents import report_store_failure
from core.models import ActionTile, SimpleBlock
from core.paths import store_path

from .shapes import Block, DirectMail, DirectMailbox, DirectMailItem, ThemeDict

DIRECT_MAIL_TITLE_MAX_CHARS = 90
DIRECT_MAIL_MAX_AGE_DAYS = 1
DIRECT_MAIL_MAX_AGE_GMAIL_DOWN_DAYS = 2
DIRECT_MAIL_DEFAULT_WINDOW_DAYS = 3
DIRECT_MAIL_CATEGORIES = ("relance", "colis")
HANDLED_MAIL_DEFAULT_DAYS = 21
MAX_MAIL_ACTION_TILES = 6
TILE_TITLE_MAX_CHARS = 70
TIME_OF_DAY_SLICE = slice(11, 16)  # "HH:MM" inside an ISO timestamp
SECOND_LEVEL_SUFFIXES = ("co.uk", "gouv.fr", "com.au")
REGISTRABLE_DOMAIN_LABELS = 2  # "example.fr": the labels kept of a sender's domain
SECOND_LEVEL_DOMAIN_LABELS = 3  # "example.co.uk": the labels kept under a second-level suffix
NOISE_PREFIX = r"(notifications?|noreply|no-reply|ne-pas-repondre|avisage)[-_ ]*"
ITEMS_BLOCK_TITLE = "Mails qui demandent un geste"


def read_direct_mailbox() -> DirectMailbox | None:
    """Return `mails-direct.json`, or None when the Gmail IMAP dump does not exist."""
    direct_path = store_path("mails-direct.json")
    if not direct_path.exists():
        return None
    mailbox: DirectMailbox = json.loads(direct_path.read_text(encoding="utf-8"))
    return mailbox


def _item_blocks(inbox: ThemeDict, gmail_ko: bool) -> list[Block]:
    """Return the inbox item blocks, creating an empty one when Gmail is down and none exists."""
    item_blocks = [b for b in inbox["blocs"] if b["type"] == "items"]
    if not item_blocks and gmail_ko:
        inbox["blocs"].append(SimpleBlock("items", title=ITEMS_BLOCK_TITLE, extra={"items": []}).to_dict())
        item_blocks = [inbox["blocs"][-1]]
    return item_blocks


def direct_mail_note(raw: DirectMailbox) -> str | None:
    """Return the note saying the inbox was completed from a direct Gmail read, or None without a timestamp."""
    if not raw.get("releve_a"):
        return None
    mails = raw.get("mails", [])
    return (
        f"Relevé direct de Gmail à {date_fr(raw['releve_a'][TIME_OF_DAY_SLICE])} : "
        f"{len(mails)} mails des {raw.get('jours', DIRECT_MAIL_DEFAULT_WINDOW_DAYS)} derniers jours, "
        "relances et colis repris ici."
    )


def _present_text(item_blocks: list[Block]) -> str:
    """Lowercased sender, domain and title text of every item already in the inbox."""
    return " ".join(
        sender_of(i) + " " + str(i.get("domaine", "")) + " " + i.get("titre", "")
        for b in item_blocks
        for i in b["items"]
    ).lower()


def _short_sender(mail: DirectMail) -> str:
    """First word of the cleaned sender name, falling back to the domain label of the address."""
    sender = re.sub(NOISE_PREFIX, "", mail["de"].lower()).strip() or mail["adresse"].split("@")[1].split(".")[0]
    return sender.split()[0] if sender else ""


def _direct_mail_item(mail: DirectMail, short_sender: str, count: int) -> Block:
    """Build the inbox item of one direct reminder or parcel mail."""
    is_reminder = mail["categorie"] == "relance"
    return DirectMailItem(
        item_id=f"md-{count:02d}",
        key="mail:direct:" + short_sender,
        title=mail["objet"][:DIRECT_MAIL_TITLE_MAX_CHARS],
        meta=f"{mail['de']} · {date_fr(mail['quand'][:ISO_DATE_LENGTH])}, vu en direct",
        sender=short_sender,
        last_mail=mail["quand"][:ISO_DATE_LENGTH],
        is_reminder=is_reminder,
        priority="haute" if is_reminder else "moyenne",
        action="Relance reçue, à traiter." if is_reminder else "Colis en cours de livraison ou à retirer.",
        detail="Lu directement dans Gmail, sans passage de la routine.",
        app="Gmail",
        url=mail.get("lien"),
    ).to_dict()


def merge_direct_gmail(inbox: ThemeDict, gmail_ko: bool) -> str | None:
    """Merge urgent reminders and parcels read directly via Gmail IMAP into the inbox.

    Returns the note to show when Gmail is down and the direct read replaces it, else None.
    """
    raw = read_direct_mailbox()
    if raw is None:
        return None
    item_blocks = _item_blocks(inbox, gmail_ko)
    note = direct_mail_note(raw) if gmail_ko else None
    if not item_blocks:
        return note

    present_text = _present_text(item_blocks)
    max_age_days = DIRECT_MAIL_MAX_AGE_GMAIL_DOWN_DAYS if gmail_ko else DIRECT_MAIL_MAX_AGE_DAYS
    seen_senders: set[str] = set()
    count = 0
    today = datetime.date.fromisoformat(DAY_DATA["date"])
    for mail in raw.get("mails", []):
        if mail["categorie"] not in DIRECT_MAIL_CATEGORIES or not mail.get("quand"):
            continue
        short_sender = _short_sender(mail)
        if not short_sender or short_sender in seen_senders or short_sender in present_text:
            continue
        if (today - datetime.date.fromisoformat(mail["quand"][:ISO_DATE_LENGTH])).days > max_age_days:
            continue
        seen_senders.add(short_sender)
        count += 1
        item_blocks[0]["items"].append(_direct_mail_item(mail, short_sender, count))
    return note


def _is_hidden(item: Block, handled: list[dict[str, Any]], ignored: set[str]) -> bool:
    """True when the item was already handled or comes from an ignored sender."""
    text = (item.get("titre", "") + " " + item.get("meta", "")).lower()
    return mail_handled(item, handled) or sender_of(item) in ignored or any(e in text for e in ignored)


def filter_handled_and_ignored(inbox: ThemeDict, handled: list[dict[str, Any]]) -> None:
    """Remove handled or ignored senders from inbox blocks and sync home tiles."""
    ignored = {x["expediteur"].lower() for x in CONFIG["mails"].get("ignores", []) if x.get("expediteur")}
    for block in inbox["blocs"]:
        if block["type"] != "items":
            continue
        hidden = [i for i in block["items"] if _is_hidden(i, handled, ignored)]
        block["items"] = [i for i in block["items"] if i not in hidden]
        mute_in_reading(inbox["blocs"], hidden, len(block["items"]))
    remaining_ids = {i["id"] for b in inbox["blocs"] if b["type"] == "items" for i in b["items"]}
    DAY_DATA["tuiles"] = [
        t for t in DAY_DATA.get("tuiles", []) if t.get("theme") != "a-traiter" or t.get("ref") in remaining_ids
    ]


def _root_domain(address: str) -> str:
    """Registrable domain of a sender address (keeps three labels for known second-level suffixes)."""
    parts = address.split("@")[-1].lower().strip("> ").split(".")
    registrable = parts[-REGISTRABLE_DOMAIN_LABELS:]
    return ".".join(
        parts[-SECOND_LEVEL_DOMAIN_LABELS:] if ".".join(registrable) in SECOND_LEVEL_SUFFIXES else registrable
    )


def attach_sender_domains(inbox: ThemeDict) -> None:
    """Attach sender root domains from the IMAP mail dump so the UI displays brand logos."""
    try:
        mailbox = json.loads(store_path("mails-direct.json").read_text(encoding="utf-8")).get("mails", [])
    except FileNotFoundError:
        mailbox = []  # the dump is optional: without it the items simply keep no logo
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "a-traiter", "mails-direct.json", "Logos des expéditeurs", error)
        mailbox = []
    for block in inbox["blocs"]:
        if block["type"] != "items":
            continue
        for item in block.get("items", []):
            if item.get("domaine") or item.get("icone"):
                continue
            sender = (item.get("expediteur") or "").lower().strip()
            match = next(
                (
                    m
                    for m in mailbox
                    if sender and m.get("adresse") and (sender in m["de"].lower() or m["de"].lower() in sender)
                ),
                None,
            )
            if match:
                item["domaine"] = _root_domain(match["adresse"])


def create_action_tiles(inbox: ThemeDict) -> None:
    """Promote actionable high/medium priority mails into home 'À faire' tiles."""
    existing_refs = {t.get("ref") for t in DAY_DATA.get("tuiles", []) if t.get("ref")}
    actionable = [
        i
        for b in inbox["blocs"]
        if b["type"] == "items"
        for i in b["items"]
        if i.get("id") not in existing_refs
        and not i.get("dans_agenda")
        and i.get("priorite") in ("haute", "moyenne")
        and i.get("action")
        and not re.search(r"rien à faire|suivre l.envoi", i["action"], re.I)
    ]
    for item in sorted(actionable, key=lambda x: x["priorite"] != "haute")[:MAX_MAIL_ACTION_TILES]:
        DAY_DATA.setdefault("tuiles", []).append(
            ActionTile(
                theme="a-traiter",
                ref=item["id"],
                section="Mail",
                title=item["titre"][:TILE_TITLE_MAX_CHARS],
                reason=item["action"],
                priority=item["priorite"],
                auto=True,
            ).to_dict()
        )


def handled_mails() -> list[dict[str, Any]]:
    """Mails the user already ticked, within the retention window ending today."""
    limit_iso = (
        datetime.date.fromisoformat(DAY_DATA["date"])
        - datetime.timedelta(days=CONFIG["mails"].get("traites_jours", HANDLED_MAIL_DEFAULT_DAYS))
    ).isoformat()
    return [x for x in CONFIG["mails"].get("traites", []) if limit_iso <= x.get("date", "") <= DAY_DATA["date"]]


def spam_tile_title(count: int) -> str:
    """Title of the home tile listing spam-folder mails awaiting review."""
    return f"{plural(count, 'mail')} en spam Gmail à vérifier"
