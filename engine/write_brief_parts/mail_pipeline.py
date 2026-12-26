"""Mail triage and series grouping for the 'À traiter' inbox."""

from __future__ import annotations

import collections
import datetime
import re
from dataclasses import dataclass
from typing import cast

from core import local_ai
from core.given import GIVEN_SOURCE
from core.owner import owner
from write_brief_parts.context import RunContext
from write_brief_parts.generated_text import format_clear_date
from write_brief_parts.mail_constants import (
    CERTAIN_ACTION_RULES,
    CERTAIN_NO_ACTION_PATTERN,
    DISCARD_LABELS,
    NO_ACTION_FAMILIES,
    WEBMAIL_PATTERN,
    WORK_PATTERN,
    priority_rank,
)
from write_brief_parts.mail_rules import classify_by_rules, email_domain, email_key, sender_brand, unread_triage
from write_brief_parts.prompts import TRIAGE_PROMPT, TRIAGE_SCHEMA
from write_brief_parts.shapes import JsonDict, MailTriage, RawMail, SourceIncident
from write_brief_parts.text import (
    normalize_generated_text,
    slugify,
)
from write_brief_parts.tunables import (
    CLOCK_END,
    CLOCK_START,
    DEFAULT_MAIL_CAP,
    GMAIL_FRESH_HOURS,
    HANDLED_DEFAULT_DAYS,
    ISO_DATE_CHARS,
    ISO_MINUTE_CHARS,
    ITEM_TITLE_MAX_CHARS,
    MAIL_DEFAULT_WINDOW_DAYS,
    MAX_PURCHASE_ITEMS,
    OTHER_TITLES_SHOWN,
    REMINDER_SILENCE_DEFAULT_DAYS,
    SECONDS_PER_HOUR,
    SENDER_SLUG_CHARS,
    SERIES_CERTAIN_START_DAYS,
    SERIES_GAP_DAYS,
    SERIES_RETENTION_DAYS,
    TRIAGE_BODY_CHARS,
    TRIAGE_MAX_TOKENS,
    TRIAGE_RULE_BODY_CHARS,
    TRIAGE_SHORT_BODY_CHARS,
    TRIAGE_TIMEOUT_S,
    TRIAGE_VERSION,
)


def was_previously_handled(ctx: RunContext, item: JsonDict, handled_records: list[JsonDict]) -> bool:
    """Suppress previously handled mail, except when a reminder series started after it was checked."""
    window_days = ctx.config["mails"].get("traites_jours", HANDLED_DEFAULT_DAYS)
    lower_bound = (ctx.today - datetime.timedelta(days=window_days)).isoformat()
    recent_records = [r for r in handled_records if lower_bound <= r.get("date", "") < ctx.today.isoformat()]
    if any(item["cle"] == record.get("cle") for record in recent_records):
        return True
    sender_email = item["expediteur"].lower()
    if any(
        record.get("expediteur") == sender_email
        and (
            (item["relances"] and item["premier_mail"] <= record.get("date", ""))
            or item["dernier_mail"] <= record.get("date", "")
        )
        for record in recent_records
    ):
        return True
    silence_days = ctx.config["mails"].get("relances_silence_jours", REMINDER_SILENCE_DEFAULT_DAYS)
    return bool(
        item["relances"] and (ctx.today - datetime.date.fromisoformat(item["dernier_mail"])).days > silence_days
    )


def _model_triage(mail: RawMail) -> MailTriage | None:
    """Ask the local model whether a mail needs a gesture, then apply the certain-case overrides."""
    answer = local_ai.answer(
        TRIAGE_PROMPT,
        {
            "de": mail["de"],
            "adresse": mail["adresse"],
            "objet": mail["objet"],
            "date": mail["quand"][:ISO_MINUTE_CHARS],
            "extrait": (mail.get("extrait") or "")[:TRIAGE_BODY_CHARS],
        },
        TRIAGE_SCHEMA,
        local_ai.CallOptions(max_tokens=TRIAGE_MAX_TOKENS, timeout=TRIAGE_TIMEOUT_S, name="tri"),
    )
    if not answer:
        return None
    triage = cast(
        MailTriage, {key: normalize_generated_text(v) if isinstance(v, str) else v for key, v in answer.items()}
    )
    triage["geste"] = bool(triage["geste"]) and triage["famille"] not in NO_ACTION_FAMILIES
    seen = mail["objet"] + " " + (mail.get("extrait") or "")[:TRIAGE_RULE_BODY_CHARS]
    for pattern, family, priority in CERTAIN_ACTION_RULES:
        if pattern.search(seen):
            triage.update(
                {
                    "geste": True,
                    "famille": family,
                    "priorite": min(priority, triage["priorite"], key=priority_rank),
                }
            )
            return triage
    if (
        triage["geste"]
        and re.match(r"(?:annuler|désactiver|signaler|bloquer)\b", triage["action"] + " " + triage["titre"], re.I)
        and re.search(
            r"pas à l.origine|n.êtes pas l.auteur|si ce n.est pas vous|not you|didn.t request",
            mail.get("extrait") or "",
            re.I,
        )
    ):
        triage.update({"geste": False, "famille": "notification"})
    if triage["geste"] and CERTAIN_NO_ACTION_PATTERN.search(
        mail["objet"] + " " + (mail.get("extrait") or "")[:TRIAGE_SHORT_BODY_CHARS]
    ):
        triage.update(
            {
                "geste": False,
                "famille": "publicite" if triage["famille"] in ("personne", "information") else triage["famille"],
            }
        )
    return triage


