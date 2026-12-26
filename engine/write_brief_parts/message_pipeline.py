"""Event reminders from WhatsApp and Messages conversations, and calls to return, for the « À traiter » inbox.

The Mac relays its recent conversations (`collectors/messages.py --relay`, `dashboard-messages.json` in the relay
folder, shapes in `core/messages_relay.py`). The local model reads each conversation once per change (cache keyed by a
digest of its messages) and lists the upcoming events to remember (`message_events.py`); an event is dropped by rule as
soon as it is over and the priority comes from its date. The items share the mails' gestures: « C'est fait » hides one
event until a newer message arrives in its conversation, « Ne plus me parler de … » mutes the conversation
(`mails.ignores`).

The missed calls need no model: the Mac relays who rang without an answer and was not called since
(`collectors/messages.py`); each gives an item « 2 appels manqués de X » to do « Rappeler X », « Urgent » when the
person insisted, hidden by « C'est fait » until a newer missed call, muted with the same « Ne plus me parler de … ».
"""

from __future__ import annotations

import datetime
import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from core import local_ai, message_calendar
from core.dates_fr import WEEKDAYS
from core.message_calendar import GOOGLE_ERRORS, SYNC_DONE_OUTCOMES
from core.messages_relay import (
    CALLS_SOURCE,
    RELAY_FILE,
    SOURCE_STATE_DENIED,
    SOURCE_STATE_MISSING,
    SOURCE_STATE_NO_JUNK_FILTER,
    SOURCE_STATE_OK,
    Conversation,
    MessagesRelay,
    MissedCall,
    read_relay,
)
from core.owner import owner
from core.paths import mac_relay_path
from core.weekly_workouts import CalendarCall, normalize_title
from write_brief_parts.context import RunContext
from write_brief_parts.generated_text import format_clear_date
from write_brief_parts.mail_constants import priority_rank
from write_brief_parts.mail_pipeline import InboxItem, assign_stable_item_ids
from write_brief_parts.message_events import (
    APP_NAMES,
    EVENTS_KEY,
    EventReading,
    checked_events,
    keyed_events,
    read_events,
)
from write_brief_parts.prompts import MESSAGE_EVENT_PROMPT, MESSAGE_EVENT_SCHEMA
from write_brief_parts.shapes import JsonDict
from write_brief_parts.tunables import (
    CLOCK_END,
    CLOCK_START,
    ISO_DATE_CHARS,
    ITEM_TITLE_MAX_CHARS,
    SECONDS_PER_HOUR,
)

APP_DOMAINS = {"messages": "apple.com", "whatsapp": "whatsapp.com"}  # the app's logo on the item's row
WHATSAPP_CHAT_URL = "https://wa.me/"  # opens the conversation in WhatsApp, on the phone as on the Mac
OWNER_LABEL = owner().first_name  # how the model sees the owner's own messages
TRIAGE_CACHE_VERSION = 3  # bump when MESSAGE_EVENT_PROMPT changes: every conversation is then read again
MAX_READINGS_PER_PASS = 8  # model readings per pass; the others wait for the next pass, 10 minutes later
MAX_MESSAGE_ITEMS = 8
URGENT_WITHIN_DAYS = 1  # an event today or tomorrow is « Urgent »
THIS_WEEK_WITHIN_DAYS = 7  # within a week, « Cette semaine »; later, « Info »
RELAY_STALE_HOURS = 26  # a relay older than that: the Mac has not relayed for a day (asleep, off, relay stopped)
READING_MAX_TOKENS = 900  # several events of one conversation
READING_TIMEOUT_S = 90
DETAIL_MAX_CHARS = 160  # a relay error kept in the journal
NO_ACTION = "Rien à faire."
ADDED_TO_CALENDAR = "Ajouté à l'agenda."
INCIDENT_SECTION = "a-traiter"
INCIDENT_SOURCE = "Messages et WhatsApp (relais du Mac)"
DENIED_DETAIL = "accès refusé : accorder l'accès complet au disque à « Dashboard messages » sur le Mac"
NO_JUNK_FILTER_DETAIL = "colonne des appels indésirables absente : seuls les contacts du carnet sont rendus"
SOURCE_LABELS = {**APP_NAMES, CALLS_SOURCE: "Historique des appels"}  # the journal's names of the Mac's sources
CALL_APP_NAMES = {"phone": "Téléphone", "facetime": "FaceTime", "whatsapp": "WhatsApp"}
CALL_DOMAINS = {"phone": "apple.com", "facetime": "apple.com", "whatsapp": "whatsapp.com"}
DEFAULT_CALL_SERVICE = "phone"
INSISTENT_CALLS = 2  # missed calls since the last contact that make calling back « Urgent »
PHONE_URL = "tel:"  # dials the number from the page, on the phone
RELAY_SOURCE_LABEL = "WhatsApp, Messages et appels (relais du Mac)"
_DIRTY_CALENDAR_OUTCOMES = frozenset({"created", "updated", "adopted", "skipped_deleted"})
_COUNTED_CALENDAR_OUTCOMES = frozenset({"created", "updated"})


@dataclass(slots=True)
class CalendarSyncContext:
    """Mutable state of one Google Calendar sync pass across all upcoming message events."""

    call: CalendarCall
    state: dict[str, dict[str, object]]
    state_path: Path | None = None
    added: int = 0
    dirty: bool = False


@dataclass(slots=True)
class ReadingPass:
    """The conversations read in one pass, how many still wait for the model, and the model calls left."""

    read: list[tuple[Conversation, list[EventReading]]] = field(default_factory=list)
    pending: int = 0
    calls_left: int = MAX_READINGS_PER_PASS


def conversation_digest(conversation: Conversation) -> str:
    """A fingerprint of the conversation's messages: the model reads it again only when it changes."""
    joined = "\n".join(f"{m.message_id}|{m.at}|{m.text}" for m in conversation.messages)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]


def _spoken_day(day: datetime.date) -> str:
    """« 2026-12-16 (mercredi) »: the model computes « lundi » or « demain » from it."""
    return f"{day.isoformat()} ({WEEKDAYS[day.weekday()]})"


def model_input(conversation: Conversation, today: datetime.date) -> JsonDict:
    """What the model reads: the app, the conversation, today's date and the messages, the owner's marked.

    A message carries its day only: given the hour it was sent, the model took it for the event's hour.
    """
    return {
        "app": APP_NAMES[conversation.source],
        "conversation": conversation.name,
        "groupe": conversation.group,
        "aujourdhui": _spoken_day(today),
        "messages": [
            {
                "de": OWNER_LABEL if message.from_me else (message.sender or conversation.name),
                "envoye_le": _spoken_day(datetime.date.fromisoformat(message.at[:ISO_DATE_CHARS])),
                "texte": message.text,
            }
            for message in conversation.messages
        ],
    }


def event_priority(day: datetime.date | None, today: datetime.date) -> str:
    """Urgent today or tomorrow, this week within seven days, information later; a dateless event is for the week."""
    if day is None:
        return "moyenne"
    days_left = (day - today).days
    if days_left <= URGENT_WITHIN_DAYS:
        return "haute"
    return "moyenne" if days_left <= THIS_WEEK_WITHIN_DAYS else "basse"


def is_muted(conversation: Conversation, ignored: set[str]) -> bool:
    """Muted by « Ne plus me parler de … »: the page sends the item's sender (the conversation's name), lowercased."""
    names = {conversation.name.lower(), conversation.contact.lower()} - {""}
    return bool(names & ignored)


def is_handled(key: str, last_day: str, handled: list[JsonDict]) -> bool:
    """Ticked « C'est fait » on or after the day of the conversation's last message: a newer message brings it back."""
    return any(record.get("cle") == key and str(record.get("date", "")) >= last_day for record in handled)


def message_link(conversation: Conversation) -> str | None:
    """The address that opens the conversation: WhatsApp with one person only (Messages has no web address)."""
    if conversation.source == "whatsapp" and not conversation.group and conversation.contact.isdigit():
        return WHATSAPP_CHAT_URL + conversation.contact
    return None


def _item_action(reading: EventReading, title: str, *, in_calendar: bool) -> str:
    """Choose the action line: calendar events without a separate task say they were added to the agenda."""
    action = reading.action or NO_ACTION
    if in_calendar and (action == NO_ACTION or normalize_title(action) == normalize_title(title)):
        return ADDED_TO_CALENDAR
    return action


def conversation_item(
    ctx: RunContext, conversation: Conversation, reading: EventReading, *, key: str, in_calendar: bool = False
) -> JsonDict:
    """The « À traiter » item of one event of a conversation, with the wire keys of the mails' items."""
    app = APP_NAMES[conversation.source]
    incoming = [message for message in conversation.messages if not message.from_me] or conversation.messages
    title = (reading.title or f"Événement avec {conversation.name}")[:ITEM_TITLE_MAX_CHARS]
    return InboxItem(
        key=key,
        title=title,
        meta=f"{conversation.name} · {app} · {format_clear_date(ctx, incoming[-1].at, include_time=True)}",
        sender=conversation.name,
        first_mail=conversation.messages[0].at[:ISO_DATE_CHARS],
        last_mail=conversation.last_at[:ISO_DATE_CHARS],
        reminders=False,
        priority=event_priority(reading.event_day(), ctx.today),
        action=_item_action(reading, title, in_calendar=in_calendar),
        detail=reading.detail,
        app=app,
        link=message_link(conversation),
        domain=APP_DOMAINS[conversation.source],
        is_purchase=False,
        is_provisional=False,
        in_calendar=in_calendar,
    ).to_dict()