def _collect_kept_mails(
    ctx: RunContext, mailbox: JsonDict, cache: dict[str, MailTriage], discarded: collections.Counter[str]
) -> list[tuple[RawMail, MailTriage]]:
    """Triage every mail and keep those needing a gesture (plus purchases); count the discarded by reason.

    Without a model, a mail no rule knows waits for it, unless the mailbox only holds the unread ones: it is then
    listed as a mail to read.
    """
    mails: list[RawMail] = mailbox.get("mails", [])
    only_unread = mailbox.get("source") == GIVEN_SOURCE
    excluded = [x.lower() for x in ctx.config["mails"].get("exclusions", [])]
    ignored = [x["expediteur"].lower() for x in ctx.config["mails"].get("ignores", []) if x.get("expediteur")]
    kept: list[tuple[RawMail, MailTriage]] = []
    seen_keys: set[str] = set()
    for mail in mails:
        text = f"{mail['de']} {mail['adresse']} {mail['objet']}".lower()
        key = email_key(mail)
        seen_keys.add(key)
        if mail.get("categorie") == "banque":
            discarded[f"{owner().banks.service or 'banque'} (lu à part)"] += 1
            continue
        if WORK_PATTERN.search(text):
            discarded["travail"] += 1
            continue
        if any(e in text for e in excluded) or any(i in text for i in ignored):
            discarded["exclusions de la config"] += 1
            continue
        triage = cache.get(key)
        if triage is None and ctx.model_ready():
            triage = _model_triage(mail)
            if triage is not None:
                cache[key] = triage
        if triage is None:
            triage = classify_by_rules(mail) or (unread_triage(mail) if only_unread else None)
        if triage is None:
            discarded["en attente du modèle"] += 1
            continue
        if not triage["geste"] and triage["famille"] != "achat":
            discarded[DISCARD_LABELS.get(triage["famille"], "sans geste")] += 1
            continue
        kept.append((mail, triage))
    for stale_key in [k for k in cache if k not in seen_keys]:
        del cache[stale_key]
    return kept


def _series_key(mail: RawMail) -> str:
    """Grouping key of a mail: its domain (its address for webmail) and its triage family are added by the caller."""
    domain = email_domain(mail["adresse"])
    if not domain:
        return mail["de"].lower()
    return mail["adresse"].lower() if WEBMAIL_PATTERN.match(domain) else domain


def _series_record(
    series: dict[str, JsonDict], key: str, sender: str, family: str, dates: list[str], read_start: str
) -> JsonDict:
    """Return the persisted reminder series of a group, starting a new one after a quiet gap."""
    record = series.get(key)
    if (
        not record
        or (datetime.date.fromisoformat(dates[0]) - datetime.date.fromisoformat(record["dernier"])).days
        > SERIES_GAP_DAYS
    ):
        # A series start is certain only after at least two quiet days in the available history.
        certain_start = (
            dates[0]
            >= (
                datetime.date.fromisoformat(read_start) + datetime.timedelta(days=SERIES_CERTAIN_START_DAYS)
            ).isoformat()
        )
        record = series[key] = {
            "cle": f"mail:{slugify(sender, SENDER_SLUG_CHARS)}-{family}-{dates[0]}",
            "expediteur": sender,
            "premier": dates[0] if certain_start else "",
            "dernier": dates[-1],
        }
    record["dernier"] = max(record["dernier"], dates[-1])
    return record