def _model_reading(conversation: Conversation, today: datetime.date) -> list[EventReading] | None:
    """Ask the local model for the upcoming events of the conversation, their hours checked against its messages."""
    answer = local_ai.answer(
        MESSAGE_EVENT_PROMPT,
        model_input(conversation, today),
        MESSAGE_EVENT_SCHEMA,
        local_ai.CallOptions(max_tokens=READING_MAX_TOKENS, timeout=READING_TIMEOUT_S, name="evenement"),
    )
    return checked_events(answer, conversation)


def _reading_of(
    ctx: RunContext, conversation: Conversation, cache: JsonDict, run: ReadingPass
) -> list[EventReading] | None:
    """The cached reading when the conversation did not change, else a new one while the pass has model calls left;
    without them, the last reading stays until the model reads the new messages."""
    digest = conversation_digest(conversation)
    cached = cache.get(conversation.key) or {}
    previous = read_events(cached.get("tri"))
    if previous is not None and cached.get("empreinte") == digest:
        return previous
    if run.calls_left > 0 and ctx.model_ready():
        run.calls_left -= 1
        reading = _model_reading(conversation, ctx.today)
        if reading is not None:
            cache[conversation.key] = {"empreinte": digest, "tri": {EVENTS_KEY: [event.to_dict() for event in reading]}}
            return reading
    run.pending += 1
    return previous


def read_conversations(ctx: RunContext, conversations: list[Conversation], cache: JsonDict) -> ReadingPass:
    """Every conversation with its reading; the ones never read yet are only counted as pending."""
    run = ReadingPass()
    for conversation in conversations:
        reading = _reading_of(ctx, conversation, cache, run)
        if reading is not None:
            run.read.append((conversation, reading))
    for stale_key in [key for key in cache if key not in {c.key for c in conversations}]:
        del cache[stale_key]
    return run


def _reading_cache(ctx: RunContext) -> JsonDict:
    """The readings cached in the writing cache, emptied when the prompt's version changes."""
    section = ctx.cache.get("messages")
    if not isinstance(section, dict) or section.get("version") != TRIAGE_CACHE_VERSION:
        section = {"version": TRIAGE_CACHE_VERSION, "fils": {}}
        ctx.cache["messages"] = section
    readings: JsonDict = section.setdefault("fils", {})
    return readings


@dataclass(slots=True, frozen=True)
class RelayIncident:
    """One problem of the relay, for the refresh journal (`jour.json` `incidents`), never for the page."""

    detail: str
    section: str = INCIDENT_SECTION
    source: str = INCIDENT_SOURCE

    def to_dict(self) -> dict[str, str]:
        """Serialize with the wire keys of the day's incidents."""
        return {"rubrique": self.section, "source": self.source, "detail": self.detail}


def _incident(ctx: RunContext, detail: str) -> None:
    """Queue one incident of the relay for the journal, never for the page."""
    ctx.incidents.append(RelayIncident(detail).to_dict())


def _source_state_detail(state: str) -> str:
    """The journal's words for a source's state; a state without words of its own is shown as the reader wrote it."""
    details = {SOURCE_STATE_DENIED: DENIED_DETAIL, SOURCE_STATE_NO_JUNK_FILTER: NO_JUNK_FILTER_DETAIL}
    return details.get(state, state)


def report_relay_problems(ctx: RunContext, relay: MessagesRelay) -> None:
    """A failed reading, a refused or broken source, a relay too old: each goes to the journal."""
    if relay.error:
        _incident(ctx, f"lecture du Mac en échec : {relay.error}"[:DETAIL_MAX_CHARS])
    for source, state in sorted(relay.sources.items()):
        if state in (SOURCE_STATE_OK, SOURCE_STATE_MISSING, ""):
            continue
        name = SOURCE_LABELS.get(source, source)
        _incident(ctx, f"{name} : {_source_state_detail(state)}"[:DETAIL_MAX_CHARS])
    try:
        read_at = datetime.datetime.fromisoformat(relay.read_at)
    except ValueError:
        _incident(ctx, "relais sans heure de lecture")
        return
    age_hours = (ctx.now - read_at).total_seconds() / SECONDS_PER_HOUR if read_at.tzinfo else 0.0
    if age_hours > RELAY_STALE_HOURS:
        _incident(ctx, f"relevé de {relay.read_at[CLOCK_START:CLOCK_END]} vieux de {age_hours:.0f} h")


def _load_relay(ctx: RunContext, path: Path) -> MessagesRelay | None:
    """The relayed conversations, None when the Mac never sent any or the file is damaged (then reported)."""
    try:
        return read_relay(path)
    except (OSError, ValueError, TypeError) as error:
        _incident(ctx, f"fichier relayé illisible ({type(error).__name__})")
        return None


def message_note(relay: MessagesRelay, run: ReadingPass, shown: int, calls: int = 0, scheduled: int = 0) -> str:
    """The note under the inbox: when the Mac read, what was read, the calls to return, what waits for the model."""
    when = relay.read_at[CLOCK_START:CLOCK_END].replace(":", " h ")
    note = f"WhatsApp et Messages relus à {when} : {len(run.read)} conversations, {shown} événement(s) à venir."
    note += f" {scheduled} ajouté(s) à l'agenda." if scheduled else ""
    note += f" {calls} appel(s) à rendre." if calls else ""
    return note + (f" {run.pending} en attente du modèle." if run.pending else "")


def call_priority(call: MissedCall) -> str:
    """« Urgent » when the person rang again and again since the last contact, else for the week."""
    return "haute" if call.count >= INSISTENT_CALLS else "moyenne"


def call_link(call: MissedCall) -> str | None:
    """What the page opens: WhatsApp for a WhatsApp call with an international number, else the phone's dialer."""
    digits = call.number.removeprefix("+")
    if not digits.isdigit():
        return None
    if call.service == "whatsapp" and call.number.startswith("+"):
        return WHATSAPP_CHAT_URL + digits
    return PHONE_URL + call.number


def is_call_muted(call: MissedCall, ignored: set[str]) -> bool:
    """Muted by « Ne plus me parler de … », by the caller's name or number, like a conversation."""
    return bool(({call.caller.lower(), call.number.lower()} - {""}) & ignored)


def call_item(ctx: RunContext, call: MissedCall) -> JsonDict:
    """The item of one caller to call back (« 2 appels manqués de X », to do « Rappeler X »), with the wire keys of
    the mails' items."""
    service = call.service if call.service in CALL_APP_NAMES else DEFAULT_CALL_SERVICE
    when = format_clear_date(ctx, call.last_at, include_time=True)
    missed = "Appel manqué" if call.count == 1 else f"{call.count} appels manqués"
    return InboxItem(
        key=call.key,
        title=f"{missed} de {call.caller}"[:ITEM_TITLE_MAX_CHARS],
        meta=f"{call.caller} · {CALL_APP_NAMES[service]} · {when}",
        sender=call.caller,
        first_mail=call.last_at[:ISO_DATE_CHARS],
        last_mail=call.last_at[:ISO_DATE_CHARS],
        reminders=False,
        priority=call_priority(call),
        action=f"Rappeler {call.caller}.",
        detail=f"Aucun appel avec {call.caller} depuis.",
        app=CALL_APP_NAMES[service],
        link=call_link(call),
        domain=CALL_DOMAINS[service],
        is_purchase=False,
        is_provisional=False,
    ).to_dict()


def missed_call_items(ctx: RunContext, calls: list[MissedCall], ignored: set[str]) -> list[JsonDict]:
    """The « Rappeler X » items not muted nor ticked since the last missed call, the most urgent first."""
    handled = ctx.config.get("mails", {}).get("traites", [])
    items = []
    for call in calls:
        if is_call_muted(call, ignored):
            continue
        item = call_item(ctx, call)
        if not is_handled(item["cle"], item["dernier_mail"], handled):
            items.append({key: value for key, value in item.items() if not key.startswith("_")})
    items.sort(key=lambda item: priority_rank(item["priorite"]))  # stable: the most recent caller first
    return items


def _build_calendar_sync(
    ctx: RunContext, calendar_call: CalendarCall | None, calendar_state_path: Path | None
) -> CalendarSyncContext | None:
    """Prepare Google Calendar sync when a caller is injected or the Dashboard grant is configured."""
    if calendar_call is not None:
        active_call = calendar_call
    elif message_calendar.calendar_available():
        active_call = message_calendar.default_calendar_call(message_calendar.calendar_id_from_config(ctx.config))
    else:
        return None
    return CalendarSyncContext(
        call=active_call,
        state=message_calendar.load_state(calendar_state_path),
        state_path=calendar_state_path,
    )