def _group_detail(ctx: RunContext, group: list[tuple[RawMail, MailTriage]], dates: list[str]) -> str:
    """Detail sentence of a mail group: the first mail's detail, other titles and the date span."""
    first = group[0][1]
    detail = first["detail"].rstrip(".") + "."
    others = list(dict.fromkeys(t["titre"] for _, t in group[1:] if t["titre"] != first["titre"]))
    if others:
        detail += " Aussi : " + " ; ".join(others[:OTHER_TITLES_SHOWN]) + "."
    if len(group) > 1:
        detail += f" {len(group)} mails" + (
            f", entre le {format_clear_date(ctx, dates[0])} et {format_clear_date(ctx, dates[-1])}."
            if dates[0] != dates[-1]
            else "."
        )
    return detail.replace("entre le aujourd'hui", "entre aujourd'hui").replace("entre le hier", "entre hier")


def _purchase_view(mail: RawMail, triage: MailTriage) -> MailTriage:
    """Triage of a purchase mail shown as a no-gesture line ('track the shipment' or 'nothing to do')."""
    return {
        **triage,
        "titre": mail["objet"],
        "action": "Suivre l'envoi."
        if re.search(r"exp[ée]di|livraison|colis|shipped", mail["objet"], re.I)
        else "Rien à faire.",
    }


@dataclass(slots=True)
class InboxItem:
    """One line of the « À traiter » tab in jour.json; the `_achat` and `_provisoire` keys stay internal."""

    key: str
    title: str
    meta: str
    sender: str
    first_mail: str
    last_mail: str
    reminders: bool
    priority: str
    action: str
    detail: str
    app: str
    link: str | None
    domain: str
    is_purchase: bool
    is_provisional: bool
    in_calendar: bool = False

    def to_dict(self) -> JsonDict:
        """Serialize with the wire keys of jour.json."""
        data: JsonDict = {
            "cle": self.key,
            "titre": self.title,
            "meta": self.meta,
            "expediteur": self.sender,
            "premier_mail": self.first_mail,
            "dernier_mail": self.last_mail,
            "relances": self.reminders,
            "priorite": self.priority,
            "action": self.action,
            "detail": self.detail,
            "app": self.app,
            "lien": self.link,
            "domaine": self.domain,
            "_achat": self.is_purchase,
            "_provisoire": self.is_provisional,
        }
        if self.in_calendar:
            data["dans_agenda"] = True
        return data


def _series_item(
    ctx: RunContext, record: JsonDict, group: list[tuple[RawMail, MailTriage]], dates: list[str]
) -> JsonDict:
    """The inbox item of one mail group."""
    first_mail, first = group[0]
    priority = min((t["priorite"] for _, t in group), key=priority_rank)
    detail = _group_detail(ctx, group, dates)
    if not first["geste"]:
        first = _purchase_view(first_mail, first)
    return InboxItem(
        key=record["cle"],
        title=first["titre"][:ITEM_TITLE_MAX_CHARS],
        meta=f"{record['expediteur']} · {format_clear_date(ctx, first_mail['quand'], include_time=True)}"
        + (f" · {len(group)} mails" if len(group) > 1 else ""),
        sender=record["expediteur"],
        first_mail=record.get("premier", ""),
        last_mail=dates[-1],
        reminders=first["famille"] == "paiement",
        priority=priority if first["geste"] else "basse",
        action=first["action"] if first["geste"] else (first["action"] or "Rien à faire."),
        detail=detail.strip(),
        app="Gmail",
        link=first_mail.get("lien"),
        domain=email_domain(first_mail["adresse"]),
        is_purchase=not first["geste"],
        is_provisional=bool(first.get("provisoire")),
    ).to_dict()


def _group_mail_series(ctx: RunContext, kept: list[tuple[RawMail, MailTriage]], read_start: str) -> list[JsonDict]:
    """Group reminder mails by domain and family (personal webmail senders stay separate) into inbox items."""
    series = ctx.cache.setdefault("series", {})
    groups: collections.OrderedDict[str, list[tuple[RawMail, MailTriage]]] = collections.OrderedDict()
    for mail, triage in kept:
        groups.setdefault(f"{_series_key(mail)}|{triage['famille']}", []).append((mail, triage))
    items = []
    for key, group in groups.items():
        first_mail, first = group[0]
        sender = sender_brand(first_mail, first)
        dates = sorted(m["quand"][:ISO_DATE_CHARS] for m, _ in group)
        record = _series_record(series, key, sender, first["famille"], dates, read_start)
        items.append(_series_item(ctx, record, group, dates))
    stale = [
        k
        for k, s in series.items()
        if (ctx.today - datetime.date.fromisoformat(s["dernier"])).days > SERIES_RETENTION_DAYS
    ]
    for key in stale:
        del series[key]
    return items