def _sync_calendar_event(
    ctx: RunContext, conversation: Conversation, keyed: tuple[str, EventReading], cal_sync: CalendarSyncContext | None
) -> bool:
    """Create or update the Google Calendar event when the reading qualifies; return True when it is in the calendar."""
    key, reading = keyed
    spec = reading.to_calendar_spec(conversation, key)
    if cal_sync is None or spec is None:
        return False
    try:
        outcome = message_calendar.sync_event(spec, cal_sync.state, today=ctx.today, call=cal_sync.call)
    except GOOGLE_ERRORS as error:
        _incident(ctx, f"agenda Google ({conversation.name}) : {str(error)[:DETAIL_MAX_CHARS]}")
        return False
    if outcome in _DIRTY_CALENDAR_OUTCOMES:
        cal_sync.dirty = True
    if outcome in _COUNTED_CALENDAR_OUTCOMES:
        cal_sync.added += 1
    return outcome in SYNC_DONE_OUTCOMES


def _conversation_items(
    ctx: RunContext, conversation: Conversation, events: list[EventReading], cal_sync: CalendarSyncContext | None
) -> list[JsonDict]:
    """The items of one conversation's events, without those over or ticked."""
    handled = ctx.config.get("mails", {}).get("traites", [])
    keyed = keyed_events(conversation, events)
    if cal_sync is not None:
        titles = {key: event.title for key, event in keyed if event.is_calendar_event}
        message_calendar.follow_moved_events(conversation.key, titles, cal_sync.state, today=ctx.today)
    items = []
    for key, event in keyed:
        if event.is_over(ctx.now) or is_handled(key, conversation.last_at[:ISO_DATE_CHARS], handled):
            continue
        in_calendar = _sync_calendar_event(ctx, conversation, (key, event), cal_sync)
        item = conversation_item(ctx, conversation, event, key=key, in_calendar=in_calendar)
        items.append({name: value for name, value in item.items() if not name.startswith("_")})
    return items


def upcoming_events(
    ctx: RunContext, run: ReadingPass, *, cal_sync: CalendarSyncContext | None = None
) -> list[JsonDict]:
    """The items of the upcoming events not ticked yet, the most urgent first (calendar events synced if enabled)."""
    items = [
        item for conversation, events in run.read for item in _conversation_items(ctx, conversation, events, cal_sync)
    ]
    if cal_sync is not None and cal_sync.dirty:
        message_calendar.save_state(cal_sync.state, ctx.today, cal_sync.state_path)
    items.sort(key=lambda item: priority_rank(item["priorite"]))  # stable: the most recent conversation first
    return items[:MAX_MESSAGE_ITEMS]


def message_items(
    ctx: RunContext,
    relay_file: Path | None = None,
    *,
    calendar_call: CalendarCall | None = None,
    calendar_state_path: Path | None = None,
) -> tuple[list[JsonDict], str]:
    """Build the « À traiter » items of the events found in the relayed conversations and of the calls to return,
    syncing calendar events (`agenda: true`) to Google Calendar when available."""
    relay = _load_relay(ctx, relay_file or mac_relay_path(RELAY_FILE))
    if relay is None:
        return [], ""
    report_relay_problems(ctx, relay)
    ignored = {
        str(entry.get("expediteur", "")).lower()
        for entry in ctx.config.get("mails", {}).get("ignores", [])
        if entry.get("expediteur")
    }
    conversations = [c for c in relay.conversations if c.messages and not is_muted(c, ignored)]
    run = read_conversations(ctx, conversations, _reading_cache(ctx))
    cal_sync = _build_calendar_sync(ctx, calendar_call, calendar_state_path)
    events = upcoming_events(ctx, run, cal_sync=cal_sync)
    calls = missed_call_items(ctx, relay.missed_calls, ignored)
    items = sorted(events + calls, key=lambda item: priority_rank(item["priorite"]))
    assign_stable_item_ids(ctx, items)
    if run.read or relay.missed_calls:
        ctx.sources.append(RELAY_SOURCE_LABEL)
    scheduled = cal_sync.added if cal_sync is not None else 0
    return items, message_note(relay, run, len(events), len(calls), scheduled=scheduled)


def merge_inbox(mails: tuple[list[JsonDict], str], messages: tuple[list[JsonDict], str]) -> tuple[list[JsonDict], str]:
    """The mails' and the messages' items in one list, by urgency (the mails first at equal urgency), notes joined."""
    items = sorted(mails[0] + messages[0], key=lambda item: priority_rank(item["priorite"]))
    return items, " ".join(note for note in (mails[1], messages[1]) if note)