def assign_stable_item_ids(ctx: RunContext, items: list[JsonDict]) -> None:
    """Keep item identifiers stable throughout the day so browser checkmarks remain attached."""
    cached_ids: JsonDict = ctx.cache.get("ids") or {}
    ids: JsonDict = (
        cached_ids
        if cached_ids.get("date") == ctx.today.isoformat()
        else {"date": ctx.today.isoformat(), "cles": {}, "n": 0}
    )
    if ctx.previous_day.get("date") == ctx.today.isoformat() and not ids["cles"]:
        for block in next((t["blocs"] for t in ctx.previous_day.get("themes", []) if t["id"] == "a-traiter"), []):
            for item in block.get("items", []) if block.get("type") == "items" else []:
                ids["cles"][item["cle"]] = item["id"]
                ids["n"] = max(ids["n"], int(re.sub(r"\D", "", item["id"]) or 0))
    for item in items:
        if item["cle"] not in ids["cles"]:
            ids["n"] += 1
            ids["cles"][item["cle"]] = f"ml-{ids['n']:02d}"
        item["id"] = ids["cles"][item["cle"]]
    ctx.cache["ids"] = ids


def _check_mailbox_freshness(ctx: RunContext, mailbox: JsonDict) -> None:
    """Declare Gmail as a source when the mailbox read is recent, else queue an incident."""
    if not mailbox.get("releve_a"):
        return
    age_hours = (
        ctx.now.replace(tzinfo=None) - datetime.datetime.fromisoformat(mailbox["releve_a"])
    ).total_seconds() / SECONDS_PER_HOUR
    if age_hours < GMAIL_FRESH_HOURS:
        ctx.sources.append("Gmail")
        return
    ctx.incidents.append(
        SourceIncident(
            section="a-traiter",
            source="Gmail (IMAP)",
            detail=f"relevé de {mailbox['releve_a'][CLOCK_START:CLOCK_END]} vieux de {age_hours:.0f} h",
        ).to_dict()
    )


def _inbox_note(mailbox: JsonDict, mail_count: int, discarded: collections.Counter[str]) -> str:
    """Note under the inbox list: when the mailbox was read and what was discarded."""
    window = mailbox.get("jours", MAIL_DEFAULT_WINDOW_DAYS)
    read_time = (
        mailbox.get("releve_a", "")[CLOCK_START:CLOCK_END].replace(":", " h ") if mailbox.get("releve_a") else ""
    )
    note = (f"Relevé de {read_time} : {mail_count} mails lus sur {window} jours." if read_time else "") + (
        " Écartés : " + ", ".join(f"{name} ({n})" for name, n in discarded.most_common()) + "." if discarded else ""
    )
    return note.strip()


def _select_inbox_items(ctx: RunContext, items: list[JsonDict], discarded: collections.Counter[str]) -> list[JsonDict]:
    """Drop items already ticked, order gestures by urgency then recency, and cap the list."""
    handled = ctx.config["mails"].get("traites", [])
    unhandled = [i for i in items if not was_previously_handled(ctx, i, handled)]
    ticked = len(items) - len(unhandled)
    if ticked:
        discarded["déjà cochés"] += ticked
    gestures = sorted(
        (i for i in unhandled if not i["_achat"]),
        key=lambda i: (priority_rank(i["priorite"]), -int(i["dernier_mail"].replace("-", ""))),
    )
    purchases = [i for i in unhandled if i["_achat"]][:MAX_PURCHASE_ITEMS]
    return (gestures + purchases)[: ctx.config["mails"].get("plafond", DEFAULT_MAIL_CAP)]


def inbox_items(ctx: RunContext) -> tuple[list[JsonDict], str]:
    """Build the 'À traiter' mail items and their note from the direct Gmail read."""
    mailbox = ctx.read_json("mails-direct.json", {}) or {}
    if ctx.cache.get("version_tri") != TRIAGE_VERSION:
        ctx.cache.update({"version_tri": TRIAGE_VERSION, "mails": {}})
    mails = mailbox.get("mails", [])
    _check_mailbox_freshness(ctx, mailbox)
    discarded: collections.Counter[str] = collections.Counter()
    kept = _collect_kept_mails(ctx, mailbox, ctx.cache.setdefault("mails", {}), discarded)
    read_start = (ctx.today - datetime.timedelta(days=mailbox.get("jours", MAIL_DEFAULT_WINDOW_DAYS))).isoformat()
    items = _select_inbox_items(ctx, _group_mail_series(ctx, kept, read_start), discarded)
    assign_stable_item_ids(ctx, items)
    note = _inbox_note(mailbox, len(mails), discarded)
    app = {"app": "Mail"} if mailbox.get("source") == GIVEN_SOURCE else {}  # the mailbox may be any one
    return [{k: v for k, v in i.items() if not k.startswith("_")} | app for i in items], note
